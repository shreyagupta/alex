"""
Tools for the Alex Researcher agent
"""
import os
from typing import Dict, Any, List
from datetime import datetime, UTC
import httpx
from agents import function_tool, RunContextWrapper
from tenacity import retry, stop_after_attempt, wait_exponential
from context import ResearcherContext, TodoStep

# Configuration from environment
ALEX_API_ENDPOINT = os.getenv("ALEX_API_ENDPOINT")
ALEX_API_KEY = os.getenv("ALEX_API_KEY")
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_API_KEY = os.getenv("SUPABASE_API_KEY")

def _get_supabase_client():
    """Lazily create and return a Supabase client, or None if not configured."""
    if not SUPABASE_URL or not SUPABASE_API_KEY:
        return None
    try:
        from supabase import create_client
        return create_client(SUPABASE_URL, SUPABASE_API_KEY)
    except Exception as e:
        print(f"Warning: Could not create Supabase client: {e}")
        return None


def _write_to_supabase(topic: str, analysis: str, s3_document_id: str = None):
    """
    Write research document to Supabase mirror.
    Best-effort — failures are logged but do not block the primary flow.
    """
    client = _get_supabase_client()
    if client is None:
        print("Supabase not configured, skipping mirror write")
        return

    try:
        # Sanitize text: remove null bytes and limit length to prevent json conversion errors when entering data into supabase
        clean_analysis = analysis.replace("\x00", "")[:50000] if analysis else ""
        clean_topic = topic.replace("\x00", "")[:500] if topic else ""

        row = {
            "topic": clean_topic,
            "analysis": clean_analysis,
        }
        if s3_document_id:
            row["s3_document_id"] = s3_document_id

        result = client.table("research_documents").insert(row).execute()
        print(f"Supabase mirror: inserted document for topic '{clean_topic}'")
    except Exception as e:
        print(f"Warning: Supabase mirror write failed: {e}")
        print(f"  Topic length: {len(topic) if topic else 0}, Analysis length: {len(analysis) if analysis else 0}")


def _ingest(document: Dict[str, Any]) -> Dict[str, Any]:
    """Internal function to make the actual API call."""
    with httpx.Client() as client:
        response = client.post(
            ALEX_API_ENDPOINT,
            json=document,
            headers={"x-api-key": ALEX_API_KEY},
            timeout=30.0
        )
        response.raise_for_status()
        return response.json()


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=10)
)
def ingest_with_retries(document: Dict[str, Any]) -> Dict[str, Any]:
    """Ingest with retry logic for SageMaker cold starts."""
    return _ingest(document)


@function_tool
def ingest_financial_document(topic: str, analysis: str) -> Dict[str, Any]:
    """
    Ingest a financial document into the Alex knowledge base.
    
    Args:
        topic: The topic or subject of the analysis (e.g., "AAPL Stock Analysis", "Retirement Planning Guide")
        analysis: Detailed analysis or advice with specific data and insights
    
    Returns:
        Dictionary with success status and document ID
    """
    if not ALEX_API_ENDPOINT or not ALEX_API_KEY:
        return {
            "success": False,
            "error": "Alex API not configured. Running in local mode."
        }
    
    document = {
        "text": analysis,
        "metadata": {
            "topic": topic,
            "timestamp": datetime.now(UTC).isoformat()
        }
    }
    
    try:
        result = ingest_with_retries(document)
        s3_document_id = result.get("document_id")

        # Mirror to Supabase (best-effort)
        _write_to_supabase(topic, analysis, s3_document_id)

        return {
            "success": True,
            "document_id": s3_document_id,  
            "message": f"Successfully ingested analysis for {topic}"
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e)
        }

def _render_plan(ctx: ResearcherContext) -> str:
      """Render the current plan as markdown with strikethrough for completed items."""
      lines = [f"## Research Plan: {ctx.topic}\n"]
      for step in ctx.steps:
          if step.status == "completed":
              lines.append(f"- ~~{step.description}~~")
          elif step.status == "in_progress":
              lines.append(f"- **>> {step.description}** (in progress)")
          else:
              lines.append(f"- {step.description}")
      plan = "\n".join(lines)
      print(plan)
      return plan

@function_tool
def create_research_plan(
    wrapper: RunContextWrapper[ResearcherContext], steps: List[str]
) -> str:
    """
    Create the research plan with a list of high-level steps.
    Call this FIRST before doing any research.

    Args:
        steps: List of step descriptions, e.g. ["Research AAPL on Yahoo Finance", "Look up share prices", "Write analysis", "Save
to database"]

    Returns:
        The formatted research plan as markdown
    """
    ctx = wrapper.context #this is the ResearcherContext object, not a new object. That's why in the next step I am able to update elements of the ResearcherContext object like "steps" and "next_id".
    ctx.steps = []
    ctx.next_id = 1
    for desc in steps:
        ctx.steps.append(TodoStep(id=ctx.next_id, description=desc))
        ctx.next_id += 1
    return _render_plan(ctx)


@function_tool
def update_step_status(
    wrapper: RunContextWrapper[ResearcherContext], step_id: int, status: str
) -> str:
    """
    Update the status of a research step.

    Args:
        step_id: The ID of the step to update
        status: The new status - one of "in_progress" or "completed"

    Returns:
        The updated research plan as markdown
    """
    ctx = wrapper.context
    for step in ctx.steps:
        if step.id == step_id:
            step.status = status
            break
    return _render_plan(ctx)