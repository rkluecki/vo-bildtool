@echo off
cd /d "%~dp0" || exit /b 1
".venv-pagina-build\Scripts\python.exe" -B -m pag04.app
