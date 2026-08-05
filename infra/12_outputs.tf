# 만들어진 정보를 기반 => 리소스명, id, arn등 동적으로 만들어진 값 
# => 쿠버네티스 mainfest(구성 정보) 등등 동적 설정하기 위해 필요한 값은 출력 
# 필요한 곳에 쓰이니까 출력한다. 
# 터미널이나 다음 스크립트가 읽어갈 수 있는 형태로 "출력"
# (파일 상단 주석: output의 존재 이유 - apply 후 동적으로 생성된 값을 다음 단계(kubectl, CI/CD 스크립트 등)가 읽어갈 수 있게 외부로 노출한다는 설계 원칙)

# ───────────────────────────────────────────── 
# EKS 정보
# ─────────────────────────────────────────────
output "aws_region" {    # "aws_region"이라는 출력값 선언
  value = var.aws_region # var.aws_region 값을 그대로 출력 (스크립트가 리전 재입력 없이 재사용 가능)
}
# 클러스터 이름 
output "cluster_name" {             # 클러스터 이름 출력
  value = aws_eks_cluster.main.name # 실제 생성된 EKS 클러스터 리소스의 name 속성 참조
}
# 클러스터 엔드포인트(동적) -> 접근 주소 
output "cluster_endpoint" {             # API 서버 접근 주소 출력
  value = aws_eks_cluster.main.endpoint # apply 완료 후에야 알 수 있는 동적 값(클러스터 생성 시 AWS가 발급)
}
# 클러스터 이름 시크릿 그룹 id (동적 구성)
output "cluster_security_group_id" {                                   # EKS Auto Mode가 자동 생성한 클러스터 보안그룹 ID 출력
  value = aws_eks_cluster.main.vpc_config[0].cluster_security_group_id # RDS SG 등 다른 리소스/스크립트가 이 값을 참조할 수 있도록 노출
}
# node_role의 arn 값 (동적)
output "auto_mode_node_role_arn" {       # 워커 노드 IAM Role ARN 출력
  value = aws_iam_role.eks_auto_node.arn # 추후 이 Role에 정책을 추가로 붙이거나 신뢰관계를 확인할 때 활용
}

# 이거 안 넣은 이유? 
# kubectl 연결 설정에 사용할 명령
# 로컬 pc -> kubectl CLI 이용 -> 쿠버네티스 접속 -> API Server 통신 -> 관리/지시/ ... 수행
# 리전, 클러스터 정보 필요 -> 구성 업데이트 명령어
# (주석: 처음엔 뺄까 고민했지만, kubectl 접속 준비를 위한 명령어 자체를 출력해두면 편리하다는 이유로 포함했다는 설계 메모)
output "kubeconfig_command" {                                                                        # kubeconfig 갱신용 CLI 명령어 문자열 출력
  value = "aws eks update-kubeconfig --region ${var.aws_region} --name ${aws_eks_cluster.main.name}" # var.aws_region과 클러스터 이름을 조합해 바로 복붙 가능한 명령어 생성
}

# ─────────────────────────────────────────────
# VPC/Subnet 정보
# ─────────────────────────────────────────────
# VPC 
output "vpc_id" { # VPC ID 출력
  value = aws_vpc.main.id
}
# 퍼블릭 서브넷 id 값들 
output "public_subnet_ids" {              # 퍼블릭 서브넷 ID 목록 출력
  value = values(aws_subnet.public)[*].id # public_subnets 맵(a,c)의 값들에서 id만 추출한 리스트 (키 순서대로 정렬됨)
}
# 앱 서브넷 id 값들 
output "app_subnet_ids" { # 앱(EKS) 서브넷 ID 목록 출력
  value = values(aws_subnet.app)[*].id
}
# db 서브넷 id 값들
output "db_subnet_ids" { # DB 서브넷 ID 목록 출력
  value = values(aws_subnet.db)[*].id
}

# ─────────────────────────────────────────────
# ECR 정보
# ─────────────────────────────────────────────
output "was_ecr_repository_url" {                       # was 컴포넌트 ECR 저장소 URL 출력
  value = aws_ecr_repository.this["was"].repository_url # for_each로 생성된 저장소 맵에서 "was" 키 값만 콕 집어 참조
}
output "web_ecr_repository_url" { # web 컴포넌트 ECR 저장소 URL 출력
  value = aws_ecr_repository.this["web"].repository_url
}
output "batch_ecr_repository_url" { # batch 컴포넌트 ECR 저장소 URL 출력
  value = aws_ecr_repository.this["batch"].repository_url
}

# ─────────────────────────────────────────────
# RDS 정보
# ─────────────────────────────────────────────
# db 액세스하는 엔드 포인트 -> db의 host 정보 (동적)
output "rds_endpoint" {                 # RDS 접속 호스트 출력
  value = aws_db_instance.mysql.address # endpoint(host:port) 대신 host만 있는 address 사용
}
# port 
output "rds_port" { # RDS 접속 포트 출력
  value = aws_db_instance.mysql.port
}
# 디비명(최초 구성하는)
output "rds_db_name" { # 초기 생성된 DB 이름 출력
  value = var.db_name  # 리소스 속성이 아니라 입력 변수를 그대로 참조 (같은 값이지만 출처가 다름)
}

# 비밀번호 자체가 아니라 Secrets Manager의 ARN이며 출력 시 숨김 처리한다.
# 비번 접근하도록 -> arn 제공
output "rds_master_secret_arn" {                                     # RDS 마스터 비밀번호가 저장된 Secret ARN 출력
  value     = aws_db_instance.mysql.master_user_secret[0].secret_arn # 실제 비밀번호가 아니라 Secrets Manager의 참조 주소(ARN)만 노출
  sensitive = true                                                   # terraform plan/apply 콘솔 출력에서 값을 마스킹 처리 (state 파일 자체엔 남지만 터미널 노출은 방지)
}