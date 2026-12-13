@echo off
cd /d "%~dp0"
if exist .venv\Scripts\python.exe goto install
py -3.12 -m venv .venv
if errorlevel 1 python -m venv .venv
if not exist .venv\Scripts\python.exe goto failed
:install
if exist .venv\contextmail-ready goto run
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto failed
echo ready>.venv\contextmail-ready
:run
.venv\Scripts\python.exe -m streamlit run app.py
if errorlevel 1 goto failed
exit /b
:failed
echo Please check the error above. See README.md for manual setup with Python 3.12.
pause
exit /b 1
