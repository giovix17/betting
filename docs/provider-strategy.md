# Provider strategy

## Decisione

API-Football è ritirato dalla pipeline applicativa. Non viene più letto da configurazione, interrogato dal backend, mostrato nelle impostazioni o richiesto per produrre un dossier.

## Fonti operative

| Dominio | Fonte | Ruolo | Limite da esporre |
|---|---|---|---|
| Calendario, risultati, classifica | football-data.org v4 | Fonte primaria per SA, PL, BL1, PD, FL1 | Piano gratuito con dati ritardati e limite di 10 richieste/minuto; nessun xG, infortunio o lineup confermata |
| xG e formazioni | PitchAPI | Non usato nella pipeline betting finché non autorizzato per iscritto | Il provider dichiara di non essere un feed con licenza per integrazioni betting; blocco applicativo predefinito |
| Quote | odss-api.com | Feed aggregato dei bookmaker italiani, filtrato su Sisal | Non è un'API ufficiale Sisal; verificare provenienza, paese, giocabilità, freschezza e termini |
| Storico risultati | Dataset storico verificato già importato | Training e backtest cronologico | Non dichiarare una stagione completa senza manifesto fixture autorevole |

## Regole di prodotto

1. Il dossier deve essere restituito anche in modalità parziale quando un provider è assente o irraggiungibile.
2. Ogni sezione espone fonte, timestamp, copertura e motivo di indisponibilità.
3. PitchAPI resta disattivato per uso betting tramite PITCHAPI_BETTING_USE_AUTHORIZED=false; abilitarlo solo dopo conferma scritta specifica del provider.
4. Nessun dato mancante viene ricostruito dall'AI o da medie non dichiarate.
5. Nessuna quota aggregata viene etichettata come acquisita direttamente da Sisal.
6. Il collector quote resta esplicito e quota-aware; nessun polling automatico viene attivato senza un budget e una cadenza approvati.
7. Nessun servizio a pagamento viene abilitato senza autorizzazione.
8. Value Scanner e segnali automatici restano disattivati fino a validazione out-of-sample, quote eseguibili e storico economico sufficiente.

## Stato

La migrazione applicativa a football-data.org è implementata nel branch dedicato. PitchAPI è registrato ma bloccato per betting finché non arriva una conferma scritta. La copertura live va verificata con credenziali reali per ciascuna delle cinque competizioni; il codice non considera una credenziale configurata come prova di copertura.
