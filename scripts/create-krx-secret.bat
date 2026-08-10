@echo off
setlocal EnableExtensions DisableDelayedExpansion

set "ROOT_DIR=%~dp0.."
for %%I in ("%ROOT_DIR%") do set "ROOT_DIR=%%~fI"

if "%~1"=="" (
  set "ENV_FILE=%ROOT_DIR%\..\ci\crawler\.env"
) else (
  set "ENV_FILE=%~1"
)
for %%I in ("%ENV_FILE%") do set "ENV_FILE=%%~fI"
if not defined APP_NAMESPACE set "APP_NAMESPACE=trendx2"

if not exist "%ENV_FILE%" (
  echo [ERROR] %ENV_FILE% 이 없습니다. crawler\.env.example을 복사해서 KRX_ID/KRX_PW를 채워두세요.
  exit /b 1
)

kubectl create namespace "%APP_NAMESPACE%" --dry-run=client -o yaml | kubectl apply -f -
if errorlevel 1 goto :error

kubectl create secret generic krx-secret ^
  --namespace "%APP_NAMESPACE%" ^
  --from-env-file="%ENV_FILE%" ^
  --dry-run=client ^
  -o yaml | kubectl apply -f -
if errorlevel 1 goto :error

kubectl label secret krx-secret ^
  --namespace "%APP_NAMESPACE%" ^
  app.kubernetes.io/part-of=trendx2 ^
  --overwrite
if errorlevel 1 goto :error

echo [OK] %APP_NAMESPACE%/krx-secret 생성 완료
exit /b 0

:error
set "EXIT_CODE=%ERRORLEVEL%"
if "%EXIT_CODE%"=="0" set "EXIT_CODE=1"
echo [ERROR] KRX Secret 생성 중 오류가 발생했습니다.
exit /b %EXIT_CODE%
