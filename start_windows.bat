@echo off
chcp 65001 > nul
set PYTHONIOENCODING=utf-8

echo ==============================================
echo        CortexIQ -- Starting all services
echo ==============================================

REM Start backend in new window
echo [1/2] Starting FastAPI backend on :8000 ...
start "CortexIQ Backend" cmd /k "chcp 65001 > nul && set PYTHONIOENCODING=utf-8 && cd /d "%~dp0backend" && .venv\Scripts\python.exe -m uvicorn app.main:app --reload --reload-dir app --port 8000"

REM Wait 3 seconds for backend to boot
timeout /t 3 /nobreak > nul

REM Start frontend in new window
echo [2/2] Starting React frontend on :3000 ...
start "CortexIQ Frontend" cmd /k "cd /d "%~dp0frontend" && npm run dev"

echo.
echo [OK] Both services starting!
echo    Backend:  http://localhost:8000
echo    Frontend: http://localhost:3000
echo    API docs: http://localhost:8000/docs
echo.
pause
