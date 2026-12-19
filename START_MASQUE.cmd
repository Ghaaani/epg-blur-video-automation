@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3.12 -m venv .venv || goto fail
)
set "PY=.venv\Scripts\python.exe"
"%PY%" -c "import av, numpy, tesserocr, cv2, PIL" >nul 2>&1
if errorlevel 1 "%PY%" -m pip install --only-binary=:all: -r requirements.txt || goto fail
"%PY%" setup_models.py || goto fail
"%PY%" -B app\studio.py || goto fail
exit /b 0
:fail
echo Verifiez Python 3.12 x64, la connexion initiale et les fichiers extraits.
pause
exit /b 1
