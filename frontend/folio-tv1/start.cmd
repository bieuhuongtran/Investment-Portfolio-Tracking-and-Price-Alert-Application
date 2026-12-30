@echo off
setlocal
cd /d "%~dp0"
if exist "%USERPROFILE%\.aws\learner-lab.ini" set "AWS_SHARED_CREDENTIALS_FILE=%USERPROFILE%\.aws\learner-lab.ini"
if exist "%USERPROFILE%\Investment-Portfolio-Tracking-and-Price-Alert-Application\.venv\Scripts\python.exe" (
 "%USERPROFILE%\Investment-Portfolio-Tracking-and-Price-Alert-Application\.venv\Scripts\python.exe" server.py
 goto end
)
py -3.12 -V >nul 2>&1
if not errorlevel 1 (
 py -3.12 server.py
 goto end
)
python server.py
:end
pause
