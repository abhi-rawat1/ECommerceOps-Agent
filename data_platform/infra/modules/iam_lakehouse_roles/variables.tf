variable "name_prefix" { type = string }
variable "bucket_arn" { type = string }
variable "kms_key_arn" { type = string }
variable "trusted_principal_arns" { type = list(string) }
