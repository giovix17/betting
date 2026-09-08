# Sports Betting Value Intelligence Platform
### Sisal-First • Local Execution • 50,000 Monte Carlo Iterations • Dixon-Coles • Multi-Market

Piattaforma locale ad alta efficienza per l'analisi quantitativa, il pricing mediante Fair Odds, il calcolo dell'Expected Value (EV) e la formulazione di ticket e value bet.

---

## 🚀 Avvio Rapido in 1 Click (Windows)
Fai doppio clic su **`start.bat`**:
1. Crea automaticamente il virtual environment in `backend/venv`
2. Installa le librerie scientifiche e API (`fastapi`, `numpy`, `scipy`, `pandas`)
3. Installa i pacchetti Node (`npm install`)
4. Avvia FastAPI (porta 8000) e Vite React (porta 5173)
5. Apre in automatico il browser su `http://localhost:5173`

---

## 🛠️ Avvio Manuale da Riga di Comando (CMD)

### 1. Backend
```cmd
cd backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 2. Frontend
In un secondo terminale:
```cmd
cd frontend
npm install
npm run dev
```

Apri: `http://localhost:5173`

---

## 📊 Architettura di Calcolo
- **Dixon-Coles & Poisson**: Correzione stocastica per basse marcature (0-0, 1-0, 0-1, 1-1).
- **Monte Carlo Engine**: 50.000 iterazioni vettorizzate in NumPy per derivare congiuntamente 1X2, Over/Under, BTTS e Corner.
- **Sensitivity & Robustness**: Verifica della tenuta del valore con stress-test probabilità a -5% e -3%.
- **Anti-Hallucination & Non-Forcing**: Riconoscimento esplicito del `NO BET` quando la quota non presenta edge reale contro il bookmaker.
