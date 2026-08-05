# ────────────────────────────────────────────────
# ECR 저장소 (was / web / batch)
# ────────────────────────────────────────────────
locals {
  ecr_repo_names = ["was", "web", "batch"]
}

resource "aws_ecr_repository" "this" {
  for_each = toset(local.ecr_repo_names)

  name                 = "${local.cluster_name}/${each.key}"
  # 이미지 태그
  # 같은 이미지 태그를 다시 push할 수 있다. -> 실습/개발할 때 유용 
  # 운영 환경에서는 버전 번호, commit ID 등을 활용하여 구분하는 게 적절(안전)
  image_tag_mutability = "MUTABLE"

  # 테라폼 명령으로 destroy 실행 시 이미지 부분 저장소와 함께 삭제할 것인가? 
  # 운영 시에는 달라질 수 있음 
  force_delete         = true

  # 이미지 push할 때 알려진 취약점들 자동 검사 처리
  image_scanning_configuration {
    scan_on_push = true
  }

  tags = {
    Name = "${local.cluster_name}-ecr-${each.key}-repo"
  }
}

# ────────────────────────────────────────────────
# Lifecycle Policy — 최신 이미지 10개만 유지
# ────────────────────────────────────────────────
# 정책 :  태그와 상관 없이 최근 push된 이미지 10개만 유지, 
#        오래된 이미지는 만료(CI/CD 적용 이후 확인) -> 회사 상황에 따라 정책 다를 수 있음
resource "aws_ecr_lifecycle_policy" "this" {
  for_each = aws_ecr_repository.this

  repository = each.value.name

  # 정책 구성 -> 현재 작성은 HCL 문법으로 작성 -> ECR의 요구 사항 JSON 형태로 변환 구성
  policy = jsonencode({
    rules = [
      {
        rulePriority = 1
        description  = "최신 이미지 10개만 유지"
        selection = {
          # 태그 존재 여부 상관 없다. 모든 이미지 대상
          tagStatus   = "any"
          countNumber = 10
          # 저장된 이미지 개수가 기준을 초과하면 오래된 이미지를 제외 -> 최신순
          countType   = "imageCountMoreThan"
        }
        action = { type = "expire" } # 오래된 이미지 만료시켜서 삭제
      }
    ]
  })
}