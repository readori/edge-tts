@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo ============================================================
echo  Readori TTS Voice Catalog - Windows One Click v1
echo ============================================================
echo.
where powershell.exe >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Windows PowerShell not found.
  pause
  exit /b 1
)
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0Readori-TTS-OneClick.ps1"
set RC=%ERRORLEVEL%
echo.
if not "%RC%"=="0" echo [WARN] Tool exited with code %RC%.
pause
exit /b %RC%
