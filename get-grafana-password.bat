@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul

rem Grafana admin 비밀번호를 Secret에서 복호화해 출력한다.
powershell -NoProfile -Command ^
  "$e = kubectl get secret -n monitoring kube-prometheus-stack-grafana -o jsonpath='{.data.admin-password}'; [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($e))"
exit /b %ERRORLEVEL%
