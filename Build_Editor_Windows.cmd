@echo off
setlocal
cd /d "%~dp0"
set "PY=py -3.12"
if /i "%GITHUB_ACTIONS%"=="true" set "PY=python"
set "APP=M9XDT-AmpSuite-v4.8-Preview2"
%PY% -m pip install pyserial==3.5 pillow==13.0.0 pyinstaller==6.11.1
if errorlevel 1 exit /b 1
%PY% -m PyInstaller --clean --noconfirm --onefile --windowed --name "%APP%" --hidden-import PIL.WebPImagePlugin --hidden-import serial.tools.list_ports_windows --add-data "assets;assets" --add-data "firmware_index.json;." spe_firmware_editor.py
if errorlevel 1 exit /b 1
if not exist "dist\%APP%.exe" exit /b 1
for %%F in (README.md RELEASE_NOTES.md LICENSE START_HERE.txt) do (
    copy /y "%%F" "dist\%%F" >nul || exit /b 1
)
xcopy /e /i /y "packaging\windows" "dist" >nul || exit /b 1
xcopy /e /i /y "docs" "dist\docs" >nul || exit /b 1
echo Windows preview and launchers are in dist.
exit /b 0
