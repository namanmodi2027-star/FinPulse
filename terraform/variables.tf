variable "aws_region" {
  description = "AWS region for all resources."
  type        = string
  default     = "ap-south-1" # Mumbai
}

variable "bucket_base_name" {
  description = "Globally unique prefix. Buckets become <base>-raw and <base>-curated."
  type        = string

  validation {
    # "-curated" adds 8 chars and S3 allows 63, so the base can be at most 55.
    condition     = can(regex("^[a-z0-9][a-z0-9-]{1,53}[a-z0-9]$", var.bucket_base_name))
    error_message = "Use 3-55 lowercase letters, digits or hyphens, starting and ending with a letter or digit."
  }
}

variable "alert_email" {
  description = "Receives budget alerts and Lambda failure alarms."
  type        = string

  validation {
    condition     = can(regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$", var.alert_email))
    error_message = "Must be a valid email address."
  }
}

variable "raw_retention_days" {
  description = "Days before raw NAVAll.txt files are deleted."
  type        = number
  default     = 30
}

variable "curated_retention_days" {
  description = "Days before curated Parquet is deleted. 400 keeps a full year for the 1Y history/return."
  type        = number
  default     = 400
}

variable "log_retention_days" {
  description = "CloudWatch Logs retention for the Lambda log groups."
  type        = number
  default     = 7
}

variable "athena_bytes_scanned_cutoff" {
  description = "Athena cancels any single query that would scan more than this."
  type        = number
  default     = 104857600 # 100 MB
}

variable "lambda_runtime" {
  description = "Python runtime for both Lambdas (must match the pandas layer)."
  type        = string
  default     = "python3.13"
}

variable "pandas_layer_arn" {
  description = "AWS-managed 'AWS SDK for pandas' layer (pandas + pyarrow), free to use."
  type        = string
  default     = "arn:aws:lambda:ap-south-1:336392948345:layer:AWSSDKPandas-Python313:18"
}

variable "force_destroy_buckets" {
  description = "Let `terraform destroy` delete buckets that still contain files."
  type        = bool
  default     = true
}
