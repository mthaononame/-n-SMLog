@echo off
chcp 65001 >nul
rem Chay co cua so dong lenh de xem thong bao loi (dung khi run.bat khong mo duoc ung dung)
cd /d "%~dp0"
call tools\setup_env.bat
if errorlevel 1 (
    echo Chuan bi moi truong that bai. Xem thong bao o tren.
    pause
    exit /b 1
)
set /p VPY=<tools\venv_python.txt
"%VPY%" main.py
pause
