@echo off
title Autonomous GTA 6 Shorts Engine
echo ============================================================
echo   AUTONOMOUS GTA 6 SHORTS ENGINE - DAILY AUTOMATION
echo ============================================================
echo.
cd /d "%~dp0"
python daily_autonomous_engine.py --date tomorrow
echo.
echo ============================================================
echo   Daily scheduling run finished. Press any key to exit.
echo ============================================================
pause
