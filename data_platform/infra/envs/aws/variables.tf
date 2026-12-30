variable "env" { type = string }
variable "aws_region" {
  type    = string
  default = "us-east-1"
}
variable "bucket_name" { type = string }
variable "broker_mode" {
  type    = string
  default = "kinesis"
}
variable "trusted_principal_arns" { type = list(string) }
variable "subnet_ids" {
  type    = list(string)
  default = []
}
variable "security_group_ids" {
  type    = list(string)
  default = []
}
