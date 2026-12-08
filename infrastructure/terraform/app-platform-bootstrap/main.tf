module "terraform_state" {
  source = "../modules/terraform_state"

  project_id = var.project_id
  region     = var.region
}
