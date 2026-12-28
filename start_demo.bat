@echo off
title HomeCare Voice AI Agent — Interactive Control Center
cd /d "%~dp0"
echo Starting HomeCare Voice AI Agent Control Center...
echo Browser will open at http://127.0.0.1:8000
echo.
.\.venv\Scripts\python.exe app.py
pause
