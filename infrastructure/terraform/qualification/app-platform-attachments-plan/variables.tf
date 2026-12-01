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
