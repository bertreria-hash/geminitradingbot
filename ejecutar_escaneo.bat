@echo off
title Escaneo Bot 1H - Estrategia 1
cd /d "%~dp0"

echo ========================================================
echo   EJECUTANDO ESCANEO DE SENALES 1H
echo ========================================================

if exist "panel\venv\Scripts\python.exe" (
    "panel\venv\Scripts\python.exe" bot_1h.py
) else if exist "venv\Scripts\python.exe" (
    "venv\Scripts\python.exe" bot_1h.py
) else (
    python bot_1h.py
)

pause
