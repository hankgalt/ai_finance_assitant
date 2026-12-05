module "attachments" {
  source = "../../modules/app_platform_attachments"

  project_id                     = var.project_id
  project_number                 = var.project_number
  region                         = var.region
  platform_environment           = var.platform_environment
  deployment_stage               = var.deployment_stage
  application_source_revision    = var.application_source_revision
  attachment_revision            = var.attachment_revision
  integration_bundle_digest      = var.integration_bundle_digest
  platform_network               = var.platform_network
  platform_identity              = var.platform_identity
  backend_image                  = var.backend_image
  frontend_image                 = var.frontend_image
  cloud_sql_proxy_image          = var.cloud_sql_proxy_image
  backend_service_account_email  = var.backend_service_account_email
  frontend_service_account_email = var.frontend_service_account_email
  instance_connection_name       = var.instance_connection_name
  database_name                  = var.database_name
  qdrant_url                     = var.qdrant_url
  qdrant_secret_id               = var.qdrant_secret_id
  qdrant_secret_version          = var.qdrant_secret_version
  backend_runtime_overrides      = var.backend_runtime_overrides
  migration_readback             = var.migration_readback
}
