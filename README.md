# trendex-dashboard

ETF/지수 트렌드 시각화 및 AI 기반 시장 요약 대시보드 (DevOps 인프라 프로젝트)

이 문서는 `feature/was` 브랜치(신윤모 담당: 지수 시세 연동 + AI 시장 요약)의
작업 내용을 정리한다.

## 담당 범위

- **KIS(한국투자증권) Open API** 직접 호출 — 국내/해외 지수 시세
- **AWS Bedrock**을 이용한 AI 시장 요약 배치
- DB 조회(ETF 목록/랭킹/트리맵)는 김태원님 담당 — 건드리지 않음

## 아키텍처

```
브라우저 → nginx(web, :8080)
             ├─ /              → 정적 파일 그대로 응답 (frontend/)
             ├─ /api/v1/...    → was(FastAPI, :8000) — 내 KIS/Bedrock
             └─ /api/...       → api(FastAPI, :8001) — 김태원님 DB 조회

was            : KIS 지수 API 직접 호출(TTLCache) + Bedrock 요약 배치(24h 주기 + 즉시 1회)
                  국내 지수(KOSPI/KOSDAQ/KOSPI200) 분봉 히스토리는
                  김태원님의 MySQL(etf DB)에 index_history 테이블만 추가해서 공유
api + db        : 김태원님 담당 (MySQL etf DB, api/main.py) — 그대로 둠
```

## 실행 방법

```bash
docker compose up -d db                                  # MySQL 먼저
docker compose --profile tools run --rm loader            # data/의 CSV를 etf 테이블로 1회 적재
docker compose up -d --build                               # 전체 기동
```

`backend/.env` 필요 (`.env.example` 참고): `KIS_APP_KEY`, `KIS_APP_SECRET`.
Bedrock/DynamoDB 등 AWS 호출은 `~/.aws` 자격증명을 컨테이너에 마운트해서 재사용.

## 작업 내역

### 백엔드 (KIS + Bedrock)
- FastAPI 기반 `was` 서비스 구축: KIS Open API로 국내 지수(KOSPI/KOSDAQ/KOSPI200) 및
  해외 지수(DOW/NASDAQ/S&P500/필라델피아반도체/상해종합) 시세 조회, TTLCache로 캐싱
- 해외지수 종목코드 확정: `.DJI`(DOW), `COMP`(NASDAQ), `SPX`(S&P500), `SOX`(필라델피아반도체),
  `SHANG`(상해종합)
- Bedrock으로 AI 시장 요약 생성, 스케줄러로 24시간 주기 배치 실행 (+ 기동 시 즉시 1회),
  수동 재실행용 `/internal/summary/run` 엔드포인트 제공
- Bedrock 모델은 `ap-southeast-1` 리전에서 on-demand 지원되는
  `claude-3-5-sonnet-20240620-v1:0`을 직접 지정 (cross-region inference profile은
  계정 IAM 정책상 막힌 리전으로 라우팅될 수 있어 미사용)
- `/health/live`, `/health/ready`, `/metrics`(Prometheus) 제공

### 지수 인트라데이 차트
- KIS 분봉 응답(최근 100분)을 그대로 노출하는 `/api/v1/index/series` 엔드포인트 추가
- 스케줄러가 10분마다 폴링해 하루 전체(09:00~) 분봉을 이어붙여 저장
- 저장소는 김태원님의 MySQL(`etf` DB)에 `index_history` 테이블을 추가하는 방식으로 구현
  (그의 기존 테이블/코드는 수정하지 않음)

### 프론트 연동
- 김태원님의 `front/*.html`을 `frontend/`로 가져와, 지수 카드와 AI 시장 요약 섹션만
  실제 API에 연동. 트리맵/랭킹/신규상장 등 DB 기반 위젯은 원본 그대로 유지
- nginx에서 `/api/v1/`(was)과 `/api/`(김태원님 api)를 경로 기준으로 분기

