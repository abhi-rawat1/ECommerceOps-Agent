variable "env" { type = string }
variable "aws_region" {
  type    = string
  default = "us-east-1"
}
variable "bucket_name" { type = string }
variable "catalog_name" { type = string }
variable "databricks_host" { type = string }
variable "databricks_aws_principal_arns" { type = list(string) }
