@echo off
cd /d "%~dp0"

echo %cd% | findstr "&" >nul
if not errorlevel 1 (
    echo.
    echo FAILED: this folder's path contains an "&" character:
    echo   %cd%
    echo Python's venv activate.bat cannot handle "&" in a path - it will
    echo silently fail to activate, and everything after it will quietly
    echo run against your GLOBAL Python install instead of the venv,
    echo producing confusing build errors that look unrelated to this.
    echo Rename this folder to remove the "&" ^(and ideally spaces too^),
    echo then re-run setup.bat from the new location.
    pause
    exit /b 1
)

if exist venv (
    echo Removing old venv - it was built with an incompatible Python version...
    rmdir /s /q venv
    if exist venv (
        echo.
        echo FAILED: could not fully delete the old venv folder.
        echo This usually means a file inside it is still locked by another
        echo open terminal window that has this venv activated.
        echo Close ALL terminal / cmd windows for this project, then
        echo re-open one fresh window and run setup.bat again.
        pause
        exit /b 1
    )
)

echo Creating venv with Python 3.12...
py -3.12 -m venv venv
if errorlevel 1 (
    echo.
    echo FAILED: Python 3.12 was not found via the py launcher.
    echo Install it from https://www.python.org/downloads/release/python-3120/
    echo making sure "Add to PATH" and "py launcher" are checked, then re-run this script.
    pause
    exit /b 1
)

echo.
echo Confirming which Python this venv actually uses:
venv\Scripts\python.exe --version
echo ^(the line above MUST say Python 3.12.x - if it says 3.14, stop and tell Claude^)
echo.

call venv\Scripts\activate.bat

echo Confirming activation actually worked:
where pip
echo ^(the path above MUST be inside this project's venv folder - if it
echo points at C:\PythonXXX instead, activation silently failed^)
echo.

pip install --upgrade pip
pip install -r requirements.txt
if errorlevel 1 (
    echo.
    echo FAILED: pip install did not complete successfully. See the errors above.
    echo Setup did NOT finish - do not proceed to start_server.bat yet.
    pause
    exit /b 1
)

echo.
echo Setup complete.
pause
