# ────────────────────────────────────────────────
# VPC
# ────────────────────────────────────────────────
resource "aws_vpc" "main" {           # "aws_vpc" 타입 리소스를 "main"이라는 이름으로 생성
  cidr_block           = var.vpc_cidr # VPC의 IP 대역을 vpc_cidr 변수값(10.0.0.0/16)으로 지정
  enable_dns_hostnames = true         # VPC 내 인스턴스에 DNS 호스트명 부여 기능 활성화 (EKS 등에서 필요)
  enable_dns_support   = true         # VPC 내부에서 AWS DNS 서버를 통한 도메인 이름 해석 활성화
  tags = {
    Name = "${local.cluster_name}-vpc" # 리소스 이름 태그 (예: "trendex-eks-auto-dev-vpc")
  }
}

# ────────────────────────────────────────────────
# IGW (Internet Gateway) - VPC가 인터넷과 통신하는 대문
# ────────────────────────────────────────────────
resource "aws_internet_gateway" "main" { # 인터넷 게이트웨이 리소스 생성
  vpc_id = aws_vpc.main.id               # 위에서 만든 VPC에 연결
  tags = {
    Name = "${local.cluster_name}-igw" # 이름 태그
  }
}

# ────────────────────────────────────────────────
# Subnet - Public / App / DB 3종류, 각 2개(a존/c존)
# ────────────────────────────────────────────────
resource "aws_subnet" "public" {           # 퍼블릭 서브넷 리소스 (여러 개 생성됨)
  for_each          = local.public_subnets # local.public_subnets 맵("a","c" 키)을 순회하며 서브넷 각각 생성
  vpc_id            = aws_vpc.main.id      # 위 VPC에 소속
  availability_zone = each.value.az        # 해당 키(a/c)에 매핑된 가용 영역 사용
  cidr_block        = each.value.cidr      # 해당 키에 매핑된 CIDR 사용
  # 해당 서브넷(Subnet)에 인스턴스가 생성(launch)될 때 퍼블릭 IP 주소(Public IP)를 자동으로 할당하겠다는 의미
  map_public_ip_on_launch = true # 이 서브넷에서 생성되는 인스턴스에 퍼블릭 IP 자동 부여
  tags = {
    Name = "${local.cluster_name}-public-${lower(each.key)}" # 이름 태그 (예: ...-public-a)
    # 쿠버네티스가 외부용 로드 밸런서 서브넷으로 식별할 수 있도록 태그 구성
    # EKS Auto Mode 구성 시 인터넷 접근이 가능한 로드 밸런서 구성할 때 해당 서브넷을 사용해도 좋다라는 표식
    # EKS는 아래 태그 값을 가진 서브넷을 찾아서 인터넷 공개용 ALB 등을 배치
    "kubernetes.io/role/elb" = "1" # AWS Load Balancer Controller가 퍼블릭 ALB/NLB 배치 대상으로 인식하는 태그
  }
}

# Private Application Subnets - EKS Auto Mode의 Node/pod 등 배치
resource "aws_subnet" "app" {                 # 앱(EKS 노드/파드)용 프라이빗 서브넷 리소스
  for_each                = local.app_subnets # local.app_subnets 맵을 순회하며 생성
  vpc_id                  = aws_vpc.main.id
  cidr_block              = each.value.cidr
  availability_zone       = each.value.az
  map_public_ip_on_launch = false # 프라이빗이므로 퍼블릭 IP 자동 부여 안 함
  tags = {
    Name = "${local.cluster_name}-app-${lower(each.key)}"
    # 쿠버네티스가 해당 서브넷을 `내부 적용 ALB` 등을 만들 때 해당 서브넷을 사용하도록 하는 태그 표식 추가
    "kubernetes.io/role/internal-elb" = "1" # 내부(private) ALB/NLB 배치 대상으로 인식되는 태그
  }
}

resource "aws_subnet" "db" {                 # RDS 전용 프라이빗 서브넷 리소스
  for_each                = local.db_subnets # local.db_subnets 맵을 순회하며 생성
  vpc_id                  = aws_vpc.main.id
  cidr_block              = each.value.cidr
  availability_zone       = each.value.az
  map_public_ip_on_launch = false # 프라이빗이므로 퍼블릭 IP 없음
  tags = {
    Name = "${local.cluster_name}-db-${lower(each.key)}" # 이름 태그, EKS 관련 role 태그는 불필요하므로 생략됨
  }
}

