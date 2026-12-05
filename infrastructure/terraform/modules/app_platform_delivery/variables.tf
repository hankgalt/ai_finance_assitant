variable "project_id" {
  type = string

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{4,28}[a-z0-9]$", var.project_id))
    error_message = "project_id must be an exact Google Cloud project ID."
  }
}

variable "region" {
  type = string
}

variable "state_bucket_name" {
  type = string
}

variable "repository" {
  type = string
}

variable "repository_id" {
  type = string
}

variable "repository_owner_id" {
  type = string
}

variable "ref" {
  type = string
}
