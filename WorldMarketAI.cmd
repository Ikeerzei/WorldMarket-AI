@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo Falta la instalacion del bot. Sigue los pasos del archivo README.md.
  pause
  exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" -m app.ventana
