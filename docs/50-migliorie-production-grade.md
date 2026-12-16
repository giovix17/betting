# 50 interventi per portare Betting Intelligence a livello production-grade

Questa lista è un backlog tecnico verificabile, non una dichiarazione che tutte le funzionalità siano già state implementate. Gli elementi marcati **Completato in questa tranche** sono presenti nel branch `fix/session-expiry-handling`; gli altri restano lavoro da eseguire e testare.

## A. Integrità e importazione dello storico

1. **Completato in questa tranche** — Deduplicazione bulk degli import CSV e OpenFootball tramite query a blocchi, evitando una query per ogni riga.
2. **Completato in questa tranche** — Riconoscimento dei duplicati interni allo stesso file, non soltanto di quelli già nel database.
3. **Completato in questa tranche** — Chunk delle query di fingerprint per non superare limiti conservativi dei parametri SQLite/PostgreSQL.
4. **Da fare** — Preview dell'import con conteggi e anomalie prima del commit.
5. **Da fare** — Import transazionale con batch controllati e report di rollback parziale esplicito.
6. **Da fare** — Idempotenza verificata anche in import concorrenti multi-worker.
7. **Da fare** — Validazione esplicita di encoding, delimitatore, intestazioni duplicate e colonne ambigue.
8. **Da fare** — Report scaricabile degli errori riga per riga.
9. **Da fare** — Provenienza per singolo dataset: URL, licenza, hash, data di acquisizione e versione parser.
10. **Da fare** — Registro degli import con stato, autore, conteggi, hash e possibilità di audit.

## B. Qualità delle fixture storiche

11. **Completato in questa tranche** — Audit dei possibili duplicati per competizione, stagione, data e squadre normalizzate.
12. **Completato in questa tranche** — Individuazione di risultati discordanti per la stessa identità di fixture.
13. **Completato in questa tranche** — Individuazione di potenziali fixture con casa e trasferta invertite.
14. **Completato in questa tranche** — Flag per punteggi estremi e valori goal non validi.
15. **Completato in questa tranche** — Diagnostica degli intervalli superiori a 21 giorni tra risultati osservati.
16. **Completato in questa tranche** — Controllo delle date fuori dalla finestra convenzionale luglio-giugno, senza correzione automatica.
17. **Completato in questa tranche** — Suggerimenti di possibili alias squadra tramite similarità testuale, senza fusione automatica.
18. **Completato in questa tranche** — Distribuzione di vittorie casa, pareggi, vittorie trasferta e media goal.
19. **Completato in questa tranche** — Distribuzione dei record per fonte.
20. **Completato in questa tranche** — Visualizzazione dell'audit nella pagina Copertura storica.
21. **Da fare** — Riconoscimento dei risultati identici importati da fonti differenti con livelli di confidenza.
22. **Da fare** — Manifesto fixture autorevole per certificare la copertura di ogni stagione.
23. **Da fare** — Confronto tra numero di partite atteso e osservato per giornata.
24. **Da fare** — Rilevamento di giornate mancanti e recuperi, usando calendario ufficiale.
25. **Da fare** — Mappatura canonica e versionata di squadre, rinominazioni, fusioni e promozioni.

## C. Identità e calendario

26. **Da fare** — Identificativi canonici cross-provider per squadre e competizioni.
27. **Da fare** — Storico degli alias con validità temporale.
28. **Da fare** — Matching fixture probabilistico con soglie e spiegazione dei segnali.
29. **Da fare** — Coda di revisione manuale per match non univoci.
30. **Da fare** — Tracciamento di rinvii, annullamenti, cambi orario e venue.
31. **Da fare** — Rilevamento di collisioni tra eventi con kickoff quasi coincidenti.
32. **Da fare** — Separazione esplicita tra data locale, kickoff UTC e data sportiva.
33. **Da fare** — Regole specifiche per stagioni solari e competizioni non europee, se introdotte.
34. **Da fare** — Controllo dei risultati finali rispetto allo stato ufficiale della fixture.
35. **Da fare** — Versionamento delle correzioni di fixture senza sovrascrivere la traccia originale.

## D. Prediction Engine e validazione

36. **Da fare** — Walk-forward su più stagioni per ciascuna lega.
37. **Da fare** — Intervalli di confidenza bootstrap per Brier, Log Loss e calibration error.
38. **Da fare** — Confronto contro baseline semplici e quote di mercato realmente osservate.
39. **Da fare** — Segmentazione delle metriche per stagione, fascia di quota e favorito/sfavorito.
40. **Da fare** — Test di stabilità dei parametri e drift temporale.
41. **Da fare** — Benchmark probabilistico per ogni mercato, senza trasferire la calibrazione 1X2 agli altri mercati.
42. **Da fare** — Registro immutabile di modello, dataset, parametri e predizioni out-of-sample.
43. **Da fare** — Controllo del leakage per team appena promossi o con pochi dati.
44. **Da fare** — Report dei campioni esclusi e delle ragioni di esclusione.
45. **Da fare** — Gate automatici che bloccano l'uso operativo se campione, calibrazione o stabilità non sono sufficienti.

## E. Quote, rischio e prodotto

46. **Da fare** — Matching quote-fixture basato su ID provider e kickoff, con revisione degli abbinamenti incerti.
47. **Da fare** — Storico append-only dei prezzi con audit delle sospensioni e timestamp nativi.
48. **Da fare** — Verifica indipendente di mercato, linea, selezione, paese e giocabilità prima di ogni confronto.
49. **Da fare** — Performance Center riproducibile con CLV, ROI, yield e drawdown derivati da record immutabili.
50. **Da fare** — Test browser end-to-end, monitoraggio, backup/restore e runbook di produzione.

## Regole di esecuzione

- Nessun dato mancante viene inventato o riempito con valori medi.
- I suggerimenti di alias e anomalie non modificano mai lo storico senza revisione.
- Nessun provider a pagamento viene attivato senza autorizzazione esplicita.
- Nessuna metrica di ricerca viene trasformata automaticamente in segnale operativo.
- Value Scanner e Bet Builder restano disabilitati finché i rispettivi gate quantitativi e di provenienza non sono superati.
- Un elemento passa a **Completato** solo con implementazione, test e prova sul commit indicato.
