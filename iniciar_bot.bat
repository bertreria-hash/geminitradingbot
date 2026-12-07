@echo off
title GEMINITRADINGBOT - Sistema Cuantitativo 1H (PM100/PM200/RSI)
cd /d "%~dp0"

echo ========================================================
echo   GEMINITRADINGBOT - ESTRATEGIAS CUANTITATIVAS 1H
echo ========================================================
echo Liberando puerto 8001 si estuviera ocupado...
powershell -NoProfile -Command "Get-NetTCPConnection -LocalPort 8001 -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }" >nul 2>&1

echo Iniciando servidor y panel local en http://127.0.0.1:8001 ...

if exist "panel\venv\Scripts\python.exe" (
    "panel\venv\Scripts\python.exe" panel\run.py
) else if exist "venv\Scripts\python.exe" (
    "venv\Scripts\python.exe" panel\run.py
) else if exist "..\tradingbot\panel\venv\Scripts\python.exe" (
    "..\tradingbot\panel\venv\Scripts\python.exe" panel\run.py
) else (
    python panel\run.py
)

pause
