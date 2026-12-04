variable "project_id" {
  type = string
}

variable "region" {
  type = string
}

variable "environment" {
  type = string
}

variable "backend_image" {
  type        = string
  description = "Immutable Finance Assistant backend image reference."

  validation {
    condition     = strcontains(var.backend_image, "@sha256:")
    error_message = "backend_image must be pinned by sha256 digest."
  }
}

variable "cloud_sql_proxy_image" {
  type        = string
  description = "Immutable Cloud SQL Auth Proxy image reference."

  validation {
    condition     = strcontains(var.cloud_sql_proxy_image, "@sha256:")
    error_message = "cloud_sql_proxy_image must be pinned by sha256 digest."
  }
}

variable "cloud_sql_proxy_ip_type" {
  description = "Cloud SQL Auth Proxy private transport selected by the managed-state topology."
  type        = string
  default     = "private"

  validation {
    condition     = contains(["private", "psc"], var.cloud_sql_proxy_ip_type)
    error_message = "cloud_sql_proxy_ip_type must be private or psc."
  }
}

variable "vpc_egress" {
  description = "Cloud Run VPC egress posture required by the selected network contract."
  type        = string
  default     = "PRIVATE_RANGES_ONLY"

  validation {
    condition     = contains(["PRIVATE_RANGES_ONLY", "ALL_TRAFFIC"], var.vpc_egress)
    error_message = "vpc_egress must be PRIVATE_RANGES_ONLY or ALL_TRAFFIC."
  }
}

variable "network_id" {
  type = string
}

variable "subnetwork_id" {
  type = string
}

variable "instance_connection_name" {
  type = string
}

variable "database_name" {
  type = string
}

variable "integration_bundle_digest" {
  type     = string
  default  = null
  nullable = true

  validation {
    condition = (
      var.integration_bundle_digest == null ||
      can(regex("^sha256:[0-9a-f]{64}$", var.integration_bundle_digest))
    )
    error_message = "integration_bundle_digest must be one canonical SHA-256 digest."
  }
}

variable "owner_bootstrap_challenge_secret_id" {
  type     = string
  default  = null
  nullable = true

  validation {
    condition = (
      var.owner_bootstrap_challenge_secret_id == null ||
      var.owner_bootstrap_challenge_secret_id == "finance-staging-owner-bootstrap-challenge"
    )
    error_message = "owner_bootstrap_challenge_secret_id must be the Finance staging secret."
  }
}

variable "service_account_emails" {
  type = object({
    runtime         = string
    migration       = string
    owner_bootstrap = optional(string)
    retention       = string
  })
}
