# ────────────────────────────────────────────────
# EKS Auto Mode 클러스터 생성 선언
# ────────────────────────────────────────────────

# 쿠버네티스 컨트롤 플레인 생성, EKS Auto Mode 기능 활성화
resource "aws_eks_cluster" "main" {
  name    = local.cluster_name          # "trendex-eks-auto-dev"
  version = var.kubernetes_version      # "1.35"

  # EKS Control plane이 AWS 리소스 관리할 때 IAM role 
  role_arn = aws_iam_role.eks_cluster.arn   # ← 4단계에서 만든 "두뇌용 권한" 그대로 사용

  bootstrap_self_managed_addons = false # Auto Mode가 다 알아서 하니 수동 addon 설치 안 함

  # EKS 접근 권한 관리 방식
  access_config {
    # EKS Access Entry API 사용
    authentication_mode                         = "API"
    # 테라폼으로 클러스터를 생성한 IAM 사용자 또는 Role[v]에 최초 클러스터 관리자 권한 부여
    bootstrap_cluster_creator_admin_permissions = true  # 지금 apply하는 사람에게 자동으로 관리자 권한
  }

  # EKS Auto Mode Compute 설정
  compute_config {
    # auto mode의 ec2 노드 자동 관리 기능 활성화
    enabled        = true

    # 노드 구성 -> 노드 풀에서 가져와서 구성
    node_pools = [
      "general-purpose", # web, was 등 pod 실행하는 용도의 node 
      "system"           # 중요 시스템 pod용 
    ]

    # auto mode가 node_pools에서 타입에 맞춰 용도에 맞는 node 생성 (ec2 만듦) -> IAM Role 적용
    # iam.tf에서 생성한 role 부여 
    node_role_arn  = aws_iam_role.eks_auto_node.arn   # ← 4단계에서 만든 "일꾼용 권한" 그대로 사용
  }

  # 쿠버네티스 네트워크 설정 
  kubernetes_network_config {
    # 쿠버네티스 클러스터 내부용으로 사용되는 가상 IP 대역 부분은 
    # 서비스에 해당되는 파트는 기존 pod, node의 사용하는 CIDR과 겹치면 x
    # 다른 범위로 임시 설정 (다른 구간 지정)
    service_ipv4_cidr = "172.20.0.0/16"   # 쿠버네티스 내부 서비스 전용 가상 대역 (VPC 대역 10.0.0.0/16과 안 겹치면 됨)

    # 로드 밸런스 서비스 감지 설정
    elastic_load_balancing {
      enabled = true
    }
  }

  # 쿠버네티스 영구 스토리지 설정 
  storage_config {
    # 볼륨 생성하여 pod에 연결 -> auto mode의 블록 스토리지 관리 기능 활성화
    block_storage {
      # 아마존 Elastic Block Store(EBS) 볼륨은 AWS의 EC2 가상 서버에 연결하여 물리적 하드 드라이브처럼 사용하는 내구성 있는 블록 스토리지 디바이스
      enabled = true    # Pod가 쓸 EBS 볼륨을 Auto Mode가 자동 관리
    }
  }

  # EKS가 사용하는 VPC, API end point 설정
  vpc_config {
    # private 서브넷에 배치 
    # 가용 영역별 존재하는 서브넷 모두 세팅(ids)
    subnet_ids               = values(aws_subnet.app)[*].id   # ← 3단계에서 만든 App Subnet(a/c) 사용

    # VPC 내부에서 private eks api 엔드포인트 접속 허용 
    endpoint_private_access  = true

    # 로컬 pc에서 public eks api 엔드 포인트 접근 허용 (cli 등으로 접근)
    endpoint_public_access   = true

    # cidr 제약 (현재, 어떤 대역이든 접근 OK 구성)
    # public eks API Endpoint (CLI로 접근하여 명령어 전송 등 처리 모든 대역 OK)
    public_access_cidrs      = var.cluster_endpoint_public_access_cidrs   # 지금은 0.0.0.0/0
  }

  # 컨트롤 플레인의 로그 -> 컨트롤 플레인(두뇌) -> cloudwatch 로그 전송
  enabled_cluster_log_types = [
    "api",               # API 요청 
    "audit",             # 누가 어떤 작업을 수행했는가 기록 
    "authenticator",     # AWS IAM 인증 처리 
    "controllerManager", # Deployment, ReplicaSet 제어 > pod 수치/증감
    "scheduler"          # Pod가 어떤 node에 배치되는가 기록 
  ]

  tags = { Name = local.cluster_name }

  # 의존성 -> 아래 리소스들이 구성이 완료되어야 eks 리소스 생성 시작한다. 
  depends_on = [
    aws_iam_role_policy_attachment.eks_cluster,
    aws_iam_role_policy_attachment.eks_auto_node,
    aws_route_table_association.app,
    aws_cloudwatch_log_group.eks
  ]
}

