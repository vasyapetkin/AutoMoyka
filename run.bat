@echo off
chcp 65001 >nul
cd /d "%~dp0"
python carwash.py
if errorlevel 1 pause
