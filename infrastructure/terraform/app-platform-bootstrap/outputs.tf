output "staging_state_bucket" {
  description = "Bucket that holds isolated bootstrap, delivery, foundation, and attachment state prefixes."
  value       = module.terraform_state.bucket_name
}
