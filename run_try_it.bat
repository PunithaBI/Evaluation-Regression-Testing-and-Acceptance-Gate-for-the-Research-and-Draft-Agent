@echo off
cd /d "%~dp0"
call venv\Scripts\activate.bat
python try_it.py
pause
