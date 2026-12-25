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
rem Lan dau: cai them pytest (can Internet)
"%VPY%" -c "import pytest" 2>nul || "%VPY%" -m pip install "pytest>=8"
set "QT_QPA_PLATFORM=offscreen"
echo Chay toan bo bai kiem thu (khoang 3 phut)...
"%VPY%" -m pytest -vv
pause
