output "foundation" {
  value = {
    artifact_registry_repository = module.foundation.artifact_registry_repository
    delivery_identity            = module.foundation.delivery_identity
    service_account_emails       = module.foundation.service_account_emails
    managed_state                = module.foundation.managed_state
    integration_bundle_digest    = module.foundation.integration_bundle_digest
  }
}
