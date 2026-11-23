@echo off
rem One-command start on Windows: sets up Python packages on first run, then serves http://127.0.0.1:8000
cd /d "%~dp0"
if "%PORT%"=="" set PORT=8000
if not exist .venv\Scripts\python.exe (
  echo First run: setting up Python packages ^(about a minute^)...
  py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" || (echo Python 3.10 or newer is needed: https://www.python.org/downloads/ & exit /b 1)
  py -3 -m venv .venv || exit /b 1
  .venv\Scripts\python -m pip install -q --upgrade pip
  .venv\Scripts\pip install -q -r requirements.txt || exit /b 1
)
if not exist frontend\dist\index.html (
  echo Building the web app ^(needs Node.js 18+^)...
  pushd frontend & call npm install --no-audit --no-fund & call npm run build & popd
)
echo Donation Reconciliation Assistant -^> http://127.0.0.1:%PORT%
.venv\Scripts\uvicorn backend.app.main:app --host 127.0.0.1 --port %PORT%
