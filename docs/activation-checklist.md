# Attivazione del progetto: cosa serve all'utente

Il codice è gestito nel repository GitHub. Le credenziali non devono essere incollate in chat, committate nel repository o inserite nel frontend.

## 1. Chiavi dati

### Partite e risultati live
- Crea un account su [football-data.org](https://www.football-data.org/client/register).
- Genera una API key.
- Salvala come secret del backend con nome `FOOTBALL_DATA_API_KEY`.

Il piano gratuito ha copertura e limiti propri. Questo provider non copre formazioni ufficiali, infortuni, xG o notizie.

### Formazioni e xG
- Crea una chiave gratuita su [PitchAPI](https://pitchapi.dev/free-football-api).
- Salvala nel backend come secret `PITCHAPI_API_KEY`.
- L'applicazione usa solo richieste on-demand: riserva 15 chiamate per dossier e applica un tetto interno di 3.000 chiamate/giorno, condiviso tra i worker tramite PostgreSQL.
- PitchAPI fornisce formazioni previste/confermate e dati xG da tiri quando coperti; non fornisce un feed infortuni verificato né quote.
- **Diritti d'uso:** I termini PitchAPI consentono un ampio uso degli output API, anche commerciale e con redistribuzione, ma non concedono diritti esclusivi sui dati di terze parti. Verifica i diritti applicabili sui dati delle competizioni prima di distribuirli pubblicamente o commercialmente.

### Quote Sisal
- Crea un account su [odss-api.com](https://odss-api.com/en).
- Genera una API key e verifica che il piano abiliti il bookmaker Sisal Italia e i mercati richiesti.
- Salvala nel backend come `ODDS_API_KEY`.

**Vincolo importante:** l'integrazione è tramite un aggregatore indipendente, non un'API ufficiale Sisal. Il piano Free è indicato per uso personale interno e prevede un limite mensile. Il backend applica un budget persistente condiviso da board e probe: 14 richieste al giorno e 450 al mese, per restare sotto 450 anche nella finestra mobile di 30 giorni. Non pubblicare quote o segnali a terzi senza verificare licenza e diritti di redistribuzione.

## 2. Scelta hosting

Per un primo ambiente privato servono:
- un servizio backend che esegua FastAPI e conservi i secret;
- un database PostgreSQL persistente;
- un hosting frontend statico;
- il dominio frontend da inserire in `CORS_ORIGINS`.

Il backend include già autenticazione single-user tramite cookie firmato HttpOnly, controllo Origin sulle richieste mutative, rate limit dei tentativi di login (5 fallimenti per IP in 15 minuti), security headers e readiness probe. In produzione l'avvio è bloccato se mancano i secret di autenticazione o PostgreSQL. CORS da solo non protegge le API.

## 3. Variabili backend

Configurazione prevista:
- `DATABASE_URL`: connection string PostgreSQL con SSL.
- `CORS_ORIGINS`: origine esatta del frontend.
- `DATA_MODE=LIVE`: solo dopo aver configurato la chiave football-data.org.
- `FOOTBALL_DATA_API_KEY`: secret football-data.org.
- `ODDS_API_KEY`: secret del provider quote.
- `PITCHAPI_API_KEY`: secret del provider formazioni/xG, se ne è autorizzato l'uso.

Non inviare le chiavi in chat: inseriscile direttamente nella sezione Environment Variables / Secrets del provider di hosting.

## 4. Cosa può essere fatto senza di te

- sviluppo e revisione del codice;
- test automatici e correzioni;
- documentazione e pipeline di importazione dati pubblici CC0;
- preparazione dei file di configurazione e deploy.

## 5. Cosa richiede il tuo intervento

1. Creare le due API key e salvarle nel backend hosting.
2. Creare o autorizzare il database PostgreSQL e copiare la connection string nei secret del backend.
3. Collegare un account hosting e autorizzare il repository GitHub.
4. Verificare `/health` e `/ready`, quindi testare login, logout e risposta 401 senza cookie.
4. Confermare che l'applicazione sarà solo per uso personale privato oppure destinata a essere pubblica/commerciale: cambia i requisiti di autenticazione e soprattutto la licenza dei dati quote.

Non condividere mai password, token o chiavi API in chiaro nella chat. Sono sufficienti conferme del tipo "chiave configurata" e il nome della variabile impostata.
