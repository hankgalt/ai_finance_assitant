output "staging_state_bucket" {
  description = "Bucket that holds isolated bootstrap, foundation, and workload state prefixes."
  value       = module.terraform_state.bucket_name
}
