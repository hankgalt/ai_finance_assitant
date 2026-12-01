output "bucket_name" {
  description = "Protected staging state bucket shared by isolated state prefixes."
  value       = google_storage_bucket.staging.name
}
