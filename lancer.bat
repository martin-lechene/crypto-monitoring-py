@echo off
cd /d "%~dp0"
python src\crypto_alerts_v2.py
if errorlevel 1 pause
