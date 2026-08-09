# ────────────────────────────────────────────────
# RDS Subnet Group - 서로 다른 AZ의 DB 서브넷 사용
# ────────────────────────────────────────────────
resource "aws_db_subnet_group" "main" {
  name       = "${local.cluster_name}-db-subnet-group"
  subnet_ids = values(aws_subnet.db)[*].id

  tags = { Name = "${local.cluster_name}-db-subnet-group" }
}

# ────────────────────────────────────────────────
# RDS MySQL
# 배치(하루 1회) 성격이라 Single-AZ로 비용 절감
# manage_master_user_password=true:
# 비밀번호는 코드에 두지 않고 AWS Secrets Manager가 관리
# ────────────────────────────────────────────────
resource "aws_db_instance" "mysql" {
  identifier = "${local.cluster_name}-mysql"

  engine         = "mysql"
  engine_version = "8.0"
  instance_class = var.db_instance_class

  # 기존 저장 공간 20GB 
  allocated_storage = var.db_allocated_storage
  # 최대 100GB 증가 가능 -> 필요에 따라 증가만 됨
  max_allocated_storage = 100
  # 범용 스토리지 
  storage_type = "gp3"
  # 스냅샷 암호화 설정
  storage_encrypted = true

  db_name  = var.db_name
  username = var.db_username
  # 관리자 비번은 AWS Secrets Manager 사용하도록 -> 유료 
  #  AWS Secrets Manager가 자동 생성/관리 
  # → 나중에 apply-all 스크립트가 이 비밀번호를 꺼내서 Kubernetes Secret으로 전달하는 방식
  manage_master_user_password = true

  # AZ - a : primary MYSQL  
  # AZ - c : standby MYSQL (장애 시 대응용)
  # 장애 대응, 오류 발생 시 복제본 생성 서비스 유지 
  multi_az = true

  # 퍼블릭 IP x 
  publicly_accessible = false
  # 서브넷 그룹 
  db_subnet_group_name = aws_db_subnet_group.main.name
  # vpc 보안 그룹 
  vpc_security_group_ids = [aws_security_group.rds.id]

  # 7일간 보관 
  backup_retention_period = 7
  # 백업 수행 시간 -> UTC 시간 기준, 한국 시간 +9시간 # UTC 기준 (KST 03:00~04:00)
  backup_window = "18:00-19:00"
  # RDS 패치 시간 -> UTC 시간 기준
  maintenance_window = "sun:19:00-sun:20:00"

  # 삭제 방지 기능 안함 (운영 시 유지)
  deletion_protection = false
  # 삭제 시 최종 스냅샷 운영 X, 실습 O 
  skip_final_snapshot = true
  # rds 변경 사항 -> 즉시 반영 (유지 보수 -> aws)
  apply_immediately = true

  tags = { Name = "${local.cluster_name}-mysql" }
}