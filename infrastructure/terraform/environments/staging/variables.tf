variable "project_id" {
  type = string

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{4,28}[a-z0-9]$", var.project_id))
    error_message = "project_id must be an exact Google Cloud project ID."
  }
}

variable "region" {
  type    = string
  default = "us-west1"
}

variable "database_tier" {
  type        = string
  default     = "db-g1-small"
  description = "Cloud SQL tier; the down wizard temporarily preserves the observed live tier while removing deletion guards."

  validation {
    condition     = contains(["db-f1-micro", "db-g1-small"], var.database_tier)
    error_message = "database_tier must be db-f1-micro or db-g1-small for the private-demo lifecycle."
  }
}

variable "backend_image" {
  type        = string
  description = "Qualified backend image pinned by immutable digest."

  validation {
    condition = (
      startswith(
        var.backend_image,
        "${var.region}-docker.pkg.dev/${var.project_id}/aifa-containers/"
      ) && strcontains(var.backend_image, "@sha256:")
    )
    error_message = "backend_image must use the approved us-west1 Artifact Registry and be pinned by sha256 digest."
  }
}

variable "cloud_sql_proxy_image" {
  type        = string
  description = "Cloud SQL Auth Proxy mirror in the selected Finance Artifact Registry, pinned by digest."

  validation {
    condition = (
      startswith(
        var.cloud_sql_proxy_image,
        "${var.region}-docker.pkg.dev/${var.project_id}/aifa-containers/cloud-sql-proxy@sha256:"
      ) && can(regex("@sha256:[0-9a-f]{64}$", var.cloud_sql_proxy_image))
    )
    error_message = "cloud_sql_proxy_image must use the selected Finance registry and an immutable sha256 digest."
  }
}

variable "live_provider_secrets_enabled" {
  type        = bool
  default     = false
  description = "Create owner-only live-provider secret metadata and runtime access grants."
}
