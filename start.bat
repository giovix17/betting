@echo off
TITLE Sports Betting Value Intelligence Platform
echo ======================================================================
echo    SPORTS BETTING VALUE INTELLIGENCE PLATFORM (SISAL-FIRST ENGINE)
echo ======================================================================
echo.

REM Controllo Python
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERRORE] Python non trovato nel PATH. Installa Python 3.10+ e riprova.
    pause
    exit /b 1
)

REM Controllo Node
node --version >nul 2>&1
if errorlevel 1 (
    echo [ERRORE] Node.js non trovato nel PATH. Installa Node.js 18+ e riprova.
    pause
    exit /b 1
)

echo [1/4] Configurazione Backend Python...
if not exist "backend\venv" (
    echo [INFO] Creazione ambiente virtuale Python (backend\venv)...
    python -m venv backend\venv
)

call backend\venv\Scripts\activate
echo [INFO] Installazione / aggiornamento requisiti backend...
pip install -r backend\requirements.txt --quiet

echo.
echo [2/4] Configurazione Frontend React Vite...
cd frontend
if not exist "node_modules" (
    echo [INFO] Installazione moduli npm frontend...
    call npm install --quiet
)
cd ..

echo.
echo [3/4] Avvio server Backend (FastAPI - Porta 8000)...
start "Backend - FastAPI Engine" cmd /k "backend\venv\Scripts\activate && cd backend && uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload"

echo.
echo [4/4] Avvio server Frontend (Vite - Porta 5173)...
start "Frontend - Vite Dashboard" cmd /k "cd frontend && npm run dev"

echo.
echo [OK] Tutti i servizi sono in avvio!
timeout /t 4 /nobreak >nul
start http://localhost:5173
echo Dashboard aperta nel browser (http://localhost:5173)
