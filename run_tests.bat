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
"%VPY%" -m unittest discover -s tests -p "test_*.py" -v
pause