# ────────────────────────────────────────────────
# NAT Gateway - Private Subnet이 인터넷으로 나갈 때 거치는 중계소 (AZ별 1개씩, 총 2개)
# ────────────────────────────────────────────────
resource "aws_eip" "nat" {     # NAT 게이트웨이용 고정 퍼블릭 IP(Elastic IP) 리소스
  for_each = aws_subnet.public # 퍼블릭 서브넷 개수(2개, a/c)만큼 EIP 생성 (1:1 매칭)
  domain   = "vpc"             # VPC 환경에서 사용할 EIP로 지정 (VPC용 EIP)
  tags = {
    Name = "${local.cluster_name}-nat-eip-${lower(each.key)}" # a, c   # 이름 태그
  }
  # 의존성 명시적 - igw가 반드시 구성되어 있어야 한다
  depends_on = [aws_internet_gateway.main] # IGW가 먼저 생성된 후 EIP를 만들도록 명시적 순서 강제
}

resource "aws_nat_gateway" "main" {        # NAT 게이트웨이 리소스 (AZ별로 1개씩, 총 2개)
  for_each      = aws_subnet.public        # 퍼블릭 서브넷마다 하나씩 생성
  allocation_id = aws_eip.nat[each.key].id # 같은 키(a/c)의 EIP를 할당
  subnet_id     = each.value.id            # NAT 게이트웨이 자체는 퍼블릭 서브넷에 위치
  tags = {
    Name = "${local.cluster_name}-nat-${lower(each.key)}"
  }
  depends_on = [aws_internet_gateway.main] # IGW 생성 이후에 NAT 게이트웨이 생성되도록 순서 보장
}

# ────────────────────────────────────────────────
# Route Table - "어디로 나갈지"에 대한 이정표
# ────────────────────────────────────────────────
# Public: 인터넷 게이트웨이로 직행
resource "aws_route_table" "public" { # 퍼블릭 서브넷용 라우트 테이블 (AZ 구분 없이 공용 1개)
  vpc_id = aws_vpc.main.id
  route {
    cidr_block = "0.0.0.0/0"                  # 모든 목적지(인터넷 전체)에 대해
    gateway_id = aws_internet_gateway.main.id # IGW를 거쳐 나가도록 라우팅
  }
  tags = {
    Name = "${local.cluster_name}-public-rt"
  }
}

resource "aws_route_table_association" "public" { # 퍼블릭 서브넷들과 위 라우트 테이블을 연결
  for_each       = aws_subnet.public              # 퍼블릭 서브넷(a,c) 각각에 대해
  subnet_id      = each.value.id                  # 해당 서브넷을
  route_table_id = aws_route_table.public.id      # 공용 퍼블릭 라우트 테이블에 연결
}

# App(web, was -> pod/node/namespace 등) subnet의 Table/association - Web, Was
# App: 같은 AZ의 NAT Gateway를 거쳐서 나감
resource "aws_route_table" "app" { # 앱 서브넷용 라우트 테이블 (AZ별로 별도 생성, 총 2개)
  for_each = aws_subnet.app        # 앱 서브넷(a,c) 개수만큼 라우트 테이블 생성
  vpc_id   = aws_vpc.main.id
  route {
    cidr_block = "0.0.0.0/0"                       # 모든 목적지에 대해
    gateway_id = aws_nat_gateway.main[each.key].id # 같은 AZ(키)의 NAT 게이트웨이를 거쳐 나가도록 라우팅
  }
  tags = {
    Name = "${local.cluster_name}-app-rt-${each.key}"
  }
}

resource "aws_route_table_association" "app" { # 앱 서브넷들과 각 AZ별 라우트 테이블 연결
  for_each       = aws_subnet.app
  subnet_id      = each.value.id
  route_table_id = aws_route_table.app[each.key].id # 같은 키(a/c)의 라우트 테이블에 연결
}

# Private DB Table/association - RDS 
# RDS 서비스 사용 -> 기존 EC2 기반 NAT 구성과 상이함 
# DB: 외부로 나갈 필요가 없으므로 인터넷 라우팅 없음 (자체 라우트 테이블만)
resource "aws_route_table" "db" { # DB 서브넷용 라우트 테이블 (AZ별로 별도 생성)
  for_each = aws_subnet.db
  vpc_id   = aws_vpc.main.id # route 블록이 없음 → 인터넷/NAT로 나가는 경로가 없고 VPC 내부 통신(로컬 라우트)만 가능
  tags = {
    Name = "${local.cluster_name}-db-rt-${each.key}"
  }
}

resource "aws_route_table_association" "db" { # DB 서브넷들과 각 AZ별 라우트 테이블 연결
  for_each       = aws_subnet.db
  subnet_id      = each.value.id
  route_table_id = aws_route_table.db[each.key].id
}