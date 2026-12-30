resource "databricks_storage_credential" "lakehouse" {
  name = "${var.catalog_name}_s3_cred"
  aws_iam_role {
    role_arn = var.iam_role_arn
  }
}

resource "databricks_external_location" "lakehouse" {
  name            = "${var.catalog_name}_ext_loc"
  url             = "s3://${var.bucket_name}/"
  credential_name = databricks_storage_credential.lakehouse.id
}

resource "databricks_catalog" "ecommerce" {
  name         = var.catalog_name
  storage_root = "s3://${var.bucket_name}/warehouse/"
  comment      = "ECommerceOps Iceberg v2 Lakehouse (${var.env})"
}

resource "databricks_schema" "layers" {
  for_each     = toset(["bronze", "silver", "gold"])
  catalog_name = databricks_catalog.ecommerce.id
  name         = each.key
}

resource "databricks_sql_endpoint" "agent_sql" {
  name                      = "${var.catalog_name}-agent-sql"
  cluster_size              = "2X-Small"
  enable_serverless_compute = true
  auto_stop_mins            = 5
}
