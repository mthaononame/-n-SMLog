@echo off
chcp 65001 >nul
cd /d "%~dp0"
call tools\setup_env.bat
if errorlevel 1 (
    echo Chuan bi moi truong that bai. Xem thong bao o tren.
    pause
    exit /b 1
)
set /p VPY=<tools\venv_python.txt
echo Sinh lai va chay bo kiem thu mo rong (khoang 20 phut)...
"%VPY%" tools\kiem_thu_mo_rong.py %*
pause
