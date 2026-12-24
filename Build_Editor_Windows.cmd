@echo off
setlocal
cd /d "%~dp0"
py -3.12 -m pip install pyserial==3.5 pillow==13.0.0 pyinstaller==6.11.1
if errorlevel 1 exit /b 1
py -3.12 -m PyInstaller --noconfirm --onefile --windowed --name M9XDT-AmpSuite-v5.0-Alpha1 --hidden-import PIL.WebPImagePlugin --add-data "assets;assets" --add-data "firmware_index.json;." spe_firmware_editor.py
if errorlevel 1 exit /b 1

