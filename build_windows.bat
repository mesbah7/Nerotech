@echo off
rem Builds dist\nerotech and, if Inno Setup 6 is installed, installer_output\Nerotech-Setup-*.exe
rem Usage: build_windows.bat          normal build (no console window, log in ProgramData)
rem        build_windows.bat debug    build with a console window to see errors
cd /d "%~dp0"
if /I "%1"=="debug" set NEROTECH_BUILD_CONSOLE=1

python -m venv .venv-build || goto :fail
call .venv-build\Scripts\activate.bat
python -m pip install --upgrade pip || goto :fail
python -m pip install -r requirements.txt pyinstaller || goto :fail
pyinstaller --noconfirm --clean nerotech.spec || goto :fail

set ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe
if not exist "%ISCC%" set ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe
if exist "%ISCC%" (
  "%ISCC%" installer\nerotech.iss || goto :fail
  echo.
  echo Done: installer_output\
) else (
  echo.
  echo App built in dist\nerotech. Install Inno Setup 6 and run this file again to create the installer.
)
exit /b 0

:fail
echo.
echo BUILD FAILED
exit /b 1
