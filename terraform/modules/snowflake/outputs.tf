output "database_name" {
  description = "Provisioned Snowflake database name"
  value       = snowflake_database.this.name
}

output "warehouse_name" {
  description = "Provisioned Snowflake virtual warehouse name"
  value       = snowflake_warehouse.this.name
}

output "schemas" {
  description = "List of provisioned schemas"
  value       = [for s in snowflake_schema.this : s.name]
}

output "roles" {
  description = "Map of provisioned RBAC roles"
  value       = { for k, r in snowflake_account_role.this : k => r.name }
}

output "network_policy_name" {
  description = "Provisioned Snowflake network policy name"
  value       = snowflake_network_policy.this.name
}
