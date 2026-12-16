# Audit copertura tramite manifesto fixture

## Scopo

L'endpoint `POST /api/historical/coverage/manifest-audit` confronta lo storico importato con un calendario fixture fornito esplicitamente dall'operatore. È un controllo di copertura, non un provider dati e non una certificazione automatica della fonte.

## Contratto

Il payload richiede:

- `competition`: uno tra `SA`, `PL`, `BL1`, `PD`, `FL1`.
- `season`: etichetta della stagione da confrontare.
- `provenance`: `source_name`, `source_url`, `license`, `retrieved_at`, `version`.
- `fixtures`: elenco non vuoto, massimo 10.000 elementi, con data ISO `YYYY-MM-DD`, squadra casa e squadra trasferta.
- Punteggi opzionali: `home_goals` e `away_goals` devono essere entrambi presenti oppure entrambi assenti e, se presenti, interi non negativi.

## Diagnostiche

La risposta separa:

- identità fixture attese e osservate;
- fixture attese non trovate nello storico;
- record osservati non presenti nel manifesto;
- duplicati nello storico;
- conflitti di punteggio rispetto al manifesto;
- percentuale di copertura delle identità fixture.

Il matching normalizza accenti, maiuscole e punteggiatura, ma non usa fuzzy matching e non unisce alias. Una variazione sostanziale nel nome della squadra resta quindi visibile come fixture mancante e fixture inattesa, invece di essere associata arbitrariamente.

## Limiti non negoziabili

- Il manifesto deve essere ottenuto e verificato dall'operatore: l'API non dichiara che URL, licenza o fonte siano autentici.
- Nessun calendario viene scaricato, generato, salvato o importato dall'endpoint.
- Nessun risultato storico viene corretto, creato, eliminato o marcato come definitivo.
- La copertura è solo ricerca/diagnostica; non abilita Value Scanner, pronostici o scommesse.
- I recuperi e le variazioni di calendario richiedono un manifesto aggiornato e versionato.

## Esempio di richiesta

```json
{
  "competition": "SA",
  "season": "2024-2025",
  "provenance": {
    "source_name": "Calendario ufficiale verificato",
    "source_url": "https://example.org/fixtures",
    "license": "Termini verificati dall'operatore",
    "retrieved_at": "2026-12-16T10:00:00Z",
    "version": "2026-12-16"
  },
  "fixtures": [
    {
      "date": "2024-08-17",
      "home_team": "Inter",
      "away_team": "Juventus",
      "home_goals": 2,
      "away_goals": 1
    },
    {
      "date": "2024-08-18",
      "home_team": "Roma",
      "away_team": "Cagliari"
    }
  ]
}
```

Il campo `source_url` nell'esempio è illustrativo: sostituirlo solo con una fonte effettivamente consultata e autorizzata.
