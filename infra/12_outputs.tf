# 만들어진 정보를 기반 => 리소스명, id, arn등 동적으로 만들어진 값 
# => 쿠버네티스 mainfest(구성 정보) 등등 동적 설정하기 위해 필요한 값은 출력 
# 필요한 곳에 쓰이니까 출력한다. 
# 터미널이나 다음 스크립트가 읽어갈 수 있는 형태로 "출력"

# ─────────────────────────────────────────────
# EKS 정보
# ─────────────────────────────────────────────
output "aws_region" {
  value = var.aws_region
}
# 클러스터 이름 
output "cluster_name" {
  value = aws_eks_cluster.main.name
}
# 클러스터 엔드포인트(동적) -> 접근 주소 
output "cluster_endpoint" {
  value = aws_eks_cluster.main.endpoint
}
# 클러스터 이름 시크릿 그룹 id (동적 구성)
output "cluster_security_group_id" {
  value = aws_eks_cluster.main.vpc_config[0].cluster_security_group_id
}
# node_role의 arn 값 (동적)
output "auto_mode_node_role_arn" {
  value = aws_iam_role.eks_auto_node.arn
}

# 이거 안 넣은 이유? 
# kubectl 연결 설정에 사용할 명령
# 로컬 pc -> kubectl CLI 이용 -> 쿠버네티스 접속 -> API Server 통신 -> 관리/지시/ ... 수행
# 리전, 클러스터 정보 필요 -> 구성 업데이트 명령어
output "kubeconfig_command" {
  value = "aws eks update-kubeconfig --region ${var.aws_region} --name ${aws_eks_cluster.main.name}"
}

# ─────────────────────────────────────────────
# VPC/Subnet 정보
# ─────────────────────────────────────────────
# VPC 
output "vpc_id" {
  value = aws_vpc.main.id
}
# 퍼블릭 서브넷 id 값들 
output "public_subnet_ids" {
  value = values(aws_subnet.public)[*].id
}
# 앱 서브넷 id 값들 
output "app_subnet_ids" {
  value = values(aws_subnet.app)[*].id
}
# db 서브넷 id 값들
output "db_subnet_ids" {
  value = values(aws_subnet.db)[*].id
}

# ─────────────────────────────────────────────
# ECR 정보
# ─────────────────────────────────────────────
output "was_ecr_repository_url" {
  value = aws_ecr_repository.this["was"].repository_url
}
output "api_ecr_repository_url" {
  value = aws_ecr_repository.this["api"].repository_url
}
output "web_ecr_repository_url" {
  value = aws_ecr_repository.this["web"].repository_url
}
output "batch_ecr_repository_url" {
  value = aws_ecr_repository.this["batch"].repository_url
}

# GitHub Actions 변수(ECR_*_REPOSITORY)에 등록할 저장소 이름 (registry 접두어 없음)
output "was_ecr_repository_name" {
  value = aws_ecr_repository.this["was"].name
}
output "api_ecr_repository_name" {
  value = aws_ecr_repository.this["api"].name
}
output "web_ecr_repository_name" {
  value = aws_ecr_repository.this["web"].name
}
output "batch_ecr_repository_name" {
  value = aws_ecr_repository.this["batch"].name
}

# ─────────────────────────────────────────────
# RDS 정보
# ─────────────────────────────────────────────
# db 액세스하는 엔드 포인트 -> db의 host 정보 (동적)
output "rds_endpoint" {
  value = aws_db_instance.mysql.address
}
# port 
output "rds_port" {
  value = aws_db_instance.mysql.port
}
# 디비명(최초 구성하는)
output "rds_db_name" {
  value = var.db_name
}

# 비밀번호 자체가 아니라 Secrets Manager의 ARN이며 출력 시 숨김 처리한다.
# 비번 접근하도록 -> arn 제공
output "rds_master_secret_arn" {
  value     = aws_db_instance.mysql.master_user_secret[0].secret_arn
  sensitive = true
}

# ─────────────────────────────────────────────
# GitHub Actions CI 정보
# ─────────────────────────────────────────────
# GitHub 저장소 변수 AWS_ROLE_ARN에 넣을 값
output "github_actions_ci_role_arn" {
  value = var.enable_github_actions_ci ? aws_iam_role.github_actions_ci[0].arn : null
}