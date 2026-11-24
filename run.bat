@echo off
echo ========================================================
echo Starting SQAM Quality Lab (LLM vs LAYA)
echo ========================================================
echo.
echo [1/2] Starting FastAPI Backend on http://127.0.0.1:8000 ...
start "SQAM Backend (FastAPI)" cmd /k "cd /d "%~dp0" && python -m uvicorn api.main:app --host 127.0.0.1 --port 8000"

echo [2/2] Starting React Vite Frontend on http://127.0.0.1:5173 ...
start "SQAM Frontend (Vite)" cmd /k "cd /d "%~dp0frontend" && npm run dev -- --host 127.0.0.1 --port 5173"

echo.
echo Both servers are starting in separate windows!
echo Web Application: http://127.0.0.1:5173/
echo API Docs:        http://127.0.0.1:8000/docs
echo.
pause
