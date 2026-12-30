resource "snowflake_database" "ecommerce" {
  name    = var.database_name
  comment = "ECommerceOps Iceberg v2 Lakehouse (${var.env}) - s3://${var.bucket_name}/warehouse/"
}

resource "snowflake_schema" "layers" {
  for_each = toset(["BRONZE", "SILVER", "GOLD"])
  database = snowflake_database.ecommerce.name
  name     = each.key
}

resource "snowflake_warehouse" "transform" {
  name           = "${var.database_name}_TRANSFORM_WH"
  warehouse_size = "X-SMALL"
  auto_suspend   = 60
  auto_resume    = true
}

resource "snowflake_warehouse" "agent_readonly" {
  name           = "${var.database_name}_AGENT_RO_WH"
  warehouse_size = "X-SMALL"
  auto_suspend   = 60
  auto_resume    = true
}

resource "snowflake_account_role" "agent_readonly" {
  name = "${var.database_name}_AGENT_READONLY"
}

resource "snowflake_resource_monitor" "agent_budget" {
  name         = "${var.database_name}_MONITOR"
  credit_quota = 50
  frequency    = "MONTHLY"
  notify_triggers  = [75, 90]
  suspend_triggers = [100]
}
