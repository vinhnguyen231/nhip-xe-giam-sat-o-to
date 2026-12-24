@echo off
cd /d "%~dp0"
where pyw >nul 2>nul
if errorlevel 1 (start "" /min py nhip_xe.py) else (start "" pyw nhip_xe.py)
