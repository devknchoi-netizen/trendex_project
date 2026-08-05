# ────────────────────────────────────────────────
# ECR 저장소 (was / web / batch)
# ────────────────────────────────────────────────
locals {
  ecr_repo_names = ["was", "web", "batch"] # 생성할 ECR 저장소 이름 목록 (애플리케이션 컴포넌트 단위로 분리)
}

resource "aws_ecr_repository" "this" {   # ECR(컨테이너 이미지 저장소) 리소스 생성
  for_each = toset(local.ecr_repo_names) # 리스트를 set으로 변환 후 순회 → was, web, batch 각각 저장소 생성 (for_each는 set/map만 허용하므로 toset 필요)

  name = "${local.cluster_name}/${each.key}" # 저장소 이름: "클러스터명/컴포넌트명" 형식 (예: trendex-eks-auto-dev/was)
  # 이미지 태그
  # 같은 이미지 태그를 다시 push할 수 있다. -> 실습/개발할 때 유용 
  # 운영 환경에서는 버전 번호, commit ID 등을 활용하여 구분하는 게 적절(안전)
  image_tag_mutability = "MUTABLE" # 동일 태그(예: latest)로 이미지를 덮어쓰기 가능하도록 설정 (개발 편의용, 운영에서는 IMMUTABLE 권장)

  # 테라폼 명령으로 destroy 실행 시 이미지 부분 저장소와 함께 삭제할 것인가? 
  # 운영 시에는 달라질 수 있음 
  force_delete = true # 저장소 안에 이미지가 남아있어도 terraform destroy 시 강제로 함께 삭제 (운영에서는 위험할 수 있어 false 고려 필요)

  # 이미지 push할 때 알려진 취약점들 자동 검사 처리
  image_scanning_configuration { # 이미지 취약점 스캔 설정 블록
    scan_on_push = true          # 이미지가 push될 때마다 자동으로 알려진 CVE 취약점 스캔 실행
  }

  tags = {
    Name = "${local.cluster_name}-ecr-${each.key}-repo" # 이름 태그 (예: trendex-eks-auto-dev-ecr-was-repo)
  }
}

# ────────────────────────────────────────────────
# Lifecycle Policy — 최신 이미지 10개만 유지
# ────────────────────────────────────────────────
# 정책 :  태그와 상관 없이 최근 push된 이미지 10개만 유지, 
#        오래된 이미지는 만료(CI/CD 적용 이후 확인) -> 회사 상황에 따라 정책 다를 수 있음
resource "aws_ecr_lifecycle_policy" "this" { # ECR 이미지 자동 정리(라이프사이클) 정책 리소스
  for_each = aws_ecr_repository.this         # 위에서 만든 저장소(was, web, batch) 각각에 정책 적용

  repository = each.value.name # 정책을 적용할 저장소 이름

  # 정책 구성 -> 현재 작성은 HCL 문법으로 작성 -> ECR의 요구 사항 JSON 형태로 변환 구성
  policy = jsonencode({ # HCL 객체를 ECR이 요구하는 JSON 문자열로 변환
    rules = [
      {
        rulePriority = 1                # 규칙 우선순위 (숫자가 낮을수록 먼저 적용, 규칙이 하나뿐이라 1)
        description  = "최신 이미지 10개만 유지" # 규칙 설명
        selection = {                   # 어떤 이미지를 대상으로 할지 선택 조건
          # 태그 존재 여부 상관 없다. 모든 이미지 대상
          tagStatus   = "any" # 태그가 있든 없든 모든 이미지를 대상으로 함
          countNumber = 10    # 기준 개수: 10
          # 저장된 이미지 개수가 기준을 초과하면 오래된 이미지를 제외 -> 최신순
          countType = "imageCountMoreThan" # 조건 타입: 이미지 개수가 countNumber(10)를 초과하면 적용 (최신 10개는 남기고 그 이상 오래된 것들이 대상)
        }
        action = { type = "expire" } # 오래된 이미지 만료시켜서 삭제       # 조건에 해당하는(10개 초과분의 오래된) 이미지를 만료시켜 삭제
      }
    ]
  })
}