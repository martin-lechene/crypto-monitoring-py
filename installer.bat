@echo off
echo ================================================
echo    Installation - Crypto Alerts v2
echo ================================================
echo.

:: Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERREUR] Python n'est pas installe ou pas dans le PATH.
    echo Telecharge Python depuis https://www.python.org/downloads/
    echo IMPORTANT: Coche "Add Python to PATH" lors de l'installation.
    pause
    exit /b 1
)

echo [OK] Python detecte.
echo.

:: Install dependencies
echo Installation des dependances...
pip install requests plyer matplotlib Pillow
echo.

if errorlevel 1 (
    echo [ERREUR] Probleme lors de l'installation des dependances.
    pause
    exit /b 1
)

echo ================================================
echo    Installation terminee !
echo ================================================
echo.
echo Pour lancer : double-cliquez sur "lancer.bat"
echo.
pause
