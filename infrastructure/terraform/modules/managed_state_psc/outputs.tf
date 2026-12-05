output "instance_name" {
  value = google_sql_database_instance.postgres.name
}

output "instance_connection_name" {
  value = google_sql_database_instance.postgres.connection_name
}

output "database_name" {
  value = google_sql_database.application.name
}

output "psc_address" {
  value = google_compute_address.database_psc.address
}

output "psc_dns_name" {
  value = google_sql_database_instance.postgres.dns_name
}
