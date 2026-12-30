resource "aws_glue_catalog_database" "layers" {
  for_each     = toset(["bronze", "silver", "gold"])
  name         = each.key
  location_uri = "s3://${var.bucket_name}/warehouse/${each.key}/"
}

resource "aws_athena_workgroup" "agent" {
  name = "${var.name_prefix}-agent-wg"
  configuration {
    enforce_workgroup_configuration    = true
    bytes_scanned_cutoff_per_query     = var.athena_bytes_scanned_cutoff
    publish_cloudwatch_metrics_enabled = true
    result_configuration {
      output_location = "s3://${var.bucket_name}/athena-results/"
      encryption_configuration {
        encryption_option = "SSE_S3"
      }
    }
  }
}
