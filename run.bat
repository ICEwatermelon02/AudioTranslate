@echo off
cd /d %~dp0
set "PY=C:\Users\99584\.workbuddy\binaries\python\versions\3.13.12\python.exe"
if not exist "%PY%" (
    echo [ERROR] Python not found: %PY%
    echo Edit PY in this file to point at a Python with dependencies installed.
    pause
    exit /b 1
)

rem --- dependency self-check: install only when something is missing ---
"%PY%" -c "import PySide6, pyaudiowpatch, numpy, dashscope, openai, keyboard" >nul 2>&1
if errorlevel 1 (
    echo [INFO] Dependencies missing or Python env was reset. Installing...
    "%PY%" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] pip install failed. Check your network and run manually:
        echo         "%PY%" -m pip install -r requirements.txt
        pause
        exit /b 1
    )
)

"%PY%" -m audio_translate.main
if errorlevel 1 pause
