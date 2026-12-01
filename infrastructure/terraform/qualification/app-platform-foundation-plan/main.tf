module "terraform_state" {
  source = "../../modules/terraform_state"

  project_id = var.project_id
  region     = var.region
}

module "foundation" {
  source = "../../modules/app_platform_foundation"

  project_id                = var.project_id
  project_number            = var.project_number
  region                    = var.region
  billing_account_id        = var.billing_account_id
  monthly_budget_usd        = var.monthly_budget_usd
  state_bucket_name         = module.terraform_state.bucket_name
  integration_bundle_digest = var.integration_bundle_digest
  platform_network          = var.platform_network
  backend_image             = var.backend_image
  cloud_sql_proxy_image     = var.cloud_sql_proxy_image
  database_tier             = var.database_tier
  repository                = var.repository
  repository_id             = var.repository_id
  repository_owner_id       = var.repository_owner_id
  ref                       = var.ref
}
