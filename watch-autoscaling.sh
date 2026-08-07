#!/usr/bin/env bash
# trendex namespace의 HPA/Pod/Node 상태를 2초마다 반복 조회한다.
set -euo pipefail

NAMESPACE="${APP_NAMESPACE:-trendex}"

while true; do
  clear
  echo "=== $(date '+%Y-%m-%d %H:%M:%S') — namespace: ${NAMESPACE} ==="
  echo
  echo "--- HPA ---"
  kubectl get hpa -n "${NAMESPACE}"
  echo
  echo "--- Pods ---"
  kubectl get pods -n "${NAMESPACE}" -o wide
  echo
  echo "--- Pod CPU/Memory ---"
  kubectl top pods -n "${NAMESPACE}"
  echo
  echo "--- Nodes ---"
  kubectl get nodes
  sleep 2
done
