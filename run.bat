@echo off
cd /d "%~dp0"
set "HF_HOME=%~dp0hf_cache"
set "PYTHONUTF8=1"
echo ===== Chapter 2 assistant: GigaChat + RAG =====

if exist ".venv\Scripts\python.exe" goto have_venv

set "PYCMD="
py -3.12 --version >nul 2>&1
if not errorlevel 1 set "PYCMD=py -3.12"
if defined PYCMD goto make_venv
py -3.11 --version >nul 2>&1
if not errorlevel 1 set "PYCMD=py -3.11"
if defined PYCMD goto make_venv

echo.
echo Python 3.12 or 3.11 was NOT found.
echo Install Python 3.12 from python.org/downloads - Windows installer 64-bit.
echo Tick the box Add python.exe to PATH, then run this file again.
echo Newer versions like 3.14 do not work: libraries have no builds for them yet.
pause
exit /b 1

:make_venv
echo Creating virtual environment with %PYCMD% ...
%PYCMD% -m venv .venv
if errorlevel 1 goto fail_venv

:have_venv
set "PY=.venv\Scripts\python.exe"

if exist ".venv\deps_ok.txt" goto deps_done
echo Installing libraries. First time takes 5-10 minutes...
"%PY%" -m pip install --upgrade pip
"%PY%" -m pip install -r requirements.txt
if errorlevel 1 goto fail_pip
echo ok> ".venv\deps_ok.txt"

:deps_done
if exist ".env" goto have_env
copy ".env.example" ".env" >nul
echo.
echo Notepad will open the .env file now.
echo Paste your key after GIGACHAT_AUTH_KEY= then save and close Notepad.
echo After that run this file again.
notepad ".env"
pause
exit /b 0

:have_env
"%PY%" setup_cert.py

if exist "db" goto have_db
echo Indexing chapter 2. First run downloads the embedding model, about 2 GB...
"%PY%" ingest.py
if errorlevel 1 goto fail_ingest

:have_db
echo Starting server. Browser opens in about 20 seconds. Press Ctrl+C to stop.
start "" cmd /c "timeout /t 20 >nul & start http://127.0.0.1:8000"
"%PY%" -m uvicorn server:app --host 127.0.0.1 --port 8000
pause
exit /b 0

:fail_venv
echo.
echo Could not create the virtual environment. Copy the error text above and send it to Claude.
pause
exit /b 1

:fail_pip
echo.
echo Library installation failed. Copy the error text above and send it to Claude.
pause
exit /b 1

:fail_ingest
echo.
echo Indexing failed. Copy the error text above and send it to Claude.
pause
exit /b 1
