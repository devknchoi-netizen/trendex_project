# trendex-dashboard
ETF/지수 트렌드 시각화 및 AI 기반 시장 요약 대시보드 (DevOps 인프라 프로젝트)

## 폴더 구조
- /pipeline  → 데이터 수집·DB
- /app/web   → Web 
- /app/was   → WAS/백엔드 API 
- /infra     → Terraform, K8s manifest 

## 브랜치 규칙
- 각자 담당 브랜치에서 작업 → PR 생성 → 본인이 리뷰 후 main 병합

## 사전 준비 (Prerequisites)

### Terraform
인프라 코드를 실행하는 도구.

- 설치: https://developer.hashicorp.com/terraform/install#darwin
  - Windows: AMD64 다운로드 및 설치
  - macOS: `brew tap hashicorp/tap` → `brew install hashicorp/tap/terraform`
- 설치 확인:
  ```
  terraform -version
  # Terraform v1.15.8
  # on windows_amd64
  ```

### AWS CLI
AWS와 통신하는 CLI (로그인, 리소스 조회 등).

- 설치: https://awscli.amazonaws.com/AWSCLIV2.msi
- 설치 확인:
  ```
  aws --version
  # aws-cli/2.36.7 Python/3.14.6 Windows/11 exe/AMD64
  ```

### Docker
이미지를 컨테이너로 보관해 어디서나 똑같이 실행하게 돕는 가상화 플랫폼 (Docker Desktop 사용).

- 설치: https://docs.docker.com/get-started/get-docker/
  - Windows: Docker Desktop for Windows - x86_64 다운로드
- 설치 확인:
  ```
  docker --version
  # Docker version 29.6.1, build 8900f1d
  ```

### kubectl
쿠버네티스 클러스터를 제어하고 관리하기 위한 CLI 도구.

- 설치: Windows/macOS는 Docker 설치 시 기본 지원
- 설치 확인:
  ```
  kubectl version --client
  # Client Version: v1.36.1
  # Kustomize Version: v5.8.1
  ```

### Git
버전 관리.

- 설치: https://git-scm.com/install
  - Windows: Standalone Installer - Git for Windows/x64 Setup 다운로드
  - macOS: `brew install git`
- 설치 확인:
  ```
  git --version
  # git version 2.55.0.windows.3
  ```

## AWS 자격 증명 확인

`aws sts get-caller-identity`로 현재 AWS CLI 요청을 인증하는 IAM 사용자/역할 정보를 확인한다.

```json
{
  "UserId": "AIDA4BQ37IDRSNLUUBGE5",
  "Account": "827913617635",
  "Arn": "arn:aws:iam::827913617635:user/de-ai-03"
}
```

| 필드 | 의미 |
|---|---|
| `UserId` | 현재 인증된 개체의 고유 ID |
| `Account` | 자격 증명을 소유한 12자리 AWS 계정 ID |
| `Arn` | 현재 활성화된 자격 증명의 ARN 경로 |

## Terraform 명령어 모음

`infra` 폴더가 있는 프로젝트 루트에서 실행한다.

| 명령어 | 설명 |
|---|---|
| `terraform -chdir="./infra" init` | 프로바이더 다운로드 등 초기화 |
| `terraform -chdir="./infra" fmt` | 코드를 정해진 규칙에 맞게 자동 정렬 |
| `terraform -chdir="./infra" validate` | 문법 오류, 리소스 간 참조 관계, 필수 속성 누락 등을 사전 검증 |
| `terraform -chdir="./infra" plan` | 실제 적용 시 어떤 변경이 일어날지 미리 계산해서 보여줌 |
| `terraform -chdir="./infra" apply` | 실제로 클라우드 자원을 생성·수정·삭제 |
| `terraform -chdir="./infra" destroy` | 관리 중인 모든 인프라 자원을 완전히 삭제 |

## Terraform 파일 실행 순서 (01~12)

