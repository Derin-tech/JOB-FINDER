@echo off
cd /d "%~dp0"
python -m pip install -q -r requirements.txt -r requirements-app.txt
python app.py
pause
