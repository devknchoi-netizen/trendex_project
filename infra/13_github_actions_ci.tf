# ─────────────────────────────────────────────
# Github Action이 장기키(pem, access key)없이 임시 자격 증명(OIDC)을 이용 인증 역활,권한등 처리
# 발급받아서 was/api/web/batch 이미지를 ECR에 PUSH 목적 -> 보안 관리 이슈 x (깃상에 변수등이라도 존재 x)
#
# 누가 발급한 인증 토큰을 신뢰할것인가?(발급 기관), Github에서 어떤 실행를 할때 인증 허가할것인가?
# 이 2개의 대한 내용을 role에 반영하여 arn 구성
# ─────────────────────────────────────────────

# 현재 어떤 사용자(IAM)/역활등이 실행중이지 => data => 조회후 채움
data "aws_caller_identity" "current" {}
# AWS 영역 구분값 조회
data "aws_partition" "current" {}

locals {
  # 위의 값을 조회하여 oidc를 발급하는 공급자의 arn 생성
  github_actions_oidc_provider_arn = "arn:${data.aws_partition.current.partition}:iam::${data.aws_caller_identity.current.account_id}:oidc-provider/token.actions.githubusercontent.com"

  # IAM Role에서 사용가능한 Github 저장소, 브런치 지정 (소유자, 저장소, 브런치)
  github_actions_ci_subject = "repo:${var.github_owner}@${var.github_owner_id}/${var.github_ci_repository}@${var.github_ci_repository_id}:ref:refs/heads/${var.github_ci_branch}"
}

# ─────────────────────────────────────────────
# oidc PROVIDER 생성. IAM Role을 이용하여 Github action을 사용하도록 신뢰연결
# 주의: AWS 계정당 이 Provider는 1개만 존재할 수 있다.
# devops_tf_k8s_ci와 같은 AWS 계정을 쓴다면 create_github_oidc_provider = false로
# 꺼서 기존 Provider를 재사용해야 EntityAlreadyExists 충돌이 나지 않는다.
# ─────────────────────────────────────────────
resource "aws_iam_openid_connect_provider" "github_actions" {
  count = var.enable_github_actions_ci && var.create_github_oidc_provider ? 1 : 0

  url             = "https://token.actions.githubusercontent.com" # 발급처 주소
  client_id_list  = ["sts.amazonaws.com"]                         # aws sts 사용 목적으로 발급한다

  tags = {
    Name = "github-actions-oidc"
  }
}

data "aws_iam_policy_document" "github_actions_ci_assume" {
  count = var.enable_github_actions_ci ? 1 : 0

  statement {
    sid     = "GitHubActionsAssumeRole"
    effect  = "Allow"
    actions = ["sts:AssumeRoleWithWebIdentity"]

    # AWS서비스가 아니라 외부 인증기관을 신뢰
    principals {
      type        = "Federated"
      identifiers = [local.github_actions_oidc_provider_arn]
    }
    # 조건 : 다른 서비스용 토큰 발급 거부
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }
    # 조건 : 다른 저장소, 다른 브런치 Role 사용 x
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = [local.github_actions_ci_subject]
    }
  }
}

# ─────────────────────────────────────────────
# CI Role — 유효시간 1시간, 위 신뢰정책을 통해서만 위임 가능
# ─────────────────────────────────────────────
resource "aws_iam_role" "github_actions_ci" {
  count = var.enable_github_actions_ci ? 1 : 0

  name                  = "${local.cluster_name}-github-actions-ci-role"
  description           = "GitHub Actions CI role for was/api/web/batch image push"
  assume_role_policy    = data.aws_iam_policy_document.github_actions_ci_assume[0].json
  max_session_duration  = 3600 # 1시간
  depends_on            = [aws_iam_openid_connect_provider.github_actions]
}

data "aws_iam_policy_document" "github_actions_ci" {
  count = var.enable_github_actions_ci ? 1 : 0

  # ECR 로그인 허용 정책
  statement {
    sid       = "ECRLogin"
    effect    = "Allow"
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"]
  }

  # was/api/web/batch 4개 이미지 Push 권한 정책 허가
  # aws_ecr_repository.this가 for_each로 생성되므로, 저장소가 늘어도 이 정책은 자동 반영됨
  statement {
    sid    = "PushApplicationImages"
    effect = "Allow"
    actions = [
      "ecr:BatchCheckLayerAvailability",
      "ecr:BatchGetImage",
      "ecr:CompleteLayerUpload",
      "ecr:DescribeImages",
      "ecr:GetDownloadUrlForLayer",
      "ecr:InitiateLayerUpload",
      "ecr:PutImage",
      "ecr:UploadLayerPart"
    ]
    resources = [for repo in aws_ecr_repository.this : repo.arn]
  }
}

# IAM Role에 ECR 정책 추가 연결
resource "aws_iam_role_policy" "github_actions_ci" {
  count  = var.enable_github_actions_ci ? 1 : 0
  name   = "${local.cluster_name}-ecr-push-policy"
  role   = aws_iam_role.github_actions_ci[0].id
  policy = data.aws_iam_policy_document.github_actions_ci[0].json
}
