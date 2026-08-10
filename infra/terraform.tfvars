aws_region   = "ap-southeast-1"
project_name = "trendx2-eks-auto"
environment  = "dev"

kubernetes_version = "1.35"

# 운영 환경에서는 반드시 본인/회사 공인 IP만 허용
cluster_endpoint_public_access_cidrs = ["0.0.0.0/0"]

additional_admin_role_arns = []

# 비용을 더 낮추려면 Single-AZ로 변경할 수 있지만 현재는 v2와 동일한 Multi-AZ 효과를 유지
db_instance_class    = "db.t3.medium"
db_allocated_storage = 20

# ------------------------------------------------------------
# GitHub Actions CI, OIDC 관련 추가
# ------------------------------------------------------------
enable_github_actions_ci = true
github_owner             = "josiah113366-sketch" # 팀 저장소 소유주명
github_ci_repository     = "trendex-dashboard"   # 팀 저장소 이름 (monorepo, feature/infra-ci 브랜치)
github_ci_branch         = "feature/infra-ci"    # 어던 브런치에서만 ECR push를 위한 인증 허가할것인가
# 최초라면 true, 만약 1번 이상 수행 => aws내 iam 본인 계정에 등록되어있다면 false로 설정
# (계정을 공유하는 다른 프로젝트가 이미 token.actions.githubusercontent.com OIDC provider를
#  만들어서 갖고 있음 - 우리가 true로 두면 서로 만들었다 지웠다 하며 충돌한다. false로 두고
#  트러스트 정책은 고정 ARN(github_actions_oidc_provider_arn)으로 참조만 한다.)
create_github_oidc_provider = false
# 조회발급 -> 추후 세팅 => git 로그인 처리후 조회 => 모두 숫자임
github_owner_id         = "307806325"
github_ci_repository_id = "1321405443"