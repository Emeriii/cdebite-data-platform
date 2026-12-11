variable "bucket_name" {
  description = "Globally unique name for the Raw Data Lake S3 bucket"
  type        = string
}

variable "environment" {
  description = "Deployment environment (dev or prod)"
  type        = string

  validation {
    condition     = contains(["dev", "prod"], var.environment)
    error_message = "Environment must be either 'dev' or 'prod'."
  }
}

variable "transition_to_ia_days" {
  description = "Days after which raw Parquet files move to cheaper S3 Standard-IA storage"
  type        = number
  default     = 90
}
