output "raw_lake_bucket_name" {
  description = "Name of the dev Raw Data Lake S3 bucket"
  value       = module.raw_data_lake.bucket_name
}

output "raw_lake_bucket_arn" {
  description = "ARN of the dev Raw Data Lake S3 bucket"
  value       = module.raw_data_lake.bucket_arn
}

output "snowflake_database_name" {
  description = "Snowflake dev database name"
  value       = module.snowflake.database_name
}

output "snowflake_warehouse_name" {
  description = "Snowflake dev warehouse name"
  value       = module.snowflake.warehouse_name
}

output "snowflake_roles" {
  description = "Snowflake dev RBAC roles"
  value       = module.snowflake.roles
}

output "snowflake_network_policy" {
  description = "Snowflake dev network policy"
  value       = module.snowflake.network_policy_name
}
