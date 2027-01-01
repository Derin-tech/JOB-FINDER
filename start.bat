@echo off
cd /d "%~dp0"
python -m pip install -q -r requirements.txt -r requirements-app.txt
rem Lets the website's "Tailor my resume" button start this app. To undo: reg delete HKCU\Software\Classes\jobradar /f
set "PY="
for /f "delims=" %%p in ('where python') do if not defined PY set "PY=%%p"
reg add HKCU\Software\Classes\jobradar /ve /d "URL:Job Finder" /f >nul
reg add HKCU\Software\Classes\jobradar /v "URL Protocol" /d "" /f >nul
reg add HKCU\Software\Classes\jobradar\shell\open\command /ve /d "\"%PY%\" \"%~dp0app.py\" --open \"%%1\"" /f >nul
python app.py
pause
