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
  type = string
}

variable "billing_account_id" {
  description = "Bare billing account ID supplied at plan/apply time; it is not a credential."
  type        = string

  validation {
    condition     = can(regex("^[0-9A-F]{6}-[0-9A-F]{6}-[0-9A-F]{6}$", var.billing_account_id))
    error_message = "billing_account_id must be a bare XXXXXX-XXXXXX-XXXXXX billing account ID."
  }
}

variable "monthly_budget_usd" {
  type = number

  validation {
    condition     = var.monthly_budget_usd >= 1 && var.monthly_budget_usd <= 10000
    error_message = "monthly_budget_usd must be between 1 and 10000."
  }
}

variable "delivery_service_account_email" {
  type = string

  validation {
    condition     = can(regex("^finance-staging-plan@${var.project_id}\\.iam\\.gserviceaccount\\.com$", var.delivery_service_account_email))
    error_message = "delivery_service_account_email must be the Finance staging delivery identity."
  }
}

variable "integration_bundle_digest" {
  type = string

  validation {
    condition     = can(regex("^sha256:[0-9a-f]{64}$", var.integration_bundle_digest))
    error_message = "integration_bundle_digest must be one canonical SHA-256 digest."
  }
}

variable "platform_network" {
  description = "Validated network facts copied from one Platform Integration Bundle."
  type = object({
    host_project_id      = string
    host_project_number  = string
    network_reference    = string
    subnetwork_reference = string
    egress_mode          = string
  })

  validation {
    condition = (
      startswith(
        var.platform_network.network_reference,
        "projects/${var.platform_network.host_project_id}/global/networks/"
        ) && startswith(
        var.platform_network.subnetwork_reference,
        "projects/${var.platform_network.host_project_id}/regions/${var.region}/subnetworks/"
      ) && var.platform_network.egress_mode == "all-traffic"
    )
    error_message = "platform_network must be the exact validated Shared VPC network and regional subnet."
  }
}

variable "backend_image" {
  type = string

  validation {
    condition = (
      startswith(var.backend_image, "${var.region}-docker.pkg.dev/${var.project_id}/finance-containers/") &&
      can(regex("@sha256:[0-9a-f]{64}$", var.backend_image))
    )
    error_message = "backend_image must use the Finance registry and an immutable SHA-256 digest."
  }
}

variable "cloud_sql_proxy_image" {
  type = string

  validation {
    condition = (
      startswith(
        var.cloud_sql_proxy_image,
        "${var.region}-docker.pkg.dev/${var.project_id}/finance-containers/cloud-sql-proxy@sha256:"
      ) && can(regex("@sha256:[0-9a-f]{64}$", var.cloud_sql_proxy_image))
    )
    error_message = "cloud_sql_proxy_image must use the Finance registry and an immutable SHA-256 digest."
  }
}

variable "live_provider_secret_ids" {
  description = "Stable non-secret model, market, and news Secret Manager container IDs."
  type = object({
    model  = string
    market = string
    news   = string
  })

  validation {
    condition = (
      length(toset(values(var.live_provider_secret_ids))) == 3 &&
      alltrue([
        for secret_id in values(var.live_provider_secret_ids) :
        can(regex("^[A-Za-z0-9_-]{1,255}$", secret_id))
      ])
    )
    error_message = "live_provider_secret_ids must contain three distinct valid Secret Manager IDs."
  }
}

variable "database_tier" {
  type    = string
  default = "db-g1-small"

  validation {
    condition     = contains(["db-f1-micro", "db-g1-small"], var.database_tier)
    error_message = "database_tier must be an approved disposable staging tier."
  }
}
