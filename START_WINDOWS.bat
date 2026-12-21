@echo off
cd /d "%~dp0"
if not exist .env copy .env.example .env
where py >nul 2>nul
if errorlevel 1 (set "PYTHON=python") else (set "PYTHON=py")
%PYTHON% -m pip install -r requirements.txt
if errorlevel 1 goto error
echo.
echo FRAME: open http://127.0.0.1:8000
echo Press Ctrl+C to stop the server.
%PYTHON% -m uvicorn web.server:app --host 127.0.0.1 --port 8000
goto end
:error
echo Installation failed. Check Python and internet connection.
:end
pause
