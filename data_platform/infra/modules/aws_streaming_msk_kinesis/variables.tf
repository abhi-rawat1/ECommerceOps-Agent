variable "name_prefix" { type = string }
variable "broker_mode" {
  type    = string
  default = "kinesis" # "kinesis" or "msk"
}
variable "feeds" {
  type    = list(string)
  default = ["orders", "order_items", "shipments", "inventory"]
}
variable "subnet_ids" {
  type    = list(string)
  default = []
}
variable "security_group_ids" {
  type    = list(string)
  default = []
}
