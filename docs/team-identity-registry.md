# Registro canonico delle squadre

## Obiettivo

Il registro assegna un'identità canonica stabile a una squadra all'interno di una competizione e collega a essa esclusivamente alias verificati manualmente. Serve a ridurre errori di matching tra nomi provenienti da archivi e provider differenti.

## Endpoint

- `GET /api/identity/teams?competition=SA`: elenca identità e alias registrati.
- `POST /api/identity/teams`: crea un'identità canonica.
- `POST /api/identity/aliases`: registra un alias con fonte e nota di verifica.
- `GET /api/identity/resolve?competition=SA&name=...`: risolve una denominazione esatta o un alias verificato.

Competizioni abilitate: `SA`, `PL`, `BL1`, `PD`, `FL1`.

## Regole di risoluzione

1. Normalizza accenti, maiuscole, spazi e punteggiatura.
2. Cerca una corrispondenza esatta con la chiave canonica.
3. In assenza, cerca una corrispondenza esatta con un alias verificato.
4. Se non trova corrispondenza, restituisce `unresolved`.

Non viene eseguito alcun fuzzy matching. Non si presume che nomi simili identifichino la stessa squadra. Alias in conflitto con un'altra identità canonica vengono rifiutati.

## Integrazione con l'audit manifesto

Il confronto `POST /api/historical/coverage/manifest-audit` applica le identità canoniche e gli alias verificati. In questo modo, ad esempio, un record storico chiamato "Inter" può essere confrontato con una fixture del manifesto chiamata "Internazionale Milano" solo dopo la registrazione esplicita e verificata dell'alias.

La risoluzione non modifica il testo dei record storici, non riscrive fingerprint e non unisce righe duplicate. L'alias è una regola di matching, non una correzione retroattiva.

## Provenienza e governance

Ogni alias memorizza:
- denominazione originale;
- fonte di riferimento;
- nota di verifica;
- timestamp di verifica;
- competizione e identità canonica associata.

La nota è un audit trail operatore, non una certificazione automatica della fonte. Le identità e gli alias richiedono revisione umana prima dell'inserimento.

## Migrazione e sicurezza

Le nuove tabelle `team_identities` e `team_aliases` vengono create dal normale `Base.metadata.create_all` senza modificare tabelle esistenti. Tutti gli endpoint sono sotto `/api/` e quindi soggetti all'autenticazione privata già configurata.
