@echo off
REM Construye Productividad.exe y el instalador Productividad-Setup.exe
REM Requisitos: Python 3.10+ (python.org, marcar "Add to PATH") e Inno Setup 6.
setlocal
cd /d "%~dp0"

if not exist .venv (
    python -m venv .venv || goto :error
)
call .venv\Scripts\activate.bat || goto :error
python -m pip install --upgrade pip >nul
pip install -r requirements.txt || goto :error

python make_icon.py || goto :error

pyinstaller --noconfirm --clean --windowed ^
    --name Productividad ^
    --icon icono.ico ^
    --hidden-import pystray._win32 ^
    --hidden-import pynput.keyboard._win32 ^
    --hidden-import pynput.mouse._win32 ^
    productividad_win.py || goto :error

set "ISCC="
where iscc >nul 2>nul && set "ISCC=iscc"
if not defined ISCC if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%LocalAppData%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LocalAppData%\Programs\Inno Setup 6\ISCC.exe"

if not defined ISCC (
    echo.
    echo [!] No encontre Inno Setup. La app ya esta en dist\Productividad\Productividad.exe
    echo     Instala Inno Setup 6 desde https://jrsoftware.org/isdl.php y vuelve a ejecutar.
    goto :end
)

"%ISCC%" installer.iss || goto :error
echo.
echo ==> Instalador listo en: %cd%\Output\
goto :end

:error
echo.
echo [X] Hubo un error. Revisa los mensajes de arriba.
exit /b 1

:end
endlocal
