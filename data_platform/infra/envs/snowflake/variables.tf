variable "env" { type = string }
variable "aws_region" {
  type    = string
  default = "us-east-1"
}
variable "bucket_name" { type = string }
variable "database_name" { type = string }
variable "snowflake_account" { type = string }
variable "snowflake_user" { type = string }
variable "snowflake_aws_principal_arns" { type = list(string) }
