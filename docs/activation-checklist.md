# Attivazione del progetto: cosa serve all'utente

Il codice è gestito nel repository GitHub. Le credenziali non devono essere incollate in chat, committate nel repository o inserite nel frontend.

## 1. Chiavi dati

### Partite e risultati live
- Crea un account su [football-data.org](https://www.football-data.org/client/register).
- Genera una API key.
- Salvala come secret del backend con nome `FOOTBALL_DATA_API_KEY`.

Il piano gratuito ha copertura e limiti propri. Questo provider non copre formazioni ufficiali, infortuni, xG o notizie.

### Quote Sisal
- Crea un account su [odss-api.com](https://odss-api.com/en).
- Genera una API key e verifica che il piano abiliti il bookmaker Sisal Italia e i mercati richiesti.
- Salvala nel backend come `ODDS_API_KEY`.

**Vincolo importante:** l'integrazione è tramite un aggregatore indipendente, non un'API ufficiale Sisal. Il piano Free è indicato per uso personale interno e prevede un limite mensile. Non pubblicare quote o segnali a terzi senza verificare licenza e diritti di redistribuzione.

## 2. Scelta hosting

Per un primo ambiente privato servono:
- un servizio backend che esegua FastAPI e conservi i secret;
- un database PostgreSQL persistente;
- un hosting frontend statico;
- il dominio frontend da inserire in `CORS_ORIGINS`.

Il repository non è ancora pubblicato come applicazione operativa. Non esporre il backend su Internet finché non è stata aggiunta o configurata un'autenticazione. CORS da solo non protegge le API.

## 3. Variabili backend

Configurazione prevista:
- `DATABASE_URL`: connection string PostgreSQL con SSL.
- `CORS_ORIGINS`: origine esatta del frontend.
- `DATA_MODE=LIVE`: solo dopo aver configurato la chiave football-data.org.
- `FOOTBALL_DATA_API_KEY`: secret football-data.org.
- `ODDS_API_KEY`: secret del provider quote.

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
4. Confermare che l'applicazione sarà solo per uso personale privato oppure destinata a essere pubblica/commerciale: cambia i requisiti di autenticazione e soprattutto la licenza dei dati quote.

Non condividere mai password, token o chiavi API in chiaro nella chat. Sono sufficienti conferme del tipo "chiave configurata" e il nome della variabile impostata.
