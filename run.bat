@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Smart Logistics App
rem Lan dau: tao .venv va cai thu vien (can Internet, vai phut). Cac lan sau mo app ngay.
call tools\setup_env.bat
if errorlevel 1 (
    echo Chuan bi moi truong that bai. Xem thong bao o tren.
    pause
    exit /b 1
)
set /p VPY=<tools\venv_python.txt
start "" "%VPY:python.exe=pythonw.exe%" main.py
exit /b 0
