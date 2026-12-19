@echo off
cd /d "%~dp0"
python -m pip install -r requirements.txt
python -m pip install pyinstaller
pyinstaller --noconfirm --clean --windowed --name PharmaPrintInspector --icon assets\pharmaprint_icon.ico --collect-all customtkinter --add-data "samples;samples" --add-data "assets;assets" app.py
pause
