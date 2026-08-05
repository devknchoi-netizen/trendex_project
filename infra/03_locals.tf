locals {
  # 클러스터명 -> 리전 내 EKS -> 클러스터를 구분하여 사용
  cluster_name = "${var.project_name}-${var.environment}"
  # project_name과 environment를 조합해 EKS 클러스터명 생성 (예: "trendex-eks-auto-dev")
  # 같은 리전에 여러 환경(dev/staging/prod)을 배포해도 클러스터명이 겹치지 않도록 구분하는 용도

  # Multi-az 관련 ("a", "c") 리소스 사용 시 for_each 키로 활용
  az_keys = ["a", "c"]
  # AZ를 식별할 짧은 키 목록. 인덱스 대신 "a", "c" 문자를 키로 써서
  # for_each 사용 시 리소스 주소가 az_keys[0]처럼 숫자가 아닌 의미 있는 이름으로 남게 됨

  public_subnets = {
    for index, key in local.az_keys : key => {
      # az_keys를 순회하며 (index=0,"a"), (index=1,"c") 형태로 key-value 맵 생성
      az = var.availability_zones[index]
      # 같은 인덱스의 availability_zones 값을 매칭 (0→"ap-southeast-1a", 1→"ap-southeast-1c")
      cidr = var.public_subnet_cidrs[index]
      # 같은 인덱스의 public_subnet_cidrs 값을 매칭 (0→"10.0.1.0/24", 1→"10.0.2.0/24")
    }
  }
  # 위의 구성으로 나오는 최종 결과
  #   public_subnets = {
  #     a = {
  #         az   = "ap-southeast-1a"
  #         cidr = "10.0.1.0/24"
  #     }
  #     c= {
  #         az   = "ap-southeast-1c"
  #         cidr = "10.0.2.0/24"
  #     }
  #   }
  # (주석으로 실제 생성될 결과 예시를 미리 보여줌 - 코드 이해를 돕는 문서화 목적)

  # 가용 영역이 변경되거나 추가/감소되거나, cidr 구성이 변경 시 자동 처리되게 재구성
  # (주석: az_keys, availability_zones, subnet_cidrs 변수만 바꾸면 이 local 블록이 알아서 재계산됨을 설명)
  app_subnets = {
    for index, key in local.az_keys : key => {
      az   = var.availability_zones[index]
      cidr = var.app_subnet_cidrs[index]
    }
  }
  # public_subnets와 동일한 패턴으로, EKS 노드/파드용 서브넷 맵을 AZ 키 기준으로 생성

  db_subnets = {
    for index, key in local.az_keys : key => {
      az   = var.availability_zones[index]
      cidr = var.db_subnet_cidrs[index]
    }
  }
  # 동일한 패턴으로, RDS 전용 서브넷 맵을 AZ 키 기준으로 생성

  # 모든 aws 리소스에 공통으로 적용 
  common_tags = {
    Project = var.project_name
    # 모든 리소스에 프로젝트명 태그 부여 (비용 추적, 리소스 식별용)
    Environment = var.environment
    # 모든 리소스에 환경(dev/prod 등) 태그 부여
    ManageBy = "Terraform"
    # 이 리소스가 Terraform으로 관리됨을 표시 (콘솔에서 수동 변경 방지 경고 용도로도 활용)
    Version = "pjt-trendex-eks-auto-v1"
    # 이 구성 자체의 버전/식별 태그 (프로젝트 버전 관리용)
  }
}