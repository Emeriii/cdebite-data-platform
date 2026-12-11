locals {
  env_upper = upper(var.environment)
  db_name   = "CDEBITE_${local.env_upper}"
  wh_name   = "CDEBITE_WH_${local.env_upper}"
  schemas   = toset(["RAW", "STAGING", "INTERMEDIATE", "MARTS"])
  roles     = toset(["LOADER", "TRANSFORMER", "ANALYST"])
}

# 1. Database
resource "snowflake_database" "this" {
  name    = local.db_name
  comment = "CDEBite unified analytics database (${var.environment})"
}

# 2. Medallion Schemas (RAW -> STAGING -> INTERMEDIATE -> MARTS)
resource "snowflake_schema" "this" {
  for_each = local.schemas

  database = snowflake_database.this.name
  name     = each.key
  comment  = "${each.key} layer schema for CDEBite (${var.environment})"
}

# 3. Virtual Warehouse (auto-suspends after 60s to protect credits!)
resource "snowflake_warehouse" "this" {
  name                = local.wh_name
  warehouse_size      = var.warehouse_size
  auto_suspend        = 60
  auto_resume         = true
  initially_suspended = true
  comment             = "Compute warehouse for CDEBite ETL and dbt (${var.environment})"
}

# 4. Least-Privilege RBAC Roles (IAM in Snowflake)
resource "snowflake_account_role" "this" {
  for_each = local.roles

  name    = "CDEBITE_${each.key}_${local.env_upper}"
  comment = "${each.key} role for CDEBite (${var.environment})"
}

# Roll custom roles up to SYSADMIN (Snowflake RBAC best practice)
resource "snowflake_grant_account_role" "to_sysadmin" {
  for_each = local.roles

  role_name        = snowflake_account_role.this[each.key].name
  parent_role_name = "SYSADMIN"
}

# Grant USAGE on Database & Warehouse to all 3 roles
resource "snowflake_grant_privileges_to_account_role" "db_usage" {
  for_each = local.roles

  account_role_name = snowflake_account_role.this[each.key].name
  privileges        = ["USAGE"]

  on_account_object {
    object_type = "DATABASE"
    object_name = snowflake_database.this.name
  }
}

resource "snowflake_grant_privileges_to_account_role" "wh_usage" {
  for_each = local.roles

  account_role_name = snowflake_account_role.this[each.key].name
  privileges        = ["USAGE"]

  on_account_object {
    object_type = "WAREHOUSE"
    object_name = snowflake_warehouse.this.name
  }
}

# LOADER: can create tables/stages/formats in RAW
resource "snowflake_grant_privileges_to_account_role" "loader_raw" {
  account_role_name = snowflake_account_role.this["LOADER"].name
  privileges        = ["USAGE", "CREATE TABLE", "CREATE STAGE", "CREATE FILE FORMAT"]

  on_schema {
    schema_name = snowflake_schema.this["RAW"].fully_qualified_name
  }
}

# TRANSFORMER (dbt): read RAW, build tables/views in STAGING, INTERMEDIATE, MARTS
resource "snowflake_grant_privileges_to_account_role" "transformer_raw_usage" {
  account_role_name = snowflake_account_role.this["TRANSFORMER"].name
  privileges        = ["USAGE"]

  on_schema {
    schema_name = snowflake_schema.this["RAW"].fully_qualified_name
  }
}

resource "snowflake_grant_privileges_to_account_role" "transformer_write" {
  for_each = toset(["STAGING", "INTERMEDIATE", "MARTS"])

  account_role_name = snowflake_account_role.this["TRANSFORMER"].name
  privileges        = ["USAGE", "CREATE TABLE", "CREATE VIEW"]

  on_schema {
    schema_name = snowflake_schema.this[each.key].fully_qualified_name
  }
}

# ANALYST (BI/Dashboards): read-only access to MARTS
resource "snowflake_grant_privileges_to_account_role" "analyst_marts" {
  account_role_name = snowflake_account_role.this["ANALYST"].name
  privileges        = ["USAGE"]

  on_schema {
    schema_name = snowflake_schema.this["MARTS"].fully_qualified_name
  }
}

# 5. DW Network Policy (managed via Terraform; kept non-destructive for dev)
resource "snowflake_network_policy" "this" {
  name            = "CDEBITE_NET_POLICY_${local.env_upper}"
  allowed_ip_list = var.allowed_ip_list
  comment         = "Allowed IP ranges for CDEBite (${var.environment})"
}
