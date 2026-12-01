variable "project_id" {
  description = "Operator-selected Finance-owned Google Cloud project."
  type        = string

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{4,28}[a-z0-9]$", var.project_id))
    error_message = "project_id must be an exact Google Cloud project ID."
  }
}

variable "region" {
  description = "Owner-approved primary Google Cloud region."
  type        = string
  default     = "us-west1"
}
