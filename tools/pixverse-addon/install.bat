@echo off
rem PixVerse Generate add-on for OpenShot - Windows launcher
setlocal
where py >nul 2>nul && (py -3 "%~dp0install.py" %*) || (python "%~dp0install.py" %*)
echo.
pause
