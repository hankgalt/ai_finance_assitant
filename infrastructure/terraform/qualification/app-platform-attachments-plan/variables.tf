variable "project_id" { type = string }
variable "project_number" { type = string }
variable "region" { type = string }
variable "platform_environment" { type = string }
variable "deployment_stage" { type = string }
variable "application_source_revision" { type = string }
variable "attachment_revision" { type = number }
variable "integration_bundle_digest" { type = string }
variable "platform_network" {
  type = object({
    network_reference    = string
    subnetwork_reference = string
    egress_mode          = string
  })
}
variable "platform_identity" {
  type = object({
    issuer                = string
    jwks_uri              = string
    audience              = string
    edge_caller_reference = string
  })
}
variable "backend_image" { type = string }
variable "frontend_image" { type = string }
variable "cloud_sql_proxy_image" { type = string }
variable "backend_service_account_email" { type = string }
variable "frontend_service_account_email" { type = string }
variable "instance_connection_name" { type = string }
variable "database_name" { type = string }
variable "qdrant_url" { type = string }
variable "qdrant_secret_id" { type = string }
variable "qdrant_secret_version" { type = string }
variable "provider_mode" { type = string }
variable "model_mode" { type = string }
variable "provider_secret_metadata" {
  type    = object({ model = string, market = string, news = string })
  default = null
}
variable "live_provider_capability_activation_digest" {
  type    = string
  default = null
}
variable "live_provider_runtime" {
  type = object({
    model_provider                 = string, model = string, market_provider = string, news_provider = string,
    model_request_budget           = number, market_request_budget = number,
    market_requests_per_minute     = number, news_request_budget = number,
    news_requests_per_minute       = number, run_deadline_seconds = number,
    market_entitlement             = string, news_entitlement = string,
    model_secret                   = object({ environment_variable = string, id = string, version = string }),
    market_secret                  = object({ environment_variable = string, id = string, version = string }),
    news_secret                    = object({ environment_variable = string, id = string, version = string }),
    durable_provider_cache_allowed = bool, automatic_fallback_allowed = bool,
    feature_entitlement_status     = string, secret_payloads_recorded = bool
  })
  default = null
}
variable "provider_literal_environment" { type = map(string) }
variable "backend_runtime_overrides" {
  type    = map(string)
  default = {}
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
