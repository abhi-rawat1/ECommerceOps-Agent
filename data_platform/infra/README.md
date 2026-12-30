# Deployable Terraform Packages (`data_platform/infra/`)

Each environment stack provisions an **independent KMS-encrypted S3 lakehouse bucket**, **least-privilege IAM roles** (separating pipeline RW from `agent_readonly`), and its **cloud-specific catalog & compute**:

- `envs/aws/`: S3 + IAM + MSK/Kinesis (`broker_mode`) + Glue Databases (`bronze`, `silver`, `gold`) + cost-guarded Athena workgroup (`bytes_scanned_cutoff_per_query = 10 GB`).
- `envs/databricks/`: S3 + IAM + Unity Catalog Storage Credential, External Location, Catalog/Schemas, Serverless SQL Warehouse (`auto_stop_mins = 5`).
- `envs/snowflake/`: S3 + IAM + Snowflake Database/Schemas, X-Small auto-suspending warehouses (`auto_suspend = 60`), Resource Monitor, Read-Only Agent Role. (Pair with `part_c_cloud_native/snowflake_native/01_external_volume_and_stages.sql` for `CREATE EXTERNAL VOLUME`.)

## Deploy an environment
```bash
cd data_platform/infra/envs/aws   # or databricks / snowflake
cp terraform.tfvars.example terraform.tfvars
# Populate credentials via env vars (never commit secrets or tfvars!)
terraform init
terraform plan
terraform apply
```
