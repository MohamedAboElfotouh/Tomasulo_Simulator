@echo off
REM Launch the femTomas educational GUI (needs Python 3.10+ with tkinter, included in the standard Windows installer)
cd /d "%~dp0"
python gui_app.py
if errorlevel 1 pause
