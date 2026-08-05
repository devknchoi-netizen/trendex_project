# ────────────────────────────────────────────────
# 공통 환경 변수
# ────────────────────────────────────────────────
variable "aws_region" {          # "aws_region"이라는 입력 변수 선언
  description = "AWS 리전"         # 설명: 리소스를 배포할 AWS 리전을 지정하는 변수임을 명시
  type        = string           # 문자열 타입만 허용
  default     = "ap-southeast-1" # 값을 안 주면 사용할 기본 리전 (싱가포르)
}
variable "project_name" {          # "project_name"이라는 입력 변수 선언
  description = "리소스명에 사용할 프로젝트명"  # 설명: 다른 리소스 이름 짓는 데 재사용될 접두어라는 용도 명시
  type        = string             # 문자열 타입만 허용
  default     = "trendex-eks-auto" # 값을 안 주면 사용할 기본 프로젝트명
}
variable "environment" { # "environment"라는 입력 변수 선언
  description = "구동 환경"  # 설명: dev/staging/prod 같은 배포 환경을 구분하는 변수임을 명시
  type        = string   # 문자열 타입만 허용
  default     = "dev"    # 값을 안 주면 dev 환경으로 간주
}

# ────────────────────────────────────────────────
# VPC, 서브넷(2개), AZ, CIDR <- 네트워크 관련 변수
# ────────────────────────────────────────────────

variable "vpc_cidr" {         # "vpc_cidr"이라는 입력 변수 선언
  description = "VPC CIDR"    # 설명: VPC의 IP 주소 대역을 지정하는 변수임을 명시
  type        = string        # 문자열 타입만 허용
  default     = "10.0.0.0/16" # 값을 안 주면 사용할 기본 CIDR 대역 (65,536개 IP)
}
variable "availability_zones" {                        # "availability_zones"라는 입력 변수 선언
  description = "Multi-AZ 구성에 사용할 가용 영역 2개"            # 설명: Multi-AZ 구성용으로 AZ 2개를 지정하는 변수임을 명시
  type        = list(string)                           # 문자열 리스트 타입만 허용
  default     = ["ap-southeast-1a", "ap-southeast-1c"] # 리전에 맞게 구성   # 값을 안 주면 싱가포르 리전의 a존/c존을 기본 사용, 리전 바꾸면 이 값도 맞춰야 함
  # 유효성 검사 표기 (가용 영역이 2개 이하이거나, c존이 없는 경우)
  validation {                                          # 사용자가 넣은 값에 대한 검증 블록
    condition     = length(var.availability_zones) == 2 # 조건: 리스트 길이가 정확히 2여야 함
    error_message = "본 구성은 정확하게 2개의 가용 영역을 사용합니다."      # 조건 불만족 시 표시할 에러 메시지
  }
}
variable "public_subnet_cidrs" {               # "public_subnet_cidrs"라는 입력 변수 선언
  description = "Public Subnet CIDR 목록"        # 설명: 퍼블릭 서브넷들의 CIDR 목록임을 명시
  type        = list(string)                   # 문자열 리스트 타입만 허용
  default     = ["10.0.1.0/24", "10.0.2.0/24"] # 기본값: AZ별 퍼블릭 서브넷 2개 CIDR
}
variable "app_subnet_cidrs" {                                    # "app_subnet_cidrs"라는 입력 변수 선언
  description = "EKS Auto Mode Node/Pod용 Private Subnet CIDR 목록" # 설명: EKS 노드/파드용 프라이빗 서브넷 CIDR임을 명시
  type        = list(string)                                     # 문자열 리스트 타입만 허용
  default     = ["10.0.11.0/24", "10.0.12.0/24"]                 # 기본값: AZ별 앱(EKS)용 프라이빗 서브넷 2개 CIDR
}
variable "db_subnet_cidrs" {                     # "db_subnet_cidrs"라는 입력 변수 선언
  description = "RDS 전용 Private Subnet CIDR 목록"  # 설명: RDS 전용 프라이빗 서브넷 CIDR임을 명시
  type        = list(string)                     # 문자열 리스트 타입만 허용
  default     = ["10.0.21.0/24", "10.0.22.0/24"] # 기본값: AZ별 DB용 프라이빗 서브넷 2개 CIDR
}

# ────────────────────────────────────────────────
# EKS 설정 관련 변수
# ────────────────────────────────────────────────

variable "kubernetes_version" {     # "kubernetes_version"이라는 입력 변수 선언
  description = "EKS Kubernetes 버전" # 설명: EKS 클러스터에 사용할 쿠버네티스 버전임을 명시
  type        = string              # 문자열 타입만 허용
  # 보수적으로 최신 버전 바로 하위 버전 사용 (현재 사용 컨셉상 최신 버전 문제 없음)
  default = "1.35" # 값을 안 주면 사용할 기본 쿠버네티스 버전
}
variable "cluster_endpoint_public_access_cidrs" {                          # "cluster_endpoint_public_access_cidrs"라는 입력 변수 선언
  description = "EKS Public API 접근 CIDR. 용도에 따라 제한할 수 있음. 실제는 개발자 IP 등 한정" # 설명: EKS 퍼블릭 API 접근 허용 CIDR임을 명시, 운영 시 좁혀야 함을 함께 기록
  type        = list(string)                                               # 문자열 리스트 타입만 허용
  default     = ["0.0.0.0/0"]                                              # 기본값: 모든 IP 허용 (개발 편의용, 운영 시 제한 필요)
}
# 어떻게 추가할 수 있는지 확인 필요함. 
variable "additional_admin_role_arns" {      # "additional_admin_role_arns"라는 입력 변수 선언
  description = "EKS 추가 관리자 IAM ROLE ARN 목록" # 설명: EKS 클러스터에 관리자 권한을 추가로 줄 IAM Role ARN 목록임을 명시
  type        = set(string)                  # 문자열 집합(set) 타입만 허용 - 순서 없고 중복 불가
  default     = []                           # 기본값: 빈 집합, 추가 관리자 없음
}


# ────────────────────────────────────────────────
# RDS 설정 관련 변수
# ────────────────────────────────────────────────

variable "db_instance_class" { # "db_instance_class"라는 입력 변수 선언
  description = "DB 인스턴스 클래스"  # 설명: RDS 인스턴스의 사양을 지정하는 변수임을 명시
  type        = string         # 문자열 타입만 허용
  default     = "db.t3.micro"  # 기본값: 저렴한 버스터블 인스턴스 클래스
}
variable "db_allocated_storage" {    # "db_allocated_storage"라는 입력 변수 선언
  description = "RDS 초기 스토리지 용량(GB)" # 설명: RDS에 할당할 초기 스토리지 크기(GB)임을 명시
  type        = number               # 숫자 타입만 허용
  default     = 20                   # 기본값: 20GB
}
variable "db_name" {              # "db_name"이라는 입력 변수 선언
  description = "초기 생성 데이터베이스 이름" # 설명: RDS 생성 시 자동으로 만들어질 초기 DB 이름임을 명시
  type        = string            # 문자열 타입만 허용
  default     = "etf"             # 기본값: "etf"라는 이름의 DB 생성
}
variable "db_username" {     # "db_username"이라는 입력 변수 선언
  description = "RDS 관리자 이름" # 설명: RDS 마스터 계정 사용자명임을 명시
  type        = string       # 문자열 타입만 허용
  default     = "admin"      # 기본값: 관리자 계정명 "admin"
}