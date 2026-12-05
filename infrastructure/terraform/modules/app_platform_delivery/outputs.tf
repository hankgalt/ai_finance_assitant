output "artifact_registry_repository" {
  value = google_artifact_registry_repository.containers.name
}

output "delivery_identity" {
  value = {
    workload_identity_provider = module.delivery_identity.provider_name
    service_account_email      = module.delivery_identity.service_account_email
  }
}

output "required_services" {
  value = sort(tolist(local.required_services))
}
