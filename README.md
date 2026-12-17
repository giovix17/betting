# Sports Betting Value Intelligence Platform

Piattaforma di ricerca e analisi quantitativa calcistica, con backend FastAPI e frontend React/Vite. Il progetto è in fase di consolidamento: le funzionalità non ancora collegate a fonti verificabili sono intenzionalmente disabilitate.

> **Avvertenza fondamentale:** questa applicazione non fornisce garanzie di profitto né pronostici verificati. Non utilizzare dati dimostrativi o modelli non calibrati per prendere decisioni di scommessa. Gioca responsabilmente e nel rispetto delle leggi applicabili.

## Stato reale delle funzionalità

| Area | Stato |
|---|---|
| FastAPI / React | Presente |
| Accesso privato | Password + cookie HttpOnly firmato; rate limit login per IP |
| Protezioni HTTP | CORS allowlist, controllo Origin sulle richieste mutative, security headers e no-store API |
| Readiness probe | `/ready` verifica la connessione al database |
| Database SQLAlchemy | Presente; SQLite predefinito e configurabile |
| Poisson indipendente | Baseline matematica disponibile |
| Monte Carlo | Simulazione Poisson riproducibile con seed opzionale |
| Dixon-Coles MLE | Implementato come funzione di fit/predizione; richiede storico verificato e non è ancora collegato allo scanner |
| Ensemble calibrato | Pipeline train/validation/test implementata per ricerca; non collegata a segnali betting e non equivale a redditività dimostrata |
| Feed partite LIVE | Adapter football-data.org v4 pronto; richiede API key |
| Dossier prepartita | football-data.org v4 per fixture, risultati, classifica e forma quando coperti. Formazioni, infortuni e xG non sono disponibili nella pipeline betting attuale e non vengono simulati |
| Quote Sisal LIVE | Adapter odss-api.com pronto; richiede ODDS_API_KEY; snapshot e storico locale |
| Value Scanner | Fail-closed fino a dati reali e probabilità validate |
| Bet Builder | Disabilitato finché non esistono selezioni verificate e correlazioni modellate |
| Backtesting / calibrazione | Holdout cronologico, walk-forward e backtest ensemble calibrato implementati; validazione economica su quote closing e redditività non dimostrata |

## Avvio locale (Windows)

1. Crea un ambiente virtuale nella cartella backend.
2. Installa le dipendenze: pip install -r requirements.txt.
3. Avvia il backend dalla cartella backend: uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload.
4. In un secondo terminale, entra in frontend, esegui npm install e npm run dev.
5. Apri http://localhost:5173.

## Configurazione

Le impostazioni sono caricate tramite Pydantic Settings. Conserva i segreti esclusivamente in variabili d'ambiente e non inserire chiavi API nel repository.

- DATA_MODE=DISABLED (predefinito): nessun dato sintetico e nessuna integrazione live non implementata.
- DATA_MODE=MOCK: abilita dati sintetici esclusivamente per sviluppo/demo. Le risposte sono etichettate come MOCK.
- DATA_MODE=LIVE: usa football-data.org v4 per fixtures e risultati quando FOOTBALL_DATA_API_KEY è configurata. Il provider non fornisce quote, xG, infortuni o formazioni.
- API-Football: integrazione ritirata dalla pipeline e non utilizzata dal backend corrente. `API_FOOTBALL_KEY` è una variabile legacy e non va configurata né considerata prova di copertura. Il dossier utilizza esclusivamente le sezioni restituite da fonti attive e autorizzate.
- PitchAPI: integrazione disabilitata nella pipeline betting in attesa di autorizzazione scritta specifica. Non configurare `PITCHAPI_API_KEY` per aspettarsi formazioni, xG o indisponibili: queste sezioni restano dichiarate come non disponibili.
- ODDS_API_KEY: abilita `/api/odds/board` con osservazioni etichettate Sisal tramite l’aggregatore indipendente odss-api.com. Non è un feed ufficiale Sisal né una connessione diretta al bookmaker. Il piano Free è limitato all’uso interno personale secondo i termini del provider; niente redistribuzione. Il budget applicativo è condiviso e persistente: 14 chiamate/giorno e 450 per mese calendario. Le osservazioni `derived_from` (copiate da altri bookmaker) sono escluse dalle analisi. Il probe supporta `scope=fixtures`, `scope=odds` e `scope=all`: un aggiornamento fixture-only non consuma quota quote; ogni provider ha cooldown separato di 15 minuti.
- GEMINI_API_KEY: non utilizzata dall'applicazione. Gemini è disabilitato intenzionalmente perché non è possibile verificare dal backend se il progetto Google abbia la fatturazione attiva.
- OPENROUTER_API_KEY (opzionale): unico provider AI utilizzato. Sono ammessi esclusivamente `openrouter/free` e modelli con suffisso `:free`; i modelli a pagamento sono bloccati. OpenRouter dichiara il router `openrouter/free` a costo zero, con limiti e disponibilità variabili.
- Policy AI a costo zero: solo OpenRouter `openrouter/free` o modelli `:free`; nessun fallback automatico, nessun modello a pagamento e nessuna chiamata Gemini. AI_DAILY_REQUEST_LIMIT=10 è applicato tramite contatore atomico nel database PostgreSQL, condiviso tra worker e riavvii. L'AI viene chiamata solo su azione esplicita, con cache di 6 ore e contesto massimo 6.000 caratteri.
- DATABASE_URL=sqlite:///./data/betting.sqlite: database locale predefinito. È possibile fornire un URL SQLAlchemy PostgreSQL quando il driver corrispondente è installato.

