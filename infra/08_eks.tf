# ────────────────────────────────────────────────
# EKS Auto Mode 클러스터 생성 선언
# ────────────────────────────────────────────────

# 쿠버네티스 컨트롤 플레인 생성, EKS Auto Mode 기능 활성화
resource "aws_eks_cluster" "main" { # EKS 클러스터(컨트롤 플레인) 리소스 생성
  name    = local.cluster_name      # "trendex-eks-auto-dev"     # 클러스터 이름
  version = var.kubernetes_version  # "1.35"                     # 사용할 쿠버네티스 버전

  # EKS Control plane이 AWS 리소스 관리할 때 IAM role 
  role_arn = aws_iam_role.eks_cluster.arn # ← 4단계에서 만든 "두뇌용 권한" 그대로 사용   # 컨트롤 플레인이 AWS 리소스(ENI 등)를 다룰 때 사용할 IAM Role

  bootstrap_self_managed_addons = false # Auto Mode가 다 알아서 하니 수동 addon 설치 안 함   # kube-proxy, CoreDNS, VPC CNI 등 기본 addon을 수동 설치하지 않음 (Auto Mode가 대신 관리)

  # EKS 접근 권한 관리 방식
  access_config { # 클러스터 접근/인가 방식을 설정하는 블록
    # EKS Access Entry API 사용
    authentication_mode = "API" # aws-auth ConfigMap 대신 EKS Access Entry API로 인증/인가 관리
    # 테라폼으로 클러스터를 생성한 IAM 사용자 또는 Role[v]에 최초 클러스터 관리자 권한 부여
    bootstrap_cluster_creator_admin_permissions = true # 지금 apply하는 사람에게 자동으로 관리자 권한   # apply를 실행한 IAM 주체에게 자동으로 클러스터 관리자 권한 부여 (최초 접근 경로 확보용)
  }

  # EKS Auto Mode Compute 설정
  compute_config { # Auto Mode의 컴퓨팅(EC2 노드 자동 관리) 설정 블록
    # auto mode의 ec2 노드 자동 관리 기능 활성화
    enabled = true # Auto Mode의 노드 자동 프로비저닝/관리 기능 켬

    # 노드 구성 -> 노드 풀에서 가져와서 구성
    node_pools = [
      "general-purpose", # web, was 등 pod 실행하는 용도의 node    # 일반 워크로드용 노드풀 사용
      "system"           # 중요 시스템 pod용                        # 코어 시스템 파드(kube-system 등)용 노드풀 사용
    ]

    # auto mode가 node_pools에서 타입에 맞춰 용도에 맞는 node 생성 (ec2 만듦) -> IAM Role 적용
    # iam.tf에서 생성한 role 부여 
    node_role_arn = aws_iam_role.eks_auto_node.arn # ← 4단계에서 만든 "일꾼용 권한" 그대로 사용   # 자동 생성되는 EC2 노드들이 사용할 IAM Role 지정
  }

  # 쿠버네티스 네트워크 설정 
  kubernetes_network_config { # 클러스터 내부 네트워킹 관련 설정 블록
    # 쿠버네티스 클러스터 내부용으로 사용되는 가상 IP 대역 부분은 
    # 서비스에 해당되는 파트는 기존 pod, node의 사용하는 CIDR과 겹치면 x
    # 다른 범위로 임시 설정 (다른 구간 지정)
    service_ipv4_cidr = "172.20.0.0/16" # 쿠버네티스 내부 서비스 전용 가상 대역 (VPC 대역 10.0.0.0/16과 안 겹치면 됨)   # ClusterIP 서비스들이 쓸 내부 가상 IP 대역, VPC CIDR과 충돌하지 않는 별도 대역 지정

    # 로드 밸런스 서비스 감지 설정
    elastic_load_balancing { # LoadBalancer 타입 서비스 자동 처리 설정
      enabled = true         # Auto Mode가 LoadBalancer 서비스를 감지해 ALB/NLB 자동 프로비저닝하도록 활성화
    }
  }

  # 쿠버네티스 영구 스토리지 설정 
  storage_config { # 영구 스토리지(PV) 관련 설정 블록
    # 볼륨 생성하여 pod에 연결 -> auto mode의 블록 스토리지 관리 기능 활성화
    block_storage { # 블록 스토리지(EBS) 자동 관리 설정
      # 아마존 Elastic Block Store(EBS) 볼륨은 AWS의 EC2 가상 서버에 연결하여 물리적 하드 드라이브처럼 사용하는 내구성 있는 블록 스토리지 디바이스
      enabled = true # Pod가 쓸 EBS 볼륨을 Auto Mode가 자동 관리   # PVC 생성 시 Auto Mode가 EBS 볼륨을 자동 프로비저닝하도록 활성화
    }
  }

  # EKS가 사용하는 VPC, API end point 설정
  vpc_config { # 클러스터의 네트워크(VPC) 및 API 엔드포인트 설정
    # private 서브넷에 배치 
    # 가용 영역별 존재하는 서브넷 모두 세팅(ids)
    subnet_ids = values(aws_subnet.app)[*].id # ← 3단계에서 만든 App Subnet(a/c) 사용   # 클러스터(노드/ENI)가 배치될 서브넷 목록: app 서브넷 맵의 값들에서 id만 추출한 리스트

    # VPC 내부에서 private eks api 엔드포인트 접속 허용 
    endpoint_private_access = true # VPC 내부에서 프라이빗 경로로 API 서버 접근 가능하도록 허용

    # 로컬 pc에서 public eks api 엔드 포인트 접근 허용 (cli 등으로 접근)
    endpoint_public_access = true # 인터넷을 통한 퍼블릭 경로로도 API 서버 접근 허용 (kubectl 등 로컬 접근용)

    # cidr 제약 (현재, 어떤 대역이든 접근 OK 구성)
    # public eks API Endpoint (CLI로 접근하여 명령어 전송 등 처리 모든 대역 OK)
    public_access_cidrs = var.cluster_endpoint_public_access_cidrs # 지금은 0.0.0.0/0   # 퍼블릭 엔드포인트에 접근 가능한 IP 대역을 변수로 제한 (현재 기본값은 전체 허용)
  }

  # 컨트롤 플레인의 로그 -> 컨트롤 플레인(두뇌) -> cloudwatch 로그 전송
  enabled_cluster_log_types = [
    "api",               # API 요청                          # API 서버로 들어온 요청 로그
    "audit",             # 누가 어떤 작업을 수행했는가 기록      # 감사(audit) 로그 - 누가 무엇을 했는지 기록
    "authenticator",     # AWS IAM 인증 처리                   # IAM 기반 인증 처리 로그
    "controllerManager", # Deployment, ReplicaSet 제어 > pod 수치/증감   # 컨트롤러 매니저(리소스 상태 관리) 로그
    "scheduler"          # Pod가 어떤 node에 배치되는가 기록     # 스케줄러(파드 배치 결정) 로그
  ]                      # → 앞서 만든 CloudWatch 로그 그룹으로 전송됨

  tags = { Name = local.cluster_name } # 이름 태그

  # 의존성 -> 아래 리소스들이 구성이 완료되어야 eks 리소스 생성 시작한다. 
  depends_on = [                                  # 명시적 의존성: 아래 리소스들이 먼저 완료된 후 클러스터 생성 시작
    aws_iam_role_policy_attachment.eks_cluster,   # 클러스터 역할에 정책이 다 붙어 있어야 함
    aws_iam_role_policy_attachment.eks_auto_node, # 노드 역할에 정책이 다 붙어 있어야 함
    aws_route_table_association.app,              # 앱 서브넷의 라우팅이 구성되어 있어야 함 (NAT 경로 등)
    aws_cloudwatch_log_group.eks                  # 로그를 받을 CloudWatch 로그 그룹이 먼저 있어야 함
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
# (섹션 주석: metrics-server의 역할과 활용처를 설명 - 모니터링, HPA 오토스케일링, 추후 Prometheus/Grafana 연동 등)
resource "aws_eks_addon" "metrics_server" { # EKS Addon 리소스로 metrics-server 설치
  # 매트릭 서버를 에드온할 대상 EKS 클러스터
  cluster_name = aws_eks_cluster.main.name # 대상 클러스터 지정
  # Add-on 이름
  addon_name = "metrics-server" # 설치할 addon 이름 (AWS가 관리하는 EKS addon 카탈로그 중 하나)
  # 이미 설정이 된 경우 -> 설정 덮어쓰기로 구성
  resolve_conflicts_on_create = "OVERWRITE" # 생성 시 기존 리소스와 충돌하면 덮어쓰기
  resolve_conflicts_on_update = "OVERWRITE" # 업데이트 시에도 충돌하면 덮어쓰기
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
resource "aws_eks_access_entry" "admin" { # EKS Access Entry: 특정 IAM 주체가 클러스터에 접근할 수 있음을 등록
  # 등록된 사용자 수만큼 eks 클러스터 관리자에 등록하기 위해 엔트리 반복 데이터로 배치
  for_each = var.additional_admin_role_arns # additional_admin_role_arns(set) 개수만큼 반복 생성 (현재 비어있어 아무것도 안 만들어짐)

  # 대상 eks 클러스터
  cluster_name = aws_eks_cluster.main.name # 대상 클러스터

  # 접근할 role arn 
  principal_arn = each.value # 접근을 허용할 IAM Role ARN

  # 타입 : 일반 IAM 사용자, 다른 일반 role에 부여
  type = "STANDARD" # 표준 타입 (특수 목적 EC2 노드용이 아닌 일반 사용자/역할용)
}

# 엔트리에 등록된 IAM Role에 eks 클러스터 관리자 권한을 실제 할당
resource "aws_eks_access_policy_association" "admin" { # 위 access entry에 실제 권한(정책)을 연결하는 리소스
  # 대상자(role 등) 반복 설정
  for_each = var.additional_admin_role_arns # 동일하게 반복

  # 권한을 적용할 eks 클러스터
  cluster_name = aws_eks_cluster.main.name # 대상 클러스터

  # 접근할 role arn 
  principal_arn = each.value # 권한을 부여할 IAM Role ARN

  # 실제 관리자 정책 -> AWS에서 사전에 확정한 정책 -> (arn : 리소스 고유 식별) 방식 표기 
  policy_arn = "arn:aws:eks::aws:cluster-access-policy/AmazonEKSClusterAdminPolicy" # AWS가 미리 정의한 EKS 클러스터 관리자 정책 사용

  # 접근 범위 
  access_scope { # 이 권한이 적용될 범위 설정
    # 특정 네임 스페이스가 아닌 전체 클러스터에 영향을 미침(전체 권한 적용)
    type = "cluster" # 특정 네임스페이스가 아닌 클러스터 전체에 적용
  }

  # 의존성 
  depends_on = [aws_eks_access_entry.admin] # access entry가 먼저 만들어진 후에 정책을 연결하도록 순서 보장
}