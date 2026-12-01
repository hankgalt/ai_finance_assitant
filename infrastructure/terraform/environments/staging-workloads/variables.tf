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

variable "frontend_image" {
  type        = string
  description = "Qualified frontend image pinned by immutable digest."

  validation {
    condition = (
      startswith(
        var.frontend_image,
        "${var.region}-docker.pkg.dev/${var.project_id}/aifa-containers/"
      ) && strcontains(var.frontend_image, "@sha256:")
    )
    error_message = "frontend_image must use the approved us-west1 Artifact Registry and be pinned by sha256 digest."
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

variable "qdrant_secret_version" {
  type        = string
  description = "Enabled numeric version of aifa-staging-qdrant-runtime-api-key."

  validation {
    condition     = can(regex("^[1-9][0-9]*$", var.qdrant_secret_version))
    error_message = "qdrant_secret_version must be a positive numeric version, never latest."
  }
}

variable "provider_mode" {
  type        = string
  default     = "credential_free"
  description = "Approved deployment provider mode."

  validation {
    condition     = contains(["credential_free", "live"], var.provider_mode)
    error_message = "provider_mode must be credential_free or live."
  }
}

variable "openai_secret_version" {
  type        = string
  default     = "0"
  description = "Enabled numeric OpenAI secret version; required only in live mode."

  validation {
    condition = var.provider_mode == "credential_free" || can(regex(
      "^[1-9][0-9]*$",
      var.openai_secret_version,
    ))
    error_message = "openai_secret_version must be positive and numeric in live mode."
  }
}

variable "massive_secret_version" {
  type        = string
  default     = "0"
  description = "Enabled numeric Massive secret version; required only in live mode."

  validation {
    condition = var.provider_mode == "credential_free" || can(regex(
      "^[1-9][0-9]*$",
      var.massive_secret_version,
    ))
    error_message = "massive_secret_version must be positive and numeric in live mode."
  }
}

variable "tavily_secret_version" {
  type        = string
  default     = "0"
  description = "Enabled numeric Tavily secret version; required only in live mode."

  validation {
    condition = var.provider_mode == "credential_free" || can(regex(
      "^[1-9][0-9]*$",
      var.tavily_secret_version,
    ))
    error_message = "tavily_secret_version must be positive and numeric in live mode."
  }
}

variable "iap_audience" {
  type        = string
  description = "Exact IAP backend-service JWT audience; backendServices/0 is the pre-edge fail-closed sentinel."

  validation {
    condition = can(regex(
      "^/projects/${var.project_number}/global/backendServices/[0-9]+$",
      var.iap_audience,
    ))
    error_message = "iap_audience must be the exact Finance Assistant global backend-service audience."
  }
}
