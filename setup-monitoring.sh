#!/usr/bin/env bash
# Prometheus/Grafana(kube-prometheus-stack)를 Helm으로 직접 설치한다.
# ArgoCD 없이 apply-all.sh와 동일하게 스크립트로 순서를 고정한다.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

required_commands=(kubectl helm)
for command_name in "${required_commands[@]}"; do
  if ! command -v "${command_name}" >/dev/null 2>&1; then
    echo "[ERROR] 필수 명령을 찾을 수 없습니다: ${command_name}" >&2
    exit 1
  fi
done

if ! kubectl cluster-info >/dev/null 2>&1; then
  echo "[ERROR] kubectl이 클러스터에 연결되어 있지 않습니다. aws eks update-kubeconfig를 먼저 실행하세요." >&2
  exit 1
fi

echo "[1/4] Helm Repository 등록"
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update

echo "[2/4] monitoring Namespace 생성"
kubectl create namespace monitoring --dry-run=client -o yaml | kubectl apply -f -

echo "[3/4] kube-prometheus-stack 설치 (Prometheus/Grafana/Alertmanager)"
helm upgrade --install kube-prometheus-stack prometheus-community/kube-prometheus-stack \
  -n monitoring \
  -f "${ROOT_DIR}/monitoring/kube-prometheus-stack-values.yaml"

echo "[4/4] ServiceMonitor / PrometheusRule / Grafana Dashboard 적용"
kubectl apply -k "${ROOT_DIR}/monitoring/resources"

echo
echo "[OK] 모니터링 설치 완료"
echo "     상태 확인 : kubectl get pods -n monitoring"
echo "     대상 확인 : kubectl get servicemonitor -n monitoring"
echo "     접속      : ./grafana-port-forward.sh 실행 후 http://localhost:3000"