### 1. 기초 설정
- `01_version.tf` : Terraform CLI 버전과 AWS 프로바이더 버전을 고정해 팀원 간 버전 차이로 인한 오류를 막는다.
- `02_variables.tf` : `environment`, `project_name`, `vpc_cidr` 등 나중에 쓰일 모든 입력값을 정의한다.
- `03_locals.tf` : 위 변수들을 조합해 `cluster_name`, `common_tags`처럼 실제 리소스 블록에서 바로 쓰이는 파생값을 만든다.
- `04_provider.tf` : `common_tags`를 `default_tags`로 걸어 리전과 함께 AWS 연결을 설정한다.

### 2. 네트워크
- `05_vpc.tf` : VPC, IGW, public/app/db 서브넷 6개, NAT Gateway 2개, 라우팅 테이블과 연결까지 한 번에 만든다.
- 이 파일이 EKS나 RDS보다 먼저 와야 하는 이유는 이후 모든 리소스가 `subnet_id`나 `vpc_id`를 참조하기 때문 (EKS 클러스터의 `vpc_config.subnet_ids` 등).

### 3. 권한·로그 준비
- `06_iam.tf` : 클러스터용 Role(컴퓨팅/스토리지/네트워킹/로드밸런싱 관리 권한)과 노드용 Role(클러스터 참여/ECR pull 권한)을 만든다.
- `07_cloudwatch.tf` : 컨트롤 플레인 로그를 받을 로그 그룹을 미리 만들어둔다.
- 두 파일은 `08_eks.tf`의 `depends_on`에 명시적으로 걸려 있어서, IAM 정책 부착과 로그 그룹 생성이 끝난 뒤에야 EKS 클러스터 생성이 시작된다.

### 4. EKS 클러스터
- `08_eks.tf` : 하나의 파일 안에서 클러스터 본체, metrics-server addon, 추가 관리자용 access entry까지 함께 정의되어 있고, 지금까지의 네트워크·IAM·로그 리소스를 모두 가져다 쓴다.
- 클러스터 생성은 보통 10~20분 정도 걸리는 가장 무거운 단계.

### 5. 보안·이미지·데이터베이스
EKS가 완성된 뒤에야 의미가 생기는 리소스들.

- `09_security_group.tf` : RDS 보안 그룹은 `aws_eks_cluster.main.vpc_config[0].cluster_security_group_id`를 직접 참조하므로 EKS가 먼저 존재해야 한다.
- `11_rds.tf` : 이 보안 그룹과 db 서브넷 그룹을 함께 써서 MySQL 인스턴스를 만든다.
- `10_ecr.tf` : 사실 EKS와 직접적인 의존 관계는 없고 이미지 저장소 역할이라 언제 만들어져도 상관없지만, 논리적으로 "컴퓨팅 계층이 쓸 부속 리소스"로 묶여 이 자리에 배치.

### 6. 출력
- `12_output.tf` : 앞의 모든 리소스 속성(엔드포인트, ARN, ID 등)을 값으로 꺼내오는 구간이라 항상 마지막에 위치한다.

## 현재 기준 VPC 리소스 맵

```
┌── ap-southeast-1a ── routing table ── network ──┐
│   public-a ----------- public-rt ----- igw      │
│   db-a     ----------- db-rt-a                  │
│   app-a    ----------- app-rt-a ------ nat-a    │
└─────────────────────────────────────────────────┘

┌── ap-southeast-1c ── routing table ── network ──┐
│   public-c ----------- public-rt ----- igw      │
│   db-c     ----------- db-rt-c                  │
│   app-c    ----------- app-rt-c ------ nat-c    │
└─────────────────────────────────────────────────┘
```

- `public-rt`는 두 AZ가 공유하는 하나의 라우트 테이블이고, `db-rt`/`app-rt`는 AZ별로 별도 생성된다.
- 이 외에 VPC 생성 시 AWS가 자동으로 만드는 "메인 라우트 테이블(Main Route Table)"이 있으며, 어떤 서브넷과도 명시적으로 연결되어 있지 않다.


