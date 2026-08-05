provider "aws" {          # AWS 프로바이더 설정 블록 (이 구성이 AWS와 통신하는 방식 정의)
  region = var.aws_region # API 요청을 보낼 AWS 리전을 변수값으로 지정 (예: "ap-southeast-1")

  # 기본 태그 -> 리소스에 기본 반영됨 
  default_tags {             # 이 프로바이더로 생성되는 모든 리소스에 자동 적용될 기본 태그 블록
    tags = local.common_tags # 앞서 정의한 common_tags(Project, Environment, ManageBy, Version)를 기본 태그로 사용
  }
}