@echo off
title HVAC Draw and Review
cd /d "%~dp0"
echo Checking the drawing libraries (quick after the first time)...
python -m pip install -r requirements.txt --quiet
echo.
python server.py
if errorlevel 1 pause
