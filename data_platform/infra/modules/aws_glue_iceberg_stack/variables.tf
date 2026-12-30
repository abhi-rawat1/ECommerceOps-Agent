variable "name_prefix" { type = string }
variable "bucket_name" { type = string }
variable "athena_bytes_scanned_cutoff" {
  type    = number
  default = 10737418240 # 10 GB guardrail against runaway agent queries
}
