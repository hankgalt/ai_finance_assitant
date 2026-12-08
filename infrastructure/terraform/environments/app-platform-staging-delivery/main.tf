module "delivery" {
  source = "../../modules/app_platform_delivery"

  project_id          = var.project_id
  region              = var.region
  state_bucket_name   = var.state_bucket_name
  repository          = var.repository
  repository_id       = var.repository_id
  repository_owner_id = var.repository_owner_id
  ref                 = var.ref
}
