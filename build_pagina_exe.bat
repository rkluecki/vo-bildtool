@echo off
cd /d "%~dp0"

echo =========================
echo Baue Pagina.exe ...
echo =========================
echo.

echo Alte Build-Dateien entfernen...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist

echo.
echo Virtuelle Umgebung aktivieren...
call .venv\Scripts\activate.bat

echo.
echo PyInstaller-Build starten...
python -m PyInstaller Pagina.spec

echo.
if exist dist\Pagina.exe (
    echo =========================
    echo Fertig.
    echo Neue EXE:
    echo %~dp0dist\Pagina.exe
    echo =========================
) else (
    echo =========================
    echo FEHLER: Pagina.exe wurde nicht erstellt.
    echo Bitte Meldungen oben pruefen.
    echo =========================
)

echo.
pause