Per le fixture e i risultati, registrati su [football-data.org](https://www.football-data.org/documentation/quickstart) e configura `FOOTBALL_DATA_API_KEY` nel backend Render con `DATA_MODE=LIVE`. Per le quote, configura `ODDS_API_KEY` solo dopo aver verificato che il piano e i termini di [odss-api.com](https://odss-api.com/en) consentano l'uso previsto. L'aggregatore non è Sisal e non fornisce un feed ufficiale: l'app archivia solo osservazioni Sisal non derivate e verificabili secondo i metadati ricevuti. Il budget applicativo è 14 chiamate/giorno e 450/mese, condiviso tra board e probe. Ogni aggiornamento salva snapshot append-only; lo storico locale inizia dalla prima acquisizione.

## Storico risultati e primo modello

È disponibile un'importazione esplicita di CSV storici nel formato standard football-data.co.uk (colonne `Date`, `HomeTeam`, `AwayTeam`, `FTHG`, `FTAG`; `Div` è opzionale) e di JSON OpenFootball (`matches`, `date`, `team1`, `team2`, `score.ft`). Per l'addestramento del modello è preferibile il dataset OpenFootball `football.json`, dichiarato CC0-1.0 e dedicato al pubblico dominio; l'importatore ignora le partite senza risultato finale. È possibile caricare un CSV/JSON oppure sincronizzare automaticamente l'archivio storico dei cinque campionati principali (Serie A, Premier League, Bundesliga, Liga e Ligue 1) da OpenFootball tramite `/api/historical/import-openfootball-top-five-archive?start_year=2018&end_year=2026`, senza chiavi API. L’importazione limita la concorrenza a otto richieste, importa solo risultati FT, deduplica tramite fingerprint e restituisce per ogni campionato/stagione conteggi e dataset mancanti; non genera risultati sintetici. La fonte viene registrata con hash SHA-256. OpenFootball `football.json` è dichiarato pubblico dominio CC0-1.0; attribuiamo comunque il progetto come fonte. football-data.co.uk dichiara che i propri dati sono destinati a privati e non a prodotti commerciali o di data training che utilizzano bot/scraper/AI: non usare quei dati per addestrare o distribuire un prodotto senza aver chiarito prima i termini con il titolare della fonte. Vedi [termini e note della fonte](https://football-data.co.uk/data.php).

- `POST /api/historical/import?competition=SA&season=2025-2026`: importa CSV compatibili, rifiuta righe malformate e deduplica i match.
- `POST /api/historical/import-openfootball?competition=SA&season=2025-2026`: importa JSON OpenFootball caricato manualmente.
- `POST /api/historical/import-openfootball-serie-a?season=2025-2026`: scarica automaticamente una stagione Serie A dalla fonte fissa [openfootball/football.json](https://github.com/openfootball/football.json), licenza CC0-1.0; registra SHA-256 e ignora le fixture senza risultato FT.
- `POST /api/historical/import-openfootball-serie-a-archive`: importa in un'unica operazione le stagioni 2018/19–2025/26. Per addestramento e backtest aggregati usa `season=all` negli endpoint `/fit`, `/backtest` e `/predict`.
- `GET /api/historical/summary`: restituisce copertura e conteggi per competizione/stagione.
- `POST /api/historical/fit?competition=SA&season=2025-2026`: stima Dixon-Coles sui risultati importati e salva una versione immutabile.
- `GET /api/historical/predict?competition=SA&season=2025-2026&home_team=Inter&away_team=Juventus`: genera probabilità esplorative dal modello salvato.
- `POST /api/historical/backtest?competition=SA&season=2025-2026`: esegue un holdout cronologico e valuta il periodo successivo con log loss, Brier score, accuracy e diagnostica di calibrazione.
- `POST /api/historical/walk-forward?competition=SA&season=all&n_splits=4&initial_train_fraction=0.6`: esegue refit ripetuti su finestre temporali crescenti, con test futuri disgiunti, metriche per fold e aggregate. Vedi [walk-forward validation](docs/walk-forward-validation.md).

**Attenzione:** il fit su tutti i risultati importati è una stima esplorativa in-sample, non una validazione predittiva. Non abilita Value Scanner e non produce raccomandazioni di scommessa. Il backtest cronologico è un primo holdout temporale; la validazione walk-forward ripetuta è ora disponibile, ma non costituisce una prova di redditività. Prima dell'uso operativo servono confronto con quote closing, calibrazione robusta, gestione promozioni/retrocessioni, copertura storica sufficiente e dataset con prezzi bookmaker realmente osservati.

## Principi di affidabilità

- Nessuna quota, formazione, statistica o notizia viene presentata come reale senza fonte e timestamp.
- Nessuna value bet viene emessa senza odds reali, mercato/selezione correttamente mappati e probabilità del modello.
- Le probabilità devono essere valutate out-of-sample con log loss, Brier score e curve di calibrazione prima di essere utilizzate in un confronto di valore.
- Le multiple richiedono un modello della probabilità congiunta; non si assume indipendenza tra selezioni correlate.
- L'assenza di dati sufficienti produce uno stato esplicito di indisponibilità / NO BET, non valori inventati.

## Prossime priorità tecniche

1. Contratti dati e adapter per fonti sportive autorizzate.
2. Storico normalizzato di partite, squadre, quote e timestamp.
3. Stima Dixon-Coles con likelihood, decay temporale e test.
4. Valutazione walk-forward, benchmark competitivi e calibrazione probabilistica.
5. Scanner multi-mercato con gestione margine bookmaker, linee e regole di settlement.
6. Bet builder con dipendenze/correlazioni stimate.
7. Monitoraggio qualità dati, logging, test e deploy.


## Configurazione produzione

Il backend in produzione richiede PostgreSQL persistente (ad esempio Neon); SQLite è previsto solo per sviluppo e test. Render avvia il servizio FastAPI con il Dockerfile presente in backend/. La produzione richiede inoltre autenticazione applicativa: password di accesso e segreto di sessione firmato.

Configurare nei secret del backend Render:

- DATABASE_URL: connection string PostgreSQL persistente con SSL.
- APP_ENV=production.
- APP_LOGIN_PASSWORD: password per accedere all'applicazione.
- SESSION_SECRET: segreto casuale robusto di almeno 32 caratteri.
- FRONTEND_ORIGIN e CORS_ORIGINS: dominio esatto del frontend, mai *.
- FOOTBALL_DATA_API_KEY e ODDS_API_KEY: solo se i rispettivi provider sono stati configurati e i loro termini d'uso lo consentono. Non configurare `API_FOOTBALL_KEY`: l'integrazione è ritirata.

Nel frontend configurare VITE_API_BASE_URL con l'URL pubblico del backend seguito da /api. Le credenziali e le chiavi API non devono mai essere inserite nel bundle frontend o nel repository. CORS non sostituisce l'autenticazione: tutte le API applicative sono protette dalla sessione, mentre /health, /ready e il login restano endpoint pubblici per i rispettivi scopi.


### Free match intelligence coverage

The Match Center reads stored fixtures and, only on explicit request, can acquire upcoming fixtures and results from football-data.org for competitions covered by the configured account. The pre-match dossier uses football-data.org data for fixture context, standings and form when available. API-Football has been retired; PitchAPI is blocked from the betting pipeline pending written authorization. Confirmed lineups, injuries and xG are therefore unavailable unless a separately authorized source is integrated in a future release. Missing sections remain explicitly unavailable. Fixture refreshes and odds refreshes can be requested independently; the fixture-only probe does not consume the odds provider quota. The operations panel distinguishes configured credentials from verified provider reachability.

## Copertura dati e provenienza

Roadmap e criteri di accettazione: [docs/roadmap-verificabile.md](docs/roadmap-verificabile.md).


La diagnostica `GET /api/operations/data-status` espone i conteggi realmente presenti nel database per Serie A, Premier League, Bundesliga, La Liga e Ligue 1: risultati storici per stagione, fixture archiviate e snapshot quote. I campionati non riconosciuti vengono conteggiati separatamente e non assegnati per supposizione. La diagnostica non dimostra che una stagione sia completa: descrive esclusivamente i record osservati. Il registro centralizzato dei provider distingue credenziali configurate, provider verificati, capacità, limiti e integrazioni non implementate. La UI mostra inoltre le fonti dichiarate per i risultati storici. Le fixture persistono il provider e il timestamp restituito dal provider; il fallback di cache conserva questa provenienza ma marca sempre le righe come obsolete.

La normalizzazione dell'identità fixture confronta i timestamp come istanti UTC assoluti; orari con offset differenti ma riferiti allo stesso istante coincidono, mentre kickoff realmente differenti restano distinti. Il collector legacy TheSportsDB non genera più orari, stagioni, xG, confidence score o stati di formazione di default e non è una fonte operativa della pipeline principale.
