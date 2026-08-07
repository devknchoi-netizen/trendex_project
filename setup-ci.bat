@echo off
setlocal EnableExtensions DisableDelayedExpansion

call "%~dp0scripts\ci\windows\setup-all.bat" %*
exit /b %ERRORLEVEL%
