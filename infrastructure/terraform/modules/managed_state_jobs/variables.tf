variable "project_id" {
  type = string
}

variable "region" {
  type = string
}

variable "environment" {
  type = string
}

variable "backend_image" {
  type        = string
  description = "Immutable Finance Assistant backend image reference."

  validation {
    condition     = strcontains(var.backend_image, "@sha256:")
    error_message = "backend_image must be pinned by sha256 digest."
  }
}

variable "cloud_sql_proxy_image" {
  type        = string
  description = "Immutable Cloud SQL Auth Proxy image reference."

  validation {
    condition     = strcontains(var.cloud_sql_proxy_image, "@sha256:")
    error_message = "cloud_sql_proxy_image must be pinned by sha256 digest."
  }
}

variable "cloud_sql_proxy_ip_type" {
  description = "Cloud SQL Auth Proxy private transport selected by the managed-state topology."
  type        = string
  default     = "private"

  validation {
    condition     = contains(["private", "psc"], var.cloud_sql_proxy_ip_type)
    error_message = "cloud_sql_proxy_ip_type must be private or psc."
  }
}

variable "vpc_egress" {
  description = "Cloud Run VPC egress posture required by the selected network contract."
  type        = string
  default     = "PRIVATE_RANGES_ONLY"

  validation {
    condition     = contains(["PRIVATE_RANGES_ONLY", "ALL_TRAFFIC"], var.vpc_egress)
    error_message = "vpc_egress must be PRIVATE_RANGES_ONLY or ALL_TRAFFIC."
  }
}

variable "network_id" {
  type = string
}

variable "subnetwork_id" {
  type = string
}

variable "instance_connection_name" {
  type = string
}

variable "database_name" {
  type = string
}

variable "service_account_emails" {
  type = object({
    runtime   = string
    migration = string
    retention = string
  })
}
