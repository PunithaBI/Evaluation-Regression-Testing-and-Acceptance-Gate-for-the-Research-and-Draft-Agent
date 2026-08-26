@echo off
cd /d "%~dp0"
call venv\Scripts\activate.bat
uvicorn app.main:app --reload --port 8002
echo.
echo Server stopped or failed to start. See the output above.
pause
