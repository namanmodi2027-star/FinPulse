terraform {
  required_version = ">= 1.6.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.4"
    }
  }
}

# No keys here: credentials come from your AWS CLI login
# (export AWS_PROFILE=finpulse after `aws login`).
provider "aws" {
  region = var.aws_region

  # Tag everything so Cost Explorer can show "what did FinPulse cost?"
  default_tags {
    tags = {
      Project   = "finpulse"
      ManagedBy = "terraform"
    }
  }
}
