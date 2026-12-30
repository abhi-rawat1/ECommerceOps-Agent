variable "bucket_name" { type = string }
variable "env" { type = string }
variable "platform" { type = string }
variable "tags" {
  type    = map(string)
  default = {}
}
