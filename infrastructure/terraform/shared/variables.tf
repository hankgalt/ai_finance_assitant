variable "project_id" {
  type = string

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{4,28}[a-z0-9]$", var.project_id))
    error_message = "project_id must be an exact Google Cloud project ID."
  }
}

variable "project_number" {
  type = string

  validation {
    condition     = can(regex("^[1-9][0-9]{5,18}$", var.project_number))
    error_message = "project_number must be the provider-assigned decimal project number."
  }
}

variable "region" {
  type    = string
  default = "us-west1"
}

variable "billing_account_id" {
  description = "Bare billing account ID supplied at plan/apply time; it is not a credential."
  type        = string

  validation {
    condition     = can(regex("^[0-9A-F]{6}-[0-9A-F]{6}-[0-9A-F]{6}$", var.billing_account_id))
    error_message = "billing_account_id must be a bare XXXXXX-XXXXXX-XXXXXX billing account ID."
  }
}

variable "repository" {
  type    = string
  default = "hankgalt/ai_finance_assitant"
}

variable "repository_id" {
  type    = string
  default = "1435001816"
}

variable "repository_owner_id" {
  type    = string
  default = "2118128"
}

variable "ref" {
  type    = string
  default = "refs/heads/main"
}
