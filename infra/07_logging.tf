# AWS CloudWatch 서비스 관련 설정(로그 저장/관리/조회 등 수행 서비스)
# 쿠버네티스의 컨트롤 플레인의 로그를 CloudWatch의 특정 경로에 저장, 7일간 보관 설정
resource "aws_cloudwatch_log_group" "eks" {                    # CloudWatch 로그 그룹 리소스를 "eks"라는 이름으로 생성
  name              = "/aws/eks/${local.cluster_name}/cluster" # 로그 그룹 경로/이름. EKS 컨트롤 플레인 로그가 관례적으로 쌓이는 경로 규칙(/aws/eks/{클러스터명}/cluster)을 따름
  retention_in_days = 7                                        # 7일만 보관 (비용 절약)          # 로그 보관 기간을 7일로 제한, 이후 자동 삭제되어 스토리지 비용 절감

  tags = {
    Name = "${local.cluster_name}-cluster-log" # 이름 태그 (예: trendex-eks-auto-dev-cluster-log)
  }
}