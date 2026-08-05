# 01_version.tf - 프로젝트에서 사용할 Terraform CLI 버전과 AWS provider 버전 정의 하는 .tf 파일

terraform {
  required_version = ">=1.10" # 이 설정을 적용하는 데 필요한 Terraform CLI 최소 버전 정의(1.10 이상)
  required_providers {
    aws = {                     # "aws"라는 이름으로 참조할 프로바이더 정의
      source  = "hashicorp/aws" # 프로바이더 출처 : HashiCorp 공식 레지스트리의 aws 프로바이더
      version = "~>6.0"         # 버전 제약: 6.0 이상 7.0 미만 (6.x 패치/마이너 업데이트만 허용) 
    }
  }
}