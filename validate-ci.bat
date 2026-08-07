@echo off
setlocal EnableExtensions DisableDelayedExpansion

call "%~dp0scripts\ci\windows\validate.bat" %*
exit /b %ERRORLEVEL%
