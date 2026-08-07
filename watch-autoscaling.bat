@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul

rem trendex namespace의 HPA/Pod/Node 상태를 2초마다 반복 조회한다.
if not defined APP_NAMESPACE set "APP_NAMESPACE=trendex"

:loop
cls
echo === %DATE% %TIME% — namespace: %APP_NAMESPACE% ===
echo.
echo --- HPA ---
kubectl get hpa -n %APP_NAMESPACE%
echo.
echo --- Pods ---
kubectl get pods -n %APP_NAMESPACE% -o wide
echo.
echo --- Pod CPU/Memory ---
kubectl top pods -n %APP_NAMESPACE%
echo.
echo --- Nodes ---
kubectl get nodes
timeout /t 2 /nobreak >nul
goto :loop
