@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Falta el entorno .venv. Ejecuta: python -m venv .venv
  echo Luego: .venv\Scripts\pip install -r requirements.txt
  pause
  exit /b 1
)
cd app
"%~dp0.venv\Scripts\python.exe" server.py
