@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3 -m venv .venv
  if errorlevel 1 goto missingpython
  ".venv\Scripts\python.exe" -m pip install -r requirements-lock.txt
  if errorlevel 1 goto failed
)

".venv\Scripts\pythonw.exe" Start.pyw
exit /b
:missingpython
echo Installez Python 3.11 ou plus recent depuis python.org, puis relancez ce fichier.
echo Le plus simple reste de telecharger l'archive Windows x64 depuis les Releases.
pause
exit /b 1
:failed
echo L'installation n'a pas abouti. Verifiez votre connexion Internet et reessayez.
pause
exit /b 1
