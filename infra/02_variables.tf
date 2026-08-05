# ────────────────────────────────────────────────
# 공통 환경 변수
# ────────────────────────────────────────────────
variable "aws_region" {
  description = "AWS 리전"
  type        = string
  default     = "ap-southeast-1"
}
variable "project_name" {
  description = "리소스명에 사용할 프로젝트명"
  type        = string
  default     = "trendex-eks-auto"
}
variable "environment" {
  description = "구동 환경"
  type        = string
  default     = "dev"
}

# ────────────────────────────────────────────────
# VPC, 서브넷(2개), AZ, CIDR <- 네트워크 관련 변수
# ────────────────────────────────────────────────

variable "vpc_cidr" {
  description = "VPC CIDR"
  type        = string
  default     = "10.0.0.0/16"
}
variable "availability_zones" {
  description = "Multi-AZ 구성에 사용할 가용 영역 2개"
  type        = list(string)
  default     = ["ap-southeast-1a", "ap-southeast-1c"] # 리전에 맞게 구성
  # 유효성 검사 표기 (가용 영역이 2개 이하이거나, c존이 없는 경우)
  validation {
    condition     = length(var.availability_zones) == 2
    error_message = "본 구성은 정확하게 2개의 가용 영역을 사용합니다."
  }
}
variable "public_subnet_cidrs" {
  description = "Public Subnet CIDR 목록"
  type        = list(string)
  default     = ["10.0.1.0/24", "10.0.2.0/24"]
}
variable "app_subnet_cidrs" {
  description = "EKS Auto Mode Node/Pod용 Private Subnet CIDR 목록"
  type        = list(string)
  default     = ["10.0.11.0/24", "10.0.12.0/24"]
}
variable "db_subnet_cidrs" {
  description = "RDS 전용 Private Subnet CIDR 목록"
  type        = list(string)
  default     = ["10.0.21.0/24", "10.0.22.0/24"]
}

# ────────────────────────────────────────────────
# EKS 설정 관련 변수
# ────────────────────────────────────────────────

variable "kubernetes_version" {
  description = "EKS Kubernetes 버전"
  type        = string
  # 보수적으로 최신 버전 바로 하위 버전 사용 (현재 사용 컨셉상 최신 버전 문제 없음)
  default = "1.35"
}
variable "cluster_endpoint_public_access_cidrs" {
  description = "EKS Public API 접근 CIDR. 용도에 따라 제한할 수 있음. 실제는 개발자 IP 등 한정"
  type        = list(string)
  default     = ["0.0.0.0/0"]
}
# 어떻게 추가할 수 있는지 확인 필요함. 
variable "additional_admin_role_arns" {
  description = "EKS 추가 관리자 IAM ROLE ARN 목록"
  type        = set(string)
  default     = []
}


# ────────────────────────────────────────────────
# RDS 설정 관련 변수
# ────────────────────────────────────────────────

variable "db_instance_class" {
  description = "DB 인스턴스 클래스"
  type        = string
  default     = "db.t3.micro"
}
variable "db_allocated_storage" {
  description = "RDS 초기 스토리지 용량(GB)"
  type        = number
  default     = 20
}
variable "db_name" {
  description = "초기 생성 데이터베이스 이름"
  type        = string
  default     = "etf"
}
variable "db_username" {
  description = "RDS 관리자 이름"
  type        = string
  default     = "admin"
}