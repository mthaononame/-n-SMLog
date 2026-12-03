@echo off
rem Tim Python phu hop (uu tien Miniconda/Anaconda, bo qua ban "python" gia cua Microsoft Store) roi chuan bi .venv
cd /d "%~dp0\.."
set "PYTHONIOENCODING=utf-8"
set "PYTHONUNBUFFERED=1"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" tools\setup_env.py
    exit /b %errorlevel%
)
set "PYEXE="
if exist "%USERPROFILE%\miniconda3\python.exe" set "PYEXE=%USERPROFILE%\miniconda3\python.exe"
if not defined PYEXE if exist "%USERPROFILE%\anaconda3\python.exe" set "PYEXE=%USERPROFILE%\anaconda3\python.exe"
if not defined PYEXE for /f "delims=" %%p in ('where python 2^>nul ^| findstr /v /i "WindowsApps"') do if not defined PYEXE set "PYEXE=%%p"
if not defined PYEXE (
    echo Khong tim thay Python. Hay cai Python 3.10 - 3.13 tu https://www.python.org va tick "Add python.exe to PATH".
    exit /b 1
)
echo Dung Python: %PYEXE%
"%PYEXE%" --version
"%PYEXE%" tools\setup_env.py
exit /b %errorlevel%
