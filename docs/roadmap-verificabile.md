# Roadmap tecnica verificabile

Questa roadmap distingue codice presente, codice testato e funzionalita effettivamente disponibili in produzione. Nessuna fase si considera completata per la sola presenza di componenti o schermate.

## Stato al 17 dicembre 2026 — acquisizione provider separata, flusso dati più sicuro

| Fase | Stato | Evidenza / condizione residua |
|---|---|---|
| 0. Stabilizzazione e allineamento | Completata per la migrazione provider | PR #132 integrata nel commit `81dbd288e040555b0d8502c75d10171fd628598b`; PR #133 integrata nel commit `f90710320cc908551fba4c9fd249f82f340998a2`. CI sul commit #132: 394 test backend superati; CI sul commit #133: 396 test backend superati. Build frontend e audit dipendenze superati su entrambi. Backend e frontend Render sono LIVE sul commit #133; il backend ha superato il health check HTTP 200 dopo il riavvio. La variabile API_FOOTBALL_KEY è stata svuotata. Persistenza effettiva del database esterno e smoke test autenticati dei provider restano da verificare. |
| 1. Data Intelligence Foundation | In corso | API-Football rimosso da configurazione, registry, probe, dossier e UI; football-data.org v4 è fonte primaria per SA, PL, BL1, PD, FL1. Il dossier degrada in modo esplicito quando i dati non sono disponibili e non interroga provider in modalità DISABLED. PitchAPI è bloccato per uso betting tramite PITCHAPI_BETTING_USE_AUTHORIZED=false finché non arriva conferma scritta specifica. ODSS resta aggregatore indipendente e uso free limitato ad analisi interna. Da verificare con credenziali reali: copertura per lega, timestamp, limiti, DB e provenienza quote. |
| 2. Historical Data Engine | Parziale | Import OpenFootball per i cinque campionati; deduplicazione bulk e intra-file; audit read-only di duplicati, risultati discordanti, possibili inversioni casa/trasferta, punteggi anomali, gap temporali, varianti/alias squadra e date fuori finestra stagione. La copertura osservata non dimostra completezza: serve un manifesto fixture autorevole. |
| 3. Prediction Engine | Parziale | Poisson, Dixon-Coles, walk-forward e backtest ensemble train/validation/test. CI per accuracy (Wilson) e intervalli normali approssimati per Brier/log loss ora esposti anche in UI; le bande non correggono dipendenza temporale/team. Mancano valutazioni ripetute su più stagioni, benchmark di mercato robusti e stabilità temporale. |
| 4. Quote Intelligence | Parziale | Snapshot append-only, controlli Sisal, sospensione, freschezza, provenienza e CLV condizionato. Storico limitato al periodo dall'attivazione; closing odds non garantite. |
| 5. Value Scanner | Disabilitato intenzionalmente | Non abilitare finché probabilità per competizione/mercato, quote dirette verificabili, matching fixture e validazione economica non superano gate documentati. |
| 6. Market Intelligence | Non pronta | Mercati diversi da 1X2 richiedono normalizzazione, dataset e modelli/validazioni separati. |
| 7. Bet Builder e Risk Intelligence | Parziale / ricerca | Primitive di validazione presenti; probabilità congiunte e correlazioni non dimostrate. Nessuna multipla va presentata come valutazione quantitativa completa. |
| 8. Performance Center | Parziale | Registro delle giocate reali e CLV condizionato presenti; archivio immutabile delle previsioni e valutazione completa del modello ancora da realizzare. |
| 9. UX, automazione e produzione | Parziale | Navigazione semplificata e build CI presenti; test browser, migrazioni versionate, alert, backup/restore e verifica operativa continuativa ancora necessari. |

### Intervento 17 dicembre 2026 — acquisizione live per provider

- Il probe operativo accetta `scope=fixtures`, `scope=odds` oppure `scope=all`.
- L'aggiornamento del calendario dalla pagina Partite usa esclusivamente `scope=fixtures` e non consuma richieste del provider quote.
- I cooldown di 15 minuti sono separati per provider: un controllo fixture non blocca un controllo quote e viceversa.
- La Panoramica e Impostazioni mantengono l'azione esplicita per le fonti configurate; il riepilogo distingue gli ambiti non richiesti dai provider non configurati.
- Test unitari dedicati verificano l'indipendenza dei cooldown e il rifiuto di scope non validi.

## Criteri di completamento

