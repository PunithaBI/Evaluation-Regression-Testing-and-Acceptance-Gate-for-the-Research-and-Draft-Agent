@echo off
cd /d "%~dp0"
call venv\Scripts\activate.bat
if not exist results mkdir results
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyy-MM-dd_HHmmss"') do set TIMESTAMP=%%i
set OUTFILE=results\tests_%TIMESTAMP%.txt
echo Running lint... > "%OUTFILE%"
ruff check app\ tests\ >> "%OUTFILE%" 2>&1
echo. >> "%OUTFILE%"
pytest tests\ -v --cov=app --cov-report=term-missing >> "%OUTFILE%" 2>&1
type "%OUTFILE%"
echo Results saved to: %OUTFILE%
pause
