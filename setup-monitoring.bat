@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul

rem ============================================================
rem Prometheus/Grafana(kube-prometheus-stack)를 Helm으로 직접 설치한다.
rem ArgoCD 없이 apply-all.bat과 동일하게 스크립트로 순서를 고정한다.
rem ============================================================

set "ROOT_DIR=%~dp0"
if "%ROOT_DIR:~-1%"=="\" set "ROOT_DIR=%ROOT_DIR:~0,-1%"

call :require_command kubectl
if errorlevel 1 goto :error
call :require_command helm
if errorlevel 1 goto :error

kubectl cluster-info >nul 2>&1
if errorlevel 1 (
  echo [ERROR] kubectl이 클러스터에 연결되어 있지 않습니다. aws eks update-kubeconfig를 먼저 실행하세요.
  goto :error
)

echo.
echo ============================================================
echo [1/4] Helm Repository 등록
echo ============================================================
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
if errorlevel 1 goto :error
helm repo update
if errorlevel 1 goto :error

echo.
echo ============================================================
echo [2/4] monitoring Namespace 생성
echo ============================================================
kubectl create namespace monitoring --dry-run=client -o yaml | kubectl apply -f -
if errorlevel 1 goto :error

echo.
echo ============================================================
echo [3/4] kube-prometheus-stack 설치 (Prometheus/Grafana/Alertmanager)
echo ============================================================
helm upgrade --install kube-prometheus-stack prometheus-community/kube-prometheus-stack ^
  -n monitoring ^
  -f "%ROOT_DIR%\monitoring\kube-prometheus-stack-values.yaml"
if errorlevel 1 goto :error

echo.
echo ============================================================
echo [4/4] ServiceMonitor / PrometheusRule / Grafana Dashboard 적용
echo ============================================================
kubectl apply -k "%ROOT_DIR%\monitoring\resources"
if errorlevel 1 goto :error

echo.
echo [OK] 모니터링 설치 완료
echo      상태 확인 : kubectl get pods -n monitoring
echo      대상 확인 : kubectl get servicemonitor -n monitoring
echo      접속      : grafana-port-forward.bat 실행 후 http://localhost:3000
goto :success

:require_command
where %~1 >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Required command not found: %~1
  exit /b 1
)
exit /b 0

:error
echo.
echo [ERROR] 모니터링 설치 중 오류가 발생했습니다.
exit /b 1

:success
exit /b 0
