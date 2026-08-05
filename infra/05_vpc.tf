# ────────────────────────────────────────────────
# VPC
# ────────────────────────────────────────────────
resource "aws_vpc" "main" {
  cidr_block           = var.vpc_cidr
  enable_dns_hostnames = true
  enable_dns_support   = true
  tags = {
    Name = "${local.cluster_name}-vpc"
  }
}

# ────────────────────────────────────────────────
# IGW (Internet Gateway) - VPC가 인터넷과 통신하는 대문
# ────────────────────────────────────────────────
resource "aws_internet_gateway" "main" {
  vpc_id = aws_vpc.main.id
  tags = {
    Name = "${local.cluster_name}-igw"
  }
}

# ────────────────────────────────────────────────
# Subnet - Public / App / DB 3종류, 각 2개(a존/c존)
# ────────────────────────────────────────────────
resource "aws_subnet" "public" {
  for_each = local.public_subnets

  vpc_id                  = aws_vpc.main.id
  availability_zone       = each.value.az
  cidr_block              = each.value.cidr
  # 해당 서브넷(Subnet)에 인스턴스가 생성(launch)될 때 퍼블릭 IP 주소(Public IP)를 자동으로 할당하겠다는 의미
  map_public_ip_on_launch = true

  tags = {
    Name                     = "${local.cluster_name}-public-${lower(each.key)}"
    # 쿠버네티스가 외부용 로드 밸런서 서브넷으로 식별할 수 있도록 태그 구성
    # EKS Auto Mode 구성 시 인터넷 접근이 가능한 로드 밸런서 구성할 때 해당 서브넷을 사용해도 좋다라는 표식
    # EKS는 아래 태그 값을 가진 서브넷을 찾아서 인터넷 공개용 ALB 등을 배치
    "kubernetes.io/role/elb" = "1"
  }
}

# Private Application Subnets - EKS Auto Mode의 Node/pod 등 배치
resource "aws_subnet" "app" {
  for_each = local.app_subnets

  vpc_id                  = aws_vpc.main.id
  cidr_block              = each.value.cidr
  availability_zone       = each.value.az
  map_public_ip_on_launch = false

  tags = {
    Name                              = "${local.cluster_name}-app-${lower(each.key)}"
    # 쿠버네티스가 해당 서브넷을 `내부 적용 ALB` 등을 만들 때 해당 서브넷을 사용하도록 하는 태그 표식 추가
    "kubernetes.io/role/internal-elb" = "1"
  }
}

resource "aws_subnet" "db" {
  for_each = local.db_subnets

  vpc_id                  = aws_vpc.main.id
  cidr_block              = each.value.cidr
  availability_zone       = each.value.az
  map_public_ip_on_launch = false

  tags = {
    Name = "${local.cluster_name}-db-${lower(each.key)}"
  }
}

# ────────────────────────────────────────────────
# NAT Gateway - Private Subnet이 인터넷으로 나갈 때 거치는 중계소 (AZ별 1개씩, 총 2개)
# ────────────────────────────────────────────────
resource "aws_eip" "nat" {
  for_each = aws_subnet.public

  domain = "vpc"

  tags = {
    Name = "${local.cluster_name}-nat-eip-${lower(each.key)}" # a, c
  }

  # 의존성 명시적 - igw가 반드시 구성되어 있어야 한다
  depends_on = [aws_internet_gateway.main]
}

resource "aws_nat_gateway" "main" {
  for_each = aws_subnet.public

  allocation_id = aws_eip.nat[each.key].id
  subnet_id     = each.value.id

  tags = {
    Name = "${local.cluster_name}-nat-${lower(each.key)}"
  }

  depends_on = [aws_internet_gateway.main]
}

# ────────────────────────────────────────────────
# Route Table - "어디로 나갈지"에 대한 이정표
# ────────────────────────────────────────────────
# Public: 인터넷 게이트웨이로 직행
resource "aws_route_table" "public" {
  vpc_id = aws_vpc.main.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.main.id
  }

  tags = {
    Name = "${local.cluster_name}-public-rt"
  }
}
resource "aws_route_table_association" "public" {
  for_each       = aws_subnet.public
  subnet_id      = each.value.id
  route_table_id = aws_route_table.public.id
}

# App(web, was -> pod/node/namespace 등) subnet의 Table/association - Web, Was
# App: 같은 AZ의 NAT Gateway를 거쳐서 나감
resource "aws_route_table" "app" {
  for_each = aws_subnet.app

  vpc_id = aws_vpc.main.id
  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_nat_gateway.main[each.key].id
  }
  tags = {
    Name = "${local.cluster_name}-app-rt-${each.key}"
  }
}
resource "aws_route_table_association" "app" {
  for_each       = aws_subnet.app
  subnet_id      = each.value.id
  route_table_id = aws_route_table.app[each.key].id
}

# Private DB Table/association - RDS 
# RDS 서비스 사용 -> 기존 EC2 기반 NAT 구성과 상이함 
# DB: 외부로 나갈 필요가 없으므로 인터넷 라우팅 없음 (자체 라우트 테이블만)
resource "aws_route_table" "db" {
  for_each = aws_subnet.db

  vpc_id = aws_vpc.main.id
  tags = {
    Name = "${local.cluster_name}-db-rt-${each.key}"
  }
}
resource "aws_route_table_association" "db" {
  for_each       = aws_subnet.db
  subnet_id      = each.value.id
  route_table_id = aws_route_table.db[each.key].id
}