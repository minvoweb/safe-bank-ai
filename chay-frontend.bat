@echo off
chcp 65001 >nul
cd /d "%~dp0frontend"
if not exist node_modules ( call npm install ) else ( call npm install --no-audit --no-fund >nul )
call npm run dev
pause
