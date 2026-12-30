resource "aws_kinesis_stream" "feeds" {
  for_each         = var.broker_mode == "kinesis" ? toset(var.feeds) : toset([])
  name             = "${var.name_prefix}-${each.key}"
  retention_period = 48
  stream_mode_details {
    stream_mode = "ON_DEMAND"
  }
}

resource "aws_msk_cluster" "main" {
  count                  = var.broker_mode == "msk" ? 1 : 0
  cluster_name           = "${var.name_prefix}-msk"
  kafka_version          = "3.6.0"
  number_of_broker_nodes = 3

  broker_node_group_info {
    instance_type   = "kafka.m5.large"
    client_subnets  = var.subnet_ids
    security_groups = var.security_group_ids
    storage_info {
      ebs_storage_info { volume_size = 100 }
    }
  }

  client_authentication {
    sasl {
      iam = true
    }
  }
}
