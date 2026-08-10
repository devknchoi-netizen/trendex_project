#!/usr/bin/env bash
set -Eeuo pipefail

# crawler/.env (KRX_ID/KRX_PW) 로 trendx2/krx-secret k8s Secret을 만든다.
# batch(CronJob)의 KRX 자동 크롤링이 이 Secret을 씀.

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${1:-${ROOT_DIR}/../ci/crawler/.env}"
APP_NAMESPACE="${APP_NAMESPACE:-trendx2}"

if [ ! -f "${ENV_FILE}" ]; then
  echo "[ERROR] ${ENV_FILE} 이 없습니다. crawler/.env.example을 복사해서 KRX_ID/KRX_PW를 채워두세요." >&2
  exit 1
fi

for command_name in kubectl; do
  if ! command -v "${command_name}" >/dev/null 2>&1; then
    echo "[ERROR] 필수 명령을 찾을 수 없습니다: ${command_name}" >&2
    exit 1
  fi
done

kubectl create namespace "${APP_NAMESPACE}" \
  --dry-run=client \
  -o yaml | kubectl apply -f -

kubectl create secret generic krx-secret \
  --namespace "${APP_NAMESPACE}" \
  --from-env-file="${ENV_FILE}" \
  --dry-run=client \
  -o yaml | kubectl apply -f -

kubectl label secret krx-secret \
  --namespace "${APP_NAMESPACE}" \
  app.kubernetes.io/part-of=trendx2 \
  --overwrite

echo "[OK] ${APP_NAMESPACE}/krx-secret 생성 완료"
