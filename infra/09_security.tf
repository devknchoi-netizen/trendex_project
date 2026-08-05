# ────────────────────────────────────────────────
# RDS 보안 그룹
# EKS 클러스터(Auto Mode)가 자동 생성한 클러스터 보안 그룹에서만
# 3306(MySQL) 포트로 접근을 허용
# ────────────────────────────────────────────────
resource "aws_security_group" "rds" { # RDS용 보안 그룹(방화벽) 리소스 생성
  # 보안 그룹 이름  
  name = "${local.cluster_name}-rds-sg" # 보안 그룹 이름 (예: trendex-eks-auto-dev-rds-sg)
  # eks 클러스터에서만 rds에 접근 가능
  description = "MySQL access only from EKS cluster (WAS/batch pods)" # 보안 그룹 설명: EKS에서만 MySQL 접근 허용한다는 목적 명시

  vpc_id = aws_vpc.main.id # 이 보안 그룹이 속할 VPC 지정

  # 인바운드 
  ingress {                                                                     # 들어오는 트래픽(인바운드) 규칙
    description = "MySQL from EKS Auto Mode Node and Pods (WAS, batch CronJob)" # 규칙 설명: EKS 노드/파드(WAS, 배치 CronJob 등)에서의 MySQL 접근
    from_port   = 3306                                                          # 허용 시작 포트: 3306
    to_port     = 3306                                                          # 허용 끝 포트: 3306 (즉 MySQL 단일 포트만)
    protocol    = "tcp"                                                         # TCP 프로토콜만 허용
    # EKS 자동 생성한 보안 그룹 (automode로 인해, vpc config 구성에 의해 구성) 아니면 sg 생성해야함
    # 08_eks.tf에서 만든 EKS 클러스터가 자동으로 만들어낸 보안그룹 ID를 그대로 참조합니다
    security_groups = [                                            # 소스를 CIDR이 아닌 다른 보안 그룹으로 제한 (더 안전한 방식)
      aws_eks_cluster.main.vpc_config[0].cluster_security_group_id # EKS Auto Mode가 클러스터 생성 시 자동으로 만든 클러스터 보안 그룹 ID를 참조 → 이 그룹에 속한 노드/파드만 3306 접근 가능
    ]
  }
  # egress(나가는 트래픽)는 전체 허용 — RDS가 백업, 패치 등을 위해 AWS 내부와 통신할 수 있어야 하므로 보통 이렇게 둡니다.
  egress {                      # 나가는 트래픽(아웃바운드) 규칙
    from_port   = 0             # 모든 포트 범위 시작
    to_port     = 0             # 모든 포트 범위 끝 (0-0이지만 protocol이 -1이라 사실상 전체 포트 의미)
    protocol    = "-1"          # 모든 프로토콜 허용 (-1은 "전체"를 뜻하는 AWS 관례)
    cidr_blocks = ["0.0.0.0/0"] # 모든 목적지로 나가는 트래픽 허용
  }

  tags = { Name = "${local.cluster_name}-rds-sg" } # 이름 태그
}