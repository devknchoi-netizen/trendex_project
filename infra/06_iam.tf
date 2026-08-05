# ────────────────────────────────────────────────
# EKS Cluster Role 생성
# Auto Mode에서 컴퓨팅, 네트워킹, LB, 스토리지 등 관리할 권한 부여
# 특정 서비스의 정책 -> 특정 역할에 부여 -> 해당 역할을 특정 사용자에게 부여 
# -> 특정 사용자는 특정 서비스의 관리/조작 등 행위(액션)을 수행할 수 있다 -> EKS에 관련된 정책 -> 역할 -> 사용자에게 반영
# ────────────────────────────────────────────────
# (섹션 주석: IAM의 기본 흐름 - 정책(Policy)을 역할(Role)에 붙이고, 그 역할을 특정 주체(서비스/사용자)가 맡도록 하는 구조를 설명)

# ────────────────────────────────────────────────
# 1. EKS Cluster 정책 획득
# ────────────────────────────────────────────────
data "aws_iam_policy_document" "eks_cluster_assume" { # IAM 정책 문서를 JSON으로 생성하는 데이터 소스 (실제 리소스를 만들진 않고 문서만 생성)
  statement {                                         # 정책 내 하나의 허용/거부 규칙(statement) 정의
    effect  = "Allow"                                 # 이 규칙은 "허용" 타입
    actions = ["sts:AssumeRole", "sts:TagSession"]    # 허용할 액션: 역할 위임(AssumeRole)과 세션에 태그 부여(TagSession)
    # EKS 서비스에서만 해당 역할을 사용할 수 있게 제한
    principals {                          # 이 권한을 누가(무엇이) 사용할 수 있는지 지정
      type        = "Service"             # 주체 타입: AWS 서비스
      identifiers = ["eks.amazonaws.com"] # 구체적으로 EKS 서비스만 이 역할을 assume(위임)할 수 있음
    }
  }
}

# ────────────────────────────────────────────────
# 2. EKS Cluster Role 생성
# ────────────────────────────────────────────────
resource "aws_iam_role" "eks_cluster" { # 실제 IAM Role 리소스 생성
  # 특정 계정(구분용)을 위한 롤 구성
  name = "${local.cluster_name}-cluster-role" # 역할 이름 (예: trendex-eks-auto-dev-cluster-role)
  # 역할에 정책 -> 위에서 구성한 내용 조회하여 반영
  assume_role_policy = data.aws_iam_policy_document.eks_cluster_assume.json # 위에서 만든 신뢰 정책(Trust Policy)을 이 역할에 연결 → EKS 서비스만 이 역할을 맡을 수 있음
}

# ────────────────────────────────────────────────
# 3. EKS Cluster aws 관리형 정책 획득 -> 고정값 사전 상수로 나열 -> locals
#    컴퓨팅, 클러스터, 블록 스토리지, 로드 밸런스, 네트워킹 정책 -> 나열
# ────────────────────────────────────────────────
locals {
  # 필요한 정책들 나열하여 구성
  # arn(amazon resource name) 리소스의 고유 식별 이름
  # arn:파티션:서비스명:리소스가속한리전:서비스계정ID:리소스명 (여기서는 정책) 
  # 필요없는 것은 생략함 (예) :: 
  eks_auto_cluster_policies = {                                              # EKS 클러스터 역할에 붙일 AWS 관리형 정책 ARN 모음 (map)
    cluster        = "arn:aws:iam::aws:policy/AmazonEKSClusterPolicy"        # EKS 클러스터 기본 관리 권한
    compute        = "arn:aws:iam::aws:policy/AmazonEKSComputePolicy"        # Auto Mode의 컴퓨팅(노드 자동 프로비저닝) 관리 권한
    block_storage  = "arn:aws:iam::aws:policy/AmazonEKSBlockStoragePolicyV2" # EBS 등 블록 스토리지 관리 권한
    load_balancing = "arn:aws:iam::aws:policy/AmazonEKSLoadBalancingPolicy"  # ALB/NLB 등 로드밸런서 관리 권한
    networking     = "arn:aws:iam::aws:policy/AmazonEKSNetworkingPolicy"     # VPC/서브넷 등 네트워킹 관리 권한
  }
}

