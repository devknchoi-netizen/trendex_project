# ────────────────────────────────────────────────
# RDS 보안 그룹
# EKS 클러스터(Auto Mode)가 자동 생성한 클러스터 보안 그룹에서만
# 3306(MySQL) 포트로 접근을 허용
# ────────────────────────────────────────────────
resource "aws_security_group" "rds" {
  # 보안 그룹 이름  
  name        = "${local.cluster_name}-rds-sg"
  # eks 클러스터에서만 rds에 접근 가능
  description = "MySQL access only from EKS cluster (WAS/batch pods)"

  vpc_id      = aws_vpc.main.id

  # 인바운드 
  ingress {
    description = "MySQL from EKS Auto Mode Node and Pods (WAS, batch CronJob)"
    from_port   = 3306
    to_port     = 3306
    protocol    = "tcp"
    # EKS 자동 생성한 보안 그룹 (automode로 인해, vpc config 구성에 의해 구성) 아니면 sg 생성해야함
    # 08_eks.tf에서 만든 EKS 클러스터가 자동으로 만들어낸 보안그룹 ID를 그대로 참조합니다
    security_groups = [
      aws_eks_cluster.main.vpc_config[0].cluster_security_group_id
    ]
  }
  # egress(나가는 트래픽)는 전체 허용 — RDS가 백업, 패치 등을 위해 AWS 내부와 통신할 수 있어야 하므로 보통 이렇게 둡니다.
  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = { Name = "${local.cluster_name}-rds-sg" }
}