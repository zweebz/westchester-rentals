@echo off
cd /d C:\dev\Apt_Hunt
start "" cmd /c "timeout /t 3 /nobreak >nul & start chrome http://localhost:3000/"
npm run dev