### Fase 0 — Stabilizzazione
- CI backend, frontend e audit dipendenze verdi sul commit esatto da integrare.
- Avvio applicazione, autenticazione, health e readiness verificati in CI; startup migrato a lifespan FastAPI e route root resa univoca. Persistenza PostgreSQL live non ancora verificata da questo intervento.
- PostgreSQL persistente confermato in produzione; nessuna dipendenza da filesystem effimero.
- README, configurazione Render e commit distribuito coerenti.
- Merge e deploy richiedono approvazione esplicita del proprietario; per la migrazione PR #132 l'approvazione è stata data con la richiesta di procedere.

### Fase 1 — Data Intelligence Foundation
- Ogni record mostra provider, timestamp, identità, stato di freschezza e copertura. Per le fixture la fonte e il timestamp restituito dal provider sono persistiti e conservati anche nella cache obsoleta.
- Distinzione esplicita tra credenziale configurata, provider raggiungibile e dati effettivamente restituiti.
- Conteggi per competizione derivati esclusivamente dai dati persistiti.
- Competizioni non riconosciute conteggiate separatamente, mai attribuite per supposizione.
- Quote e statistiche mancanti restano mancanti; nessun fallback sintetico.
- Limiti e termini dei provider documentati e rispettati.

### Fase 2 — Historical Data Engine
- Report per competizione/stagione con numero record, intervallo date, fonti e duplicati.
- Audit read-only con esempi limitati e flag separati per possibili duplicati, risultati discordanti, inversioni casa/trasferta, anomalie goal, gap, alias e date fuori finestra.
- Import bulk deduplicato anche all'interno dello stesso file; query fingerprint suddivise in blocchi per dataset grandi.
- Nessuna correzione automatica di nomi, punteggi o stagioni: i candidati richiedono verifica.
- Controlli di anomalie su risultati, date, squadre e partite invertite.
- Nessuna stagione dichiarata completa senza confronto con un calendario/manifesto autorevole.
- Fonti e licenze compatibili con l'uso previsto.

### Fase 3 — Prediction Engine
- Split temporali senza leakage tra giornate.
- Parametri scelti su validation; test finale intatto.
- Walk-forward su più periodi e stagioni.
- Confronto con baseline Poisson e benchmark di mercato.
- Metriche, numerosità, intervalli di confidenza e segmentazione pubblicati.
- Nessuna affermazione di redditività senza test economico indipendente.

### Fase 4–5 — Quote e Scanner
- Snapshot con timestamp di acquisizione e, quando disponibile, timestamp nativo del provider.
- Identità completa di evento, bookmaker, mercato, linea, periodo e selezione.
- Quote dirette, paese/licenza, giocabilità e sospensione esplicitamente verificati.
- Closing price utilizzato solo se realmente osservato e temporalmente valido.
- Edge confrontato con prezzo eseguibile osservato e probabilità out-of-sample.
- Attivazione iniziale limitata a 1X2; gate separati per ogni altra famiglia di mercati.

### Fase 6–9 — Estensioni e produzione
- Ogni mercato ha modello, dati, settlement e backtest dedicati.
- Le multiple usano probabilità congiunte validate.
- Previsioni generate e scommesse piazzate sono archivi distinti.
- ROI, yield, drawdown e CLV sono riproducibili dai record originali.
- Test browser end-to-end, migrazioni versionate, monitoraggio, backup e ripristino provati.

## Vincoli non negoziabili

- Nessun provider a pagamento o consumo a pagamento senza autorizzazione esplicita.
- Nessuna quota, formazione, infortunio, xG o risultato inventato.
- Nessuna redistribuzione di dati oltre i diritti concessi dal provider.
- Value Scanner e segnali automatici restano disabilitati finché i gate non sono superati.
- Un test automatico verde non dimostra da solo correttezza dei dati, edge o redditività.


## Decisione provider — rimozione API-Football

API-Football è stato ritirato dalla pipeline applicativa: nessuna richiesta, preflight, quota o variabile API_FOOTBALL_KEY deve essere necessaria per l'avvio o l'utilizzo del prodotto.

- Fonte primaria calendario, risultati, classifica e forma: football-data.org v4, limitata ai codici SA, PL, BL1, PD e FL1.
- PitchAPI: integrazione disabilitata per uso betting fino a conferma scritta specifica; il provider dichiara di non essere un feed con licenza per betting integration.
- Quote: pipeline indipendente odss-api; non confondere feed aggregato con API first-party Sisal. Il piano gratuito è limitato all'analisi interna e non autorizza la redistribuzione di quote o segnali senza licenza.
- Se football-data.org non è configurato o non copre la competizione, il dossier deve dichiarare il limite e non simulare dati.
- Il piano gratuito football-data.org ritarda i punteggi e limita la frequenza: il prodotto deve esporre questa freschezza e non presentare dati ritardati come live.
- Nessun upgrade o provider a pagamento viene attivato senza autorizzazione esplicita.
