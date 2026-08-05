# ────────────────────────────────────────────────
# RDS Subnet Group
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

  allocated_storage     = var.db_allocated_storage
  max_allocated_storage = 100
  storage_type          = "gp3"
  storage_encrypted     = true

  db_name  = var.db_name
  username = var.db_username
  #  AWS Secrets Manager가 자동 생성/관리 
  # → 나중에 apply-all 스크립트가 이 비밀번호를 꺼내서 Kubernetes Secret으로 전달하는 방식
  manage_master_user_password = true

  # 해커톤 기간(짧은 프로젝트) 비용 절감을 위해 Single-AZ
  multi_az = false

  publicly_accessible    = false
  db_subnet_group_name   = aws_db_subnet_group.main.name
  vpc_security_group_ids = [aws_security_group.rds.id]

  backup_retention_period = 7
  backup_window           = "18:00-19:00" # UTC 기준 (KST 03:00~04:00)
  maintenance_window      = "sun:19:00-sun:20:00"

  deletion_protection = false
  skip_final_snapshot  = true
  apply_immediately    = true

  tags = { Name = "${local.cluster_name}-mysql" }
}