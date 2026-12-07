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

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,61}[a-z0-9]$", var.region))
    error_message = "region must be one exact Google Cloud region."
  }
}

variable "platform_environment" {
  type = string

  validation {
    condition     = contains(["staging", "production"], var.platform_environment)
    error_message = "platform_environment must be staging or production."
  }
}

variable "deployment_stage" {
  type = string

  validation {
    condition = (
      var.platform_environment == "staging" ?
      contains(["qualification", "staging"], var.deployment_stage) :
      var.deployment_stage == "production"
    )
    error_message = "deployment_stage must match the selected Platform environment."
  }
}

variable "application_source_revision" {
  type = string

  validation {
    condition     = can(regex("^[0-9a-f]{40}$", var.application_source_revision))
    error_message = "application_source_revision must be one full lowercase Git SHA."
  }
}

variable "attachment_revision" {
  type = number

  validation {
    condition     = var.attachment_revision >= 1 && floor(var.attachment_revision) == var.attachment_revision
    error_message = "attachment_revision must be a positive integer."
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
  type = object({
    network_reference    = string
    subnetwork_reference = string
    egress_mode          = string
  })

  validation {
    condition = (
      can(regex("^projects/[a-z][a-z0-9-]{4,28}[a-z0-9]/global/networks/", var.platform_network.network_reference)) &&
      can(regex("^projects/[a-z][a-z0-9-]{4,28}[a-z0-9]/regions/[^/]+/subnetworks/", var.platform_network.subnetwork_reference)) &&
      var.platform_network.egress_mode == "all-traffic"
    )
    error_message = "platform_network must contain exact Shared VPC references and all-traffic egress."
  }
}

variable "platform_identity" {
  type = object({
    issuer                = string
    jwks_uri              = string
    audience              = string
    edge_caller_reference = string
  })

  validation {
    condition = (
      can(regex("^https://[^/]+/_platform$", var.platform_identity.issuer)) &&
      can(regex("^https://[^/]+/\\.well-known/jwks\\.json$", var.platform_identity.jwks_uri)) &&
      var.platform_identity.audience == "urn:comfforts:app-platform:audience:finance-assistant" &&
      can(regex("^serviceAccount:[^@]+@[^@]+\\.iam\\.gserviceaccount\\.com$", var.platform_identity.edge_caller_reference))
    )
    error_message = "platform_identity must contain the exact Finance issuer, JWKS URI, audience, and edge caller."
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

variable "frontend_image" {
  type = string

  validation {
    condition = (
      startswith(var.frontend_image, "${var.region}-docker.pkg.dev/${var.project_id}/finance-containers/") &&
      can(regex("@sha256:[0-9a-f]{64}$", var.frontend_image))
    )
    error_message = "frontend_image must use the Finance registry and an immutable SHA-256 digest."
  }
}

variable "cloud_sql_proxy_image" {
  type = string

  validation {
    condition = (
      startswith(var.cloud_sql_proxy_image, "${var.region}-docker.pkg.dev/${var.project_id}/finance-containers/cloud-sql-proxy@sha256:") &&
      can(regex("@sha256:[0-9a-f]{64}$", var.cloud_sql_proxy_image))
    )
    error_message = "cloud_sql_proxy_image must use the Finance registry and an immutable SHA-256 digest."
  }
}

variable "backend_service_account_email" {
  type = string

  validation {
    condition     = var.backend_service_account_email == "finance-backend@${var.project_id}.iam.gserviceaccount.com"
    error_message = "backend_service_account_email must be the Finance backend identity."
  }
}

variable "frontend_service_account_email" {
  type = string

  validation {
    condition     = var.frontend_service_account_email == "finance-frontend@${var.project_id}.iam.gserviceaccount.com"
    error_message = "frontend_service_account_email must be the Finance frontend identity."
  }
}

variable "instance_connection_name" {
  type = string

  validation {
    condition     = startswith(var.instance_connection_name, "${var.project_id}:${var.region}:")
    error_message = "instance_connection_name must select the Finance project and region."
  }
}

variable "database_name" {
  type = string

  validation {
    condition     = can(regex("^[a-z][a-z0-9_]{2,62}$", var.database_name))
    error_message = "database_name must be one bounded PostgreSQL identifier."
  }
}

variable "qdrant_url" {
  type = string

  validation {
    condition     = startswith(var.qdrant_url, "https://")
    error_message = "qdrant_url must use HTTPS."
  }
}

variable "qdrant_secret_id" {
  type = string

  validation {
    condition     = can(regex("^[A-Za-z0-9_-]{1,255}$", var.qdrant_secret_id))
    error_message = "qdrant_secret_id must be one Secret Manager ID."
  }
}

variable "qdrant_secret_version" {
  type = string

  validation {
    condition     = can(regex("^[1-9][0-9]*$", var.qdrant_secret_version))
    error_message = "qdrant_secret_version must be a positive numeric version, never latest."
  }
}

variable "provider_mode" {
  type = string

  validation {
    condition     = contains(["credential_free", "live"], var.provider_mode)
    error_message = "provider_mode must be credential_free or live."
  }
}

variable "model_mode" {
  type = string

  validation {
    condition     = contains(["credential_free", "openai_live"], var.model_mode)
    error_message = "model_mode must be credential_free or openai_live."
  }
}

variable "provider_secret_metadata" {
  type = object({
    model  = string
    market = string
    news   = string
  })
  default  = null
  nullable = true
}

variable "live_provider_capability_activation_digest" {
  type     = string
  default  = null
  nullable = true

  validation {
    condition = (
      var.live_provider_capability_activation_digest == null ||
      can(regex("^sha256:[0-9a-f]{64}$", var.live_provider_capability_activation_digest))
    )
    error_message = "live provider activation digest must be canonical SHA-256 when present."
  }
}

variable "live_provider_runtime" {
  type = object({
    model_provider                 = string
    model                          = string
    market_provider                = string
    news_provider                  = string
    model_request_budget           = number
    market_request_budget          = number
    market_requests_per_minute     = number
    news_request_budget            = number
    news_requests_per_minute       = number
    run_deadline_seconds           = number
    market_entitlement             = string
    news_entitlement               = string
    model_secret                   = object({ environment_variable = string, id = string, version = string })
    market_secret                  = object({ environment_variable = string, id = string, version = string })
    news_secret                    = object({ environment_variable = string, id = string, version = string })
    durable_provider_cache_allowed = bool
    automatic_fallback_allowed     = bool
    feature_entitlement_status     = string
    secret_payloads_recorded       = bool
  })
  default  = null
  nullable = true
}

variable "provider_literal_environment" {
  description = "Closed non-secret provider projection compiled from the immutable resolution."
  type        = map(string)
}

variable "backend_runtime_overrides" {
  description = "Allow-listed non-secret runtime diagnostics frozen in the deployment transaction."
  type        = map(string)
  default     = {}

  validation {
    condition = alltrue([
      for key in keys(var.backend_runtime_overrides) : contains([
        "AIFA_LOG_LEVEL",
        "AIFA_OBSERVABILITY_MODE",
        "AIFA_OTEL_EXPORT_ENABLED",
        "AIFA_OTEL_EXPORTER_OTLP_ENDPOINT",
        "AIFA_OTEL_METRIC_EXPORT_INTERVAL_MILLIS",
        "AIFA_WORKFLOW_MAXIMUM_GRAPH_HOPS",
      ], key)
    ])
    error_message = "backend_runtime_overrides may contain only approved non-secret diagnostic settings."
  }
}

variable "migration_readback" {
  type = object({
    job_name                    = string
    execution_name              = string
    application_source_revision = string
    backend_image               = string
    schema_version              = number
    status                      = string
  })
}
