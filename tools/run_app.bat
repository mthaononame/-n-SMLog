@echo off
rem Chuan bi moi truong (neu can) roi mo Smart Logistics App
cd /d "%~dp0\.."
call tools\setup_env.bat
if errorlevel 1 exit /b 1
set /p VPY=<tools\venv_python.txt
echo Mo ung dung bang: %VPY%
"%VPY%" main.py
