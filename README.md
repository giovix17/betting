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
| Dossier prepartita | API-Football v3 per statistiche/infortuni quando coperti; PitchAPI per formazioni, xG da tiri e contesto stagionale quando coperti; fallback football-data.org. Le fonti sono indipendenti e dichiarate per sezione |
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
- API_FOOTBALL_KEY: abilita il dossier prepartita `/api/dossier/{match_id}`. Il client richiede una corrispondenza esatta delle squadre e dell’evento prima di associare i dati; non inventa formazioni, indisponibili o statistiche mancanti. La raccolta è solo su richiesta, cache di 6 ore e budget prudenziale persistente di 70 chiamate API-Football per data UTC e per istanza applicativa: ogni dossier completo riserva 9 chiamate, quindi il limite operativo è di 7 dossier completi al giorno. Il contatore è salvato nel database e non si azzera ai riavvii del servizio. Il piano gratuito API-Football dichiara 100 richieste/giorno: la quota effettiva e la copertura vanno verificate nel dashboard del provider.
- PITCHAPI_API_KEY: abilita formazioni previste/confermate, xG da tiri e risultati della competizione nel dossier, quando coperti. Le richieste sono on-demand, con 15 chiamate riservate per dossier e tetto applicativo persistente di 3.000 chiamate/giorno. I termini PitchAPI consentono un ampio uso degli output API, anche commerciale e con redistribuzione, ma non concedono diritti esclusivi sui dati di terze parti. Verifica i diritti applicabili sui dati delle competizioni prima di qualsiasi distribuzione pubblica o commerciale.
- ODDS_API_KEY: abilita /api/odds/board con quote Sisal IT tramite l’aggregatore indipendente odss-api.com. Il provider non è affiliato a Sisal; il piano Free consente 500 richieste per finestra di 30 giorni per uso interno personale. L'app applica un budget condiviso e persistente di 14 chiamate/giorno e 450 per mese calendario tra board e probe; le quote derived_from (copiate da altri bookmaker) sono escluse da tutte le analisi Sisal. Nessuna redistribuzione a terzi.
- GEMINI_API_KEY: non utilizzata dall'applicazione. Gemini è disabilitato intenzionalmente perché non è possibile verificare dal backend se il progetto Google abbia la fatturazione attiva.
- OPENROUTER_API_KEY (opzionale): unico provider AI utilizzato. Sono ammessi esclusivamente `openrouter/free` e modelli con suffisso `:free`; i modelli a pagamento sono bloccati. OpenRouter dichiara il router `openrouter/free` a costo zero, con limiti e disponibilità variabili.
- Policy AI a costo zero: solo OpenRouter `openrouter/free` o modelli `:free`; nessun fallback automatico, nessun modello a pagamento e nessuna chiamata Gemini. AI_DAILY_REQUEST_LIMIT=10 è applicato tramite contatore atomico nel database PostgreSQL, condiviso tra worker e riavvii. L'AI viene chiamata solo su azione esplicita, con cache di 6 ore e contesto massimo 6.000 caratteri.
- DATABASE_URL=sqlite:///./data/betting.sqlite: database locale predefinito. È possibile fornire un URL SQLAlchemy PostgreSQL quando il driver corrispondente è installato.

Per ottenere una chiave gratuita, registrati su [football-data.org](https://www.football-data.org/documentation/quickstart) e configura FOOTBALL_DATA_API_KEY. Per formazioni e xG, crea una chiave gratuita PitchAPI e configura PITCHAPI_API_KEY solo nel backend. Per le quote, registra una chiave su [odss-api.com](https://odss-api.com/en) e configura ODDS_API_KEY. Il piano gratuito dell'aggregatore è limitato a 500 richieste mensili e all'uso interno personale; il budget applicativo è 14/giorno e 450/mese; il limite giornaliero mantiene il consumo sotto 450 richieste in qualsiasi finestra mobile di 30 giorni, condiviso tra board e probe. Le quote copiate da altri bookmaker sono escluse: la piattaforma usa solo prezzi Sisal diretti. Ogni aggiornamento salva snapshot append-only; lo storico locale inizia dalla prima acquisizione.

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
- FOOTBALL_DATA_API_KEY, API_FOOTBALL_KEY e ODDS_API_KEY: solo se i rispettivi provider sono stati configurati e i loro termini d'uso lo consentono.

Nel frontend configurare VITE_API_BASE_URL con l'URL pubblico del backend seguito da /api. Le credenziali e le chiavi API non devono mai essere inserite nel bundle frontend o nel repository. CORS non sostituisce l'autenticazione: tutte le API applicative sono protette dalla sessione, mentre /health, /ready e il login restano endpoint pubblici per i rispettivi scopi.


### Free match intelligence coverage

The Match Center can retrieve upcoming fixtures for a 1–15 day window and, on explicit user action, league standings and recent results from football-data.org. The pre-match dossier optionally combines API-Football v3 (`API_FOOTBALL_KEY`) for statistics, H2H and injuries with PitchAPI (`PITCHAPI_API_KEY`) for predicted/confirmed lineups, shot-level xG and same-competition results when covered. Fixture identity is checked before any provider data is attached. API-Football reserves nine calls per complete dossier within a persistent 70-call/day budget. PitchAPI reserves 15 calls per dossier within a persistent 3,000-call/day application budget. Both integrations are on-demand, cached and do not poll automatically. Missing xG, injuries or lineups are never synthesized. PitchAPI's terms allow broad use of API outputs, including commercial use and redistribution, but do not grant exclusive rights to third-party data. Verify applicable rights to underlying competition data before public or commercial distribution. The operations panel reports credential configuration separately from verified provider reachability.

## Copertura dati e provenienza

Roadmap e criteri di accettazione: [docs/roadmap-verificabile.md](docs/roadmap-verificabile.md).


La diagnostica `GET /api/operations/data-status` espone i conteggi realmente presenti nel database per Serie A, Premier League, Bundesliga, La Liga e Ligue 1: risultati storici per stagione, fixture archiviate e snapshot quote. I campionati non riconosciuti vengono conteggiati separatamente e non assegnati per supposizione. La diagnostica non dimostra che una stagione sia completa: descrive esclusivamente i record osservati. Il registro centralizzato dei provider distingue credenziali configurate, provider verificati, capacità, limiti e integrazioni non implementate. La UI mostra inoltre le fonti dichiarate per i risultati storici. Le fixture persistono il provider e il timestamp restituito dal provider; il fallback di cache conserva questa provenienza ma marca sempre le righe come obsolete.

La normalizzazione dell'identità fixture confronta i timestamp come istanti UTC assoluti; orari con offset differenti ma riferiti allo stesso istante coincidono, mentre kickoff realmente differenti restano distinti. Il collector legacy TheSportsDB non genera più orari, stagioni, xG, confidence score o stati di formazione di default e non è una fonte operativa della pipeline principale.
