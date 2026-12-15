@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PYTHONHASHSEED=0"
".venv-pagina-build\Scripts\python.exe" -B -m PyInstaller --noconfirm --log-level WARN --distpath build/PAG-08/dist --workpath build/PAG-08/work Pagina.spec
if errorlevel 1 exit /b 1
if not exist "build\PAG-08\dist\Pagina.exe" exit /b 2
