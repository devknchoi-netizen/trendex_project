# ────────────────────────────────────────────────
# IRSA: was pod가 Bedrock(InvokeModel)을 호출할 수 있도록
# EKS 클러스터 OIDC provider + IAM Role을 연결한다.
# (로컬 docker-compose는 ~/.aws 자격증명을 마운트해서 썼지만,
#  클러스터의 pod는 사람 자격증명이 없으므로 이 연결이 필요하다)
# ────────────────────────────────────────────────

data "tls_certificate" "eks_oidc" {
  url = aws_eks_cluster.main.identity[0].oidc[0].issuer
}

resource "aws_iam_openid_connect_provider" "eks" {
  url             = aws_eks_cluster.main.identity[0].oidc[0].issuer
  client_id_list  = ["sts.amazonaws.com"]
  thumbprint_list = [data.tls_certificate.eks_oidc.certificates[0].sha1_fingerprint]
}

locals {
  eks_oidc_issuer_no_scheme = replace(aws_eks_cluster.main.identity[0].oidc[0].issuer, "https://", "")
  was_service_account       = "system:serviceaccount:trendx2:was"
}

data "aws_iam_policy_document" "was_bedrock_assume" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.eks.arn]
    }

    condition {
      test     = "StringEquals"
      variable = "${local.eks_oidc_issuer_no_scheme}:sub"
      values   = [local.was_service_account]
    }

    condition {
      test     = "StringEquals"
      variable = "${local.eks_oidc_issuer_no_scheme}:aud"
      values   = ["sts.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "was_bedrock" {
  name               = "${local.cluster_name}-was-bedrock-role"
  assume_role_policy = data.aws_iam_policy_document.was_bedrock_assume.json
}

data "aws_iam_policy_document" "was_bedrock_invoke" {
  statement {
    effect  = "Allow"
    actions = ["bedrock:InvokeModel"]
    resources = [
      # Haiku 4.5는 on-demand 직접 호출이 안 되고 inference profile을 통해서만 호출 가능.
      # global 프로필이 여러 리전 중 아무 곳으로나 라우팅할 수 있어 foundation-model도 와일드카드로 허용.
      "arn:aws:bedrock:${var.aws_region}:${data.aws_caller_identity.current.account_id}:inference-profile/global.anthropic.claude-haiku-4-5-20251001-v1:0",
      "arn:aws:bedrock:*::foundation-model/anthropic.claude-haiku-4-5-20251001-v1:0",
    ]
  }
}

resource "aws_iam_role_policy" "was_bedrock_invoke" {
  name   = "${local.cluster_name}-was-bedrock-invoke"
  role   = aws_iam_role.was_bedrock.id
  policy = data.aws_iam_policy_document.was_bedrock_invoke.json
}

output "was_bedrock_role_arn" {
  value = aws_iam_role.was_bedrock.arn
}
