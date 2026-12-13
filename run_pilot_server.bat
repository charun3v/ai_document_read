@echo off
title AI-CDIS Local Pilot Server (Port 8001)
echo ========================================================
echo   Starting AI Clinical Document Intelligence Service
echo   Local Address: http://127.0.0.1:8001/
echo   Settings:      config.settings.local_pilot (SQLite + Eager)
echo ========================================================
echo.
set AICDIS_OLLAMA_NUM_GPU=0
".venv\Scripts\python.exe" manage.py runserver 127.0.0.1:8001 --settings=config.settings.local_pilot
pause
