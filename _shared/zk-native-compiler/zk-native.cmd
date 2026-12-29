@echo off
setlocal
set "PYTHONUTF8=1"
set "PYTHONPATH=%~dp0"
"%~dp0..\.venv\Scripts\python.exe" -B -m zk_native.cli %*
exit /b %errorlevel%
