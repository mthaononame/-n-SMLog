@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem Dong goi thanh thu muc chay doc lap dist\SmartLogisticsApp (co SmartLogisticsApp.exe), khong can cai Python tren may dich.
call tools\setup_env.bat
if errorlevel 1 (
    pause
    exit /b 1
)
set /p VPY=<tools\venv_python.txt
"%VPY%" -m pip install pyinstaller
"%VPY%" -m PyInstaller --noconfirm --clean --windowed --name SmartLogisticsApp --icon assets\app.ico --collect-all pyvrp --paths smartlog\vendor --hidden-import validate_data --hidden-import travel_lookup --hidden-import travel_common --hidden-import build_travel_matrix --hidden-import kiem_tra_ket_qua --collect-all ortools --collect-data folium --collect-data branca --collect-data xyzservices main.py
if errorlevel 1 (
    echo Dong goi that bai.
    pause
    exit /b 1
)
"%VPY%" tools\complete_windows_bundle.py
if errorlevel 1 exit /b 1
xcopy /e /i /y data "dist\SmartLogisticsApp\data" >nul
xcopy /e /i /y assets "dist\SmartLogisticsApp\assets" >nul
xcopy /e /i /y docs "dist\SmartLogisticsApp\docs" >nul
copy /y README.md "dist\SmartLogisticsApp\" >nul
echo.
echo Xong: dist\SmartLogisticsApp\SmartLogisticsApp.exe
echo Co the nen ca thu muc dist\SmartLogisticsApp de gui sang may khac.
pause
