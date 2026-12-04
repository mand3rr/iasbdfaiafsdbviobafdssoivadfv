@echo off
cd /d "%~dp0"
echo Starting Steam auth UI + proxy on http://localhost:8081
start "steam-auth" cmd /c "cd steam-auth && python server.py"
timeout /t 1 >nul
echo Starting panel on http://localhost:8080
start "panel" cmd /c "cd panel && python -m http.server 8080"
timeout /t 1 >nul
echo Starting login backend on http://localhost:8082
start "backend" cmd /k "cd backend && pip install -q -r requirements.txt && python backend.py || pause"
echo.
echo panel: http://localhost:8080
echo steam form: http://localhost:8081
echo backend: http://localhost:8082/login
echo.
echo Close the cmd windows to stop.
pause
