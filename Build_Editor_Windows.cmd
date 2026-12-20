@echo off
setlocal
cd /d "%~dp0"
py -3 -m pip install pyserial==3.5 "pillow>=11.3,<14" "pyinstaller>=6,<7"
if errorlevel 1 exit /b 1
py -3 -m PyInstaller --noconfirm --onedir --windowed --name M9XDT-SPE-Firmware-Editor-v4.6.3 --add-data "firmware_index.json;." spe_firmware_editor.py
if errorlevel 1 exit /b 1
