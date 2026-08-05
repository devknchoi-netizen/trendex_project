# ────────────────────────────────────────────────
# RDS Subnet Group
# ────────────────────────────────────────────────
resource "aws_db_subnet_group" "main" {                # RDS가 사용할 서브넷 그룹 리소스 생성 (RDS는 개별 서브넷이 아닌 서브넷 그룹 단위로 배치됨)
  name       = "${local.cluster_name}-db-subnet-group" # 서브넷 그룹 이름
  subnet_ids = values(aws_subnet.db)[*].id             # db 서브넷 맵(a, c)의 값들에서 id만 추출한 리스트 → 두 AZ의 DB 서브넷 모두 포함

  tags = { Name = "${local.cluster_name}-db-subnet-group" } # 이름 태그
}

# ────────────────────────────────────────────────
# RDS MySQL
# 배치(하루 1회) 성격이라 Single-AZ로 비용 절감
# manage_master_user_password=true:
# 비밀번호는 코드에 두지 않고 AWS Secrets Manager가 관리
# ────────────────────────────────────────────────
resource "aws_db_instance" "mysql" {         # RDS MySQL 인스턴스 리소스 생성
  identifier = "${local.cluster_name}-mysql" # RDS 인스턴스 식별자(이름)

  engine         = "mysql"               # 데이터베이스 엔진: MySQL
  engine_version = "8.0"                 # MySQL 버전 8.0
  instance_class = var.db_instance_class # 인스턴스 사양 (변수, 기본값 db.t3.micro)

  allocated_storage     = var.db_allocated_storage # 초기 할당 스토리지 용량 (변수, 기본값 20GB)
  max_allocated_storage = 100                      # 스토리지 오토스케일링 상한선: 최대 100GB까지 자동 확장 허용
  storage_type          = "gp3"                    # 스토리지 타입: gp3 (범용 SSD, gp2 대비 성능/비용 효율 개선)
  storage_encrypted     = true                     # 저장 데이터 암호화 활성화 (KMS 기본 키 사용)

  db_name  = var.db_name     # 초기 생성할 데이터베이스 이름 (변수, 기본값 "etf")
  username = var.db_username # 마스터 계정 사용자명 (변수, 기본값 "admin")
  #  AWS Secrets Manager가 자동 생성/관리 
  # → 나중에 apply-all 스크립트가 이 비밀번호를 꺼내서 Kubernetes Secret으로 전달하는 방식
  manage_master_user_password = true # 비밀번호를 코드/state에 두지 않고 AWS Secrets Manager가 자동 생성·관리하도록 위임 (보안 강화)

  # 해커톤 기간(짧은 프로젝트) 비용 절감을 위해 Single-AZ
  multi_az = false # Multi-AZ(자동 장애조치용 대기 인스턴스) 비활성화, 단일 AZ로 운영해 비용 절감

  publicly_accessible    = false                         # 퍼블릭 IP 없음 - 인터넷에서 직접 접근 불가, VPC 내부에서만 접근 가능
  db_subnet_group_name   = aws_db_subnet_group.main.name # 위에서 만든 DB 서브넷 그룹 사용
  vpc_security_group_ids = [aws_security_group.rds.id]   # 앞서 만든 RDS 전용 보안 그룹 적용 (EKS 클러스터 SG에서만 3306 접근 허용)

  backup_retention_period = 7                     # 자동 백업 보관 기간: 7일
  backup_window           = "18:00-19:00"         # UTC 기준 (KST 03:00~04:00)   # 자동 백업이 실행될 시간대 (트래픽 적은 새벽 시간대로 설정)
  maintenance_window      = "sun:19:00-sun:20:00" # 정기 유지보수(패치 등) 가능 시간대: 매주 일요일 19:00~20:00 UTC

  deletion_protection = false # 삭제 방지 비활성화 - terraform destroy나 콘솔에서 실수로도 삭제 가능 (운영에서는 true 권장)
  skip_final_snapshot = true  # 삭제 시 최종 스냅샷을 남기지 않고 즉시 삭제 (개발/단기 프로젝트용, 운영에서는 위험할 수 있음)
  apply_immediately   = true  # 설정 변경 시 유지보수 창을 기다리지 않고 즉시 적용

  tags = { Name = "${local.cluster_name}-mysql" } # 이름 태그
}