# ────────────────────────────────────────────────
# 4. EKS 관리형 정책을 반영할 Role에 정책 부여
# ────────────────────────────────────────────────
resource "aws_iam_role_policy_attachment" "eks_cluster" { # IAM Role에 관리형 정책을 붙이는 리소스
  for_each = local.eks_auto_cluster_policies              # 위 5개 정책(cluster, compute, block_storage, load_balancing, networking)을 순회하며 각각 attachment 생성

  # 위에서 나열한 정책을 위에서 만든 ROLE에 반복적으로 부여 
  role       = aws_iam_role.eks_cluster.name # 부착 대상 역할: 위에서 만든 eks_cluster 역할
  policy_arn = each.value                    # 부착할 정책의 ARN (map의 value)
}
# aws_iam_role 역할 생성 완료 (EKS 서비스 관리를 위한 정책들 역할에 모두 부여함)
# (섹션 종료 주석)

# ────────────────────────────────────────────────
# EKS Auto Mode Node Role 생성
# 자동으로 생성되는 ec2 node가 EKS 참여, ECR pull에 사용되는 정책을 가진 역할
# ────────────────────────────────────────────────
# (섹션 주석: 이번엔 클러스터가 아니라, Auto Mode가 자동으로 띄우는 EC2 워커 노드가 사용할 역할을 만드는 구간)

# ────────────────────────────────────────────────
# 1. ec2 정책 획득
# ────────────────────────────────────────────────
data "aws_iam_policy_document" "eks_auto_node_assume" { # 노드 역할용 신뢰 정책 문서 생성
  statement {
    effect  = "Allow"            # 허용 규칙
    actions = ["sts:AssumeRole"] # 역할 위임 액션만 허용 (TagSession 불필요)
    principals {
      type        = "Service"             # 주체 타입: AWS 서비스
      identifiers = ["ec2.amazonaws.com"] # EC2 서비스(즉 EC2 인스턴스)만 이 역할을 맡을 수 있음
    }
  }
}

# ────────────────────────────────────────────────
# 2. EKS Auto Mode `Node Role` 생성
# ────────────────────────────────────────────────
resource "aws_iam_role" "eks_auto_node" {                                     # 워커 노드용 IAM Role 리소스 생성
  name               = "${local.cluster_name}-auto-node-role"                 # 역할 이름 (예: trendex-eks-auto-dev-auto-node-role)
  assume_role_policy = data.aws_iam_policy_document.eks_auto_node_assume.json # 위 신뢰 정책 연결 → EC2 인스턴스만 이 역할을 assume 가능
}

# ────────────────────────────────────────────────
# 3. 워커 노드 정책, ECR PULL 정책 명시적 나열
# ────────────────────────────────────────────────
locals {
  eks_auto_node_policies = {                                              # 노드 역할에 붙일 관리형 정책 ARN 모음
    worker = "arn:aws:iam::aws:policy/AmazonEKSWorkerNodeMinimalPolicy"   # 노드가 EKS 클러스터에 참여(등록/통신)하기 위한 최소 권한
    ecr    = "arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryPullOnly" # ECR에서 컨테이너 이미지를 pull만 할 수 있는 권한
  }
}

# ────────────────────────────────────────────────
# 4. 기본 ec2 정책 + 3번 사항의 2개 정책을 새로 생성한 Node Role에 추가
# ────────────────────────────────────────────────
resource "aws_iam_role_policy_attachment" "eks_auto_node" { # 노드 역할에 정책을 붙이는 리소스
  for_each   = local.eks_auto_node_policies                 # worker, ecr 두 정책을 순회하며 각각 attachment 생성
  role       = aws_iam_role.eks_auto_node.name              # 부착 대상: 위에서 만든 eks_auto_node 역할
  policy_arn = each.value                                   # 부착할 정책 ARN
}