variable "aws_region" {
  description = "AWS region for resources"
  type        = string
}

variable "openai_api_key" {
  description = "OpenAI API key for the researcher agent"
  type        = string
  sensitive   = true
}

variable "alex_api_endpoint" {
  description = "Alex API endpoint from Part 3"
  type        = string
}

variable "alex_api_key" {
  description = "Alex API key from Part 3"
  type        = string
  sensitive   = true
}

variable "scheduler_enabled" {
  description = "Enable automated research scheduler"
  type        = bool
  default     = false
}

variable "scheduler_rate" {
  description = "How often the research scheduler runs"                                                                            
  type        = string                                                                                                             
  default     = "rate(10 minutes)"                                                                                                 
} 

variable "polygon_api_key" {
  description = "Polygon API KEY for the researcher agent"
  type        = string
  sensitive   = true
}

variable "polygon_plan" {
  description = "Polygon plan tier"
  type        = string
  default     = "free"
}

variable "supabase_url" {
  description = "Supabase project URL for research data mirror"
  type        = string
  default     = ""
}

variable "supabase_api_key" {
  description = "Supabase service role key for research data mirror"
  type        = string
  sensitive   = true
  default     = ""
}