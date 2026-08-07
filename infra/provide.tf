provider "aws" {
  region = var.aws_region
  # 기본태그 -> 리소스에 기본 반영됨
  default_tags {
    tags = local.common_tags
  }
}