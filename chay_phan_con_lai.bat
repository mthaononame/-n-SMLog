@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem Hoan tat cac viec con lai can Internet (bao cao Bang 7.1): xac minh toa do (TV1), duong thuc OSRM (TV4, TV5),
rem chay lai TC01-TC10 tren bo giai tich hop (TV5). Ket qua ghi trong data\kiem_thu\...
call tools\setup_env.bat
if errorlevel 1 (
    pause
    exit /b 1
)
set /p VPY=<tools\venv_python.txt
echo.
echo [1/3] Xac minh toa do D01-D28 tren OpenStreetMap (can Internet, khoang 1-2 phut)...
"%VPY%" tools\xac_minh_toa_do.py
echo.
echo [2/3] Thuc nghiem tren duong thuc OSRM cho bo goc va S01-S05 (can Internet, khoang 8 phut)...
"%VPY%" tools\chay_duong_thuc.py
echo.
echo [3/3] Chay lai TC01-TC10 tren bo giai tich hop (khoang 1 phut)...
"%VPY%" tools\chay_lai_tc.py
echo.
echo Xong. Ket qua:
echo   data\kiem_thu\xac_minh_toa_do\xac_minh_toa_do.csv
echo   data\kiem_thu\duong_thuc\ket_qua_duong_thuc.csv
echo   data\kiem_thu\tc\ket_qua_tc.csv
pause
