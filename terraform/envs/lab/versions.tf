terraform {
  required_version = ">= 1.10"

  # bucket, region và profile nằm trong backend.hcl do make bootstrap sinh ra.
  backend "s3" {
    key          = "envs/lab/terraform.tfstate"
    encrypt      = true
    use_lockfile = true
  }

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

provider "aws" {
  profile = var.aws_profile
  region  = var.region

  default_tags {
    tags = {
      Project     = var.project_name
      Environment = var.environment
      Role        = "platform"
      ManagedBy   = "terraform"
    }
  }
}
