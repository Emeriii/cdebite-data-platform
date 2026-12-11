variable "environment" {
  description = "Deployment environment (dev or prod)"
  type        = string

  validation {
    condition     = contains(["dev", "prod"], var.environment)
    error_message = "Environment must be either 'dev' or 'prod'."
  }
}

variable "warehouse_size" {
  description = "Snowflake virtual warehouse compute size"
  type        = string
  default     = "X-SMALL"
}

variable "allowed_ip_list" {
  description = "CIDR IP ranges permitted by the Snowflake network policy"
  type        = list(string)
  default     = ["0.0.0.0/0"]
}