# ────────────────────────────────────────────────
# Metrics Server addon 구성 (CPU 사용량 등 -> pod 증감 등 관련 지표)
# ────────────────────────────────────────────────
# Node, Pod의 현재 CPU, Memory 사용량 수집
# 목적 
# 모니터링 : 
# > kubectl top nodes
# > kubectl top pods
# pod 확장 -> HPA는 CPU, Memory 사용량 고려(커스텀 정책(cpu 60% 초과하면 증설하시오)) 증량
# pod 감소 -> ...
# 장기 지표 저장 및 시각화 -> 프로메테우스/그라파나 사용 (대시보드 구성) -> 관제 
resource "aws_eks_addon" "metrics_server" {
  # 매트릭 서버를 에드온할 대상 EKS 클러스터
  cluster_name = aws_eks_cluster.main.name
  # Add-on 이름
  addon_name = "metrics-server"
  # 이미 설정이 된 경우 -> 설정 덮어쓰기로 구성
  resolve_conflicts_on_create = "OVERWRITE"
  resolve_conflicts_on_update = "OVERWRITE"
  # 태그 
  tags = {
    Name = "${local.cluster_name}-metrics-server"
  }
}

# ────────────────────────────────────────────────
# IAM Role 부분 추가 등록 등 처리 - 추가 관리자 access 엔트리
# ────────────────────────────────────────────────
# var.additional_admin_role_arns에 설정된 계정들도 EKS 클러스터에 접근하도록 관리 주체도 등록 
# 현재는 비어있음 -> []
# 추가 관리자가 필요할 때만 사용 (지금은 additional_admin_role_arns = [] 이라 아무것도 안 생김)
# 어떻게 추가할 수 있는지 확인 필요함. 
resource "aws_eks_access_entry" "admin" {
  # 등록된 사용자 수만큼 eks 클러스터 관리자에 등록하기 위해 엔트리 반복 데이터로 배치
  for_each = var.additional_admin_role_arns

  # 대상 eks 클러스터
  cluster_name = aws_eks_cluster.main.name

  # 접근할 role arn 
  principal_arn = each.value

  # 타입 : 일반 IAM 사용자, 다른 일반 role에 부여
  type = "STANDARD"
}

# 엔트리에 등록된 IAM Role에 eks 클러스터 관리자 권한을 실제 할당
resource "aws_eks_access_policy_association" "admin" {
  # 대상자(role 등) 반복 설정
  for_each = var.additional_admin_role_arns

  # 권한을 적용할 eks 클러스터
  cluster_name = aws_eks_cluster.main.name

  # 접근할 role arn 
  principal_arn = each.value

  # 실제 관리자 정책 -> AWS에서 사전에 확정한 정책 -> (arn : 리소스 고유 식별) 방식 표기 
  policy_arn = "arn:aws:eks::aws:cluster-access-policy/AmazonEKSClusterAdminPolicy"

  # 접근 범위 
  access_scope {
    # 특정 네임 스페이스가 아닌 전체 클러스터에 영향을 미침(전체 권한 적용)
    type = "cluster"
  }

  # 의존성 
  depends_on = [aws_eks_access_entry.admin]
}