### 인프라
- `docker-compose.yml`: `db`(MySQL, 김태원님) + `api`(김태원님) + `was`(신윤모) + `web`(nginx) +
  `loader`(CSV 최초 적재용, `--profile tools`) 구성
- `backend/.env`, `crawler/.env`는 gitignore 처리, `.env.example`로 템플릿만 커밋

### KRX 데이터 자동 수집 (`crawler/`, 진행 중)
- 김태원님이 수동으로 받던 ETF CSV(`basic_`, `sise_`, `상품검색.csv`) 중 `basic_`/`sise_`
  두 파일을 오픈소스 라이브러리 `pykrx`로 자동화. KRX Data Marketplace 정회원 로그인
  (`KRX_ID`/`KRX_PW`) 필요
- pykrx의 저수준 클래스(`ETF_전종목기본종목`, `전종목시세_ETF`)를 사용하고 컬럼명을
  원본 CSV 헤더와 동일하게 매핑 — 김태원님의 `db/transform.py`는 수정 없이 그대로 호환
- `상품검색.csv`(분류체계/수익률/추적오차/괴리율/변동성)는 pykrx가 지원하지 않아 미해결

---

# CI 인프라 (feature/infra-ci)

# 목표
- CI Workflow 구성
  ```
    # 소스 변경 => push => GitHub Actions => 이미지 생성 => 임시인증(OIDC) => ECR 업데이트 : devops관련
    # 최초 1회 인프라 구성(테라폼) => 변경시 반영됨
    devops_tf_k8s_ci -> GitHub Actions -> AWS ECR 
  ```
- 지금까지 구성한 인프라(aws 기반 테라폼구성)와 플랫폼/서비스(쿠버네티스) 위에 Devops 올려서 형태 최종 완성

- 세부적인 workflow
```
        개발자 Push/PR
            │
            ▼
        GitHub Actions
            │
            ├─ Terraform fmt / validate / apply  # 인프라 구성/변경사항 반영

            ├─ WEB Docker 이미지 빌드              # web, was 이미지 생성 병렬 구성
            ├─ WEB /health 테스트
            ├─ WAS Python 문법 검사
            ├─ WAS Docker 이미지 빌드
            ├─ WAS /health 테스트
            
            ├─ GitHub OIDC로 AWS 임시 인증         # pem 사용 x, OIDC 임시 인증서로 발급받아서 로그인
            
            ├─ WEB 이미지 ECR Push                # 이미지 푸시 -> 태그 수정(해시값,commit id등) -> CD 작동의 근거가됨
            ├─ WAS 이미지 ECR Push
            └─ ECR 이미지 등록 확인
```
- devops_tf_k8s_ci 는 CI/CD 구성에서 `CI 영역만 담당하는 소스 저장소(source repository)` 임

# 프로젝트 구조
```text
        devops-tf-k8s-ci/
        ├─ setup-ci.bat             # 신규 1회 수행 : Windows CI 전체 최초 설정
        ├─ setup-ci.sh              # 신규 1회 수행 : macOS/Linux/WSL CI 전체 최초 설정
        ├─ validate-ci.bat          # 신규 수시 수행 : Windows 로컬 CI 재검증 
        ├─ validate-ci.sh           # 신규 수시 수행 : macOS/Linux/WSL 로컬 CI 재검증
        ├─ project.bat              # 신규 인프라 구성시/변경되면 수행 : Windows 전체 명령 진입점
        ├─ project.sh               # 신규 인프라 구성시/변경되면 수행 : macOS/Linux/WSL 전체 명령 진입점
        ├─ .github/                 # 신규
        │  ├─ workflows/ci.yml      # 신규 GitHub Actions CI Workflow
        │  └─ dependabot.yml        # 신규 GitHub Actions 버전 점검
        ├─ apps/
        │  ├─ web/                  # Nginx 소스와 Dockerfile
        │  └─ was/                  # FastAPI 소스와 Dockerfile
        ├─ infra/
        │  ├─ github-actions-ci.tf  # 신규 GitHub OIDC, CI IAM Role, ECR Push 정책
        │  ├─ variables.tf          # 수정 CI 입력변수 추가 (OIDC, Git Action, Github 관련)
        │  ├─ outputs.tf            # GitHub Actions Role ARN 출력 추가
        │  └─ ...                   # 기존 인프라 구성 파일 동일
        ├─ scripts/
        │  ├─ ci/
        │  │  ├─ verify_ci_config.py # CI 파일과 terraform.tfvars 사전 검사
        │  │  ├─ linux/             # macOS/Linux/WSL CI 실행 로직
        │  │  └─ windows/           # Windows CMD CI 실행 로직
        │  ├─ deploy/               # 최초 수동 배포가 필요할 때 사용하는 로직
        │  ├─ ops/                  # 상태 확인과 전체 삭제
        │  └─ setup/                # 실습 환경 설치
        ├─ tools/
        └─ docs/
```

- 전체 저장소 배치
  ```
    devops_tf_k8s/
    L devops_tf_k8s_ci
    L devops_tf_k8s_cd
  ```


# 세팅
## OIDC 처리 (AWS 인증 방식 변경)
- 절차
  - 기존 : pem(엑세스키)
  - 변경 : `OIDC`
    - OIDC(OpenID Connect)는 ⁠OAuth 2.0 프로토콜을 바탕으로 만든 신원 인증 표준
    - 절차 : Git Action에서 ECR에 Push할때 단기 AWS 자격인증 발급받아서 로그인 수행 -> 보안 이슈
    - IAM 계정별 엑세스키(개발 PC는 사용), PEM 파일 (git 사용 x)

- workflow
```
    GitHub Actions
          │
          │ OIDC Token 발급
          ▼
    GitHub OIDC Provider
          │
          │ sts:AssumeRoleWithWebIdentity
          ▼
    GitHub Actions CI IAM Role
          │
          │ ECR Push 권한
          ▼
    WEB ECR / WAS ECR
```

- 수정 및 추가작업
  - infra/ 내 수정및 추가작업
    - terraform.tfvars
  - git 관련 id 조회
    ```
      # github_owner_id, github_ci_repository_id 값 획득
      # gh 명령어 사용
      # 설치
        # 윈도우        
          winget install --id GitHub.cli
        # 맥        
          brew install gh

      # 공통
        # 로그인
        gh auth login
        ---
        GitHub.com
        HTTPS
        Login with a web browser
        Press Enter to open https://github.com/login/device in your browser
        로그인 수행 > continue > 발급퇸 키 8자리 붙여넣기 > continue
        `Au... github` 버튼 클릭 > 설정완료

      # ID 조회
      gh api repos/ucoccto/devops_tf_k8s_ci --jq "{owner_id: .owner.id, repository_id: .id, created_at: .created_at}"
      ---
      {
        "created_at": "2026-08-05T23:51:38Z",
        "owner_id": 173376075,
        "repository_id": 1324570033
      }
    ```

## 전체 인프라 구성 및 최초 web/was 이미지 빌드 -> ECR Push : ci worlflow 진행
- 최초 (인프라구성) / 수정된 인프라 배포
```
./project.sh deploy
./project.bat deploy
```

- ci 셋업 1회 진행
```
./setup-ci.bat ucoccto/devops_tf_k8s_ci 
./setup-ci.sh ucoccto/devops_tf_k8s_ci
```

- 조정
  - ci.yml
    - 5, 12 라인 : 브런치 대상 `main` 수정

- ci 테스트
  - ~/app/web/index.html
    ```
      v 3 => v3
    ```

- git 반영
  - github actions 작동되는 영역 제한 : ci.yml 기록
    ```
      - "apps/**"
      - "infra/**"
      - "scripts/ci/**"
      - ".github/workflows/ci.yml"
    ```
  - add -> commit -> push
