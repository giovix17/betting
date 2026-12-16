import React, { FormEvent, useCallback, useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { createBetLedgerEntry, getBetLedger, getBetLedgerAnalytics, getArchivedSisalEvents, settleBetLedgerEntry } from '../services/api';

const localDateTime = (date: Date) => {
  if (!Number.isFinite(date.getTime())) return '';
  const offset = date.getTimezoneOffset();
  return new Date(date.getTime() - offset * 60000).toISOString().slice(0, 16);
};
const formatArchiveDate = (value?: string) => {
  if (!value) return 'Orario n/d';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? 'Orario non valido' : date.toLocaleString('it-IT', { timeZone: 'Europe/Rome' });
};

const BetLedger = () => {
  const [searchParams] = useSearchParams();
  const allowedMarkets = ['1x2','h2h','match_winner','over_under','totals','btts'];
  const queryMarket = (searchParams.get('market') || '1x2').toLowerCase();
  const queryLeague = searchParams.get('league') || 'Serie A';
  const [eventId, setEventId] = useState(() => searchParams.get('event_id') || '');
  const [event, setEvent] = useState(() => searchParams.get('event') || '');
  const [league, setLeague] = useState(() => ['Serie A','Premier League','Bundesliga','La Liga','Ligue 1'].includes(queryLeague) ? queryLeague : 'Serie A');
  const [market, setMarket] = useState(() => allowedMarkets.includes(queryMarket) ? queryMarket : '1x2');
  const [selection, setSelection] = useState(() => searchParams.get('selection') || 'HOME');
  const [odds, setOdds] = useState(() => searchParams.get('odds') || '');
  const [line, setLine] = useState(() => searchParams.get('line') || '');
  const [stake, setStake] = useState('10');
  const [kickoff, setKickoff] = useState(() => { const value = searchParams.get('kickoff'); return value && Number.isFinite(new Date(value).getTime()) ? localDateTime(new Date(value)) : ''; });
  const [placedAt, setPlacedAt] = useState(localDateTime(new Date()));
  const [notes, setNotes] = useState('');
  const [items, setItems] = useState<any[]>([]);
  const [archivedEvents, setArchivedEvents] = useState<any[]>([]);
  const [analytics, setAnalytics] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [loadingLedger, setLoadingLedger] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState(() => searchParams.get('event_id') ? 'Campi precompilati da una quota osservata. Registra soltanto una giocata realmente piazzata e verifica il prezzo effettivo su Sisal.' : '');
  const [partialWarnings, setPartialWarnings] = useState<string[]>([]);

  const refresh = useCallback(async () => {
    setLoadingLedger(true);
    const results = await Promise.allSettled([
      getBetLedger(undefined, 200),
      getBetLedgerAnalytics(),
      getArchivedSisalEvents(undefined, 100),
    ]);
    const failures: string[] = [];
    const labels = ['storico delle giocate', 'metriche di performance', 'archivio quote Sisal'];
    results.forEach((result, index) => {
      if (result.status === 'fulfilled') {
        if (index === 0) setItems(result.value.data.items || []);
        if (index === 1) setAnalytics(result.value.data);
        if (index === 2) setArchivedEvents(result.value.data.items || []);
      } else {
        const status = result.reason?.response?.status;
        failures.push(labels[index] + (status ? ' (HTTP ' + status + ')' : ' (non raggiungibile)'));
      }
    });
    setPartialWarnings(failures);
    setLoadingLedger(false);
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);

  const validOdds = Number.isFinite(Number(odds)) && Number(odds) > 1 && Number(odds) <= 1000;
  const validStake = Number.isFinite(Number(stake)) && Number(stake) > 0 && Number(stake) <= 100000;
  const validLine = !line.trim() || Number.isFinite(Number(line));
  const validPlacedAt = !placedAt || Number.isFinite(new Date(placedAt).getTime());
  const validKickoff = !kickoff || Number.isFinite(new Date(kickoff).getTime());

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!validOdds || !validStake || !validLine || !validPlacedAt || !validKickoff) {
      setError('Controlla quota, importo, linea e date: i valori devono essere numerici e validi.');
      return;
    }
    setBusy(true); setError(''); setNotice('');
    try {
      await createBetLedgerEntry({
        event_id: eventId.trim(), event: event.trim(), league,
        market, selection, line: line.trim() ? Number(line) : null, odds: Number(odds), stake: Number(stake),
        placed_at: placedAt ? new Date(placedAt).toISOString() : undefined,
        kickoff: kickoff ? new Date(kickoff).toISOString() : undefined,
        notes: notes.trim() || undefined,
      });
      setNotice('Scommessa registrata. Il CLV viene mostrato solo se esiste una rilevazione Sisal compatibile prima del calcio d’inizio.');
      setEventId(''); setEvent(''); setOdds(''); setLine(''); setNotes('');
      await refresh();
    } catch (err: any) {
      setError(err?.response?.data?.detail || err?.message || 'Impossibile registrare la scommessa.');
    } finally { setBusy(false); }
  };

  const settle = async (id: number, result: 'won' | 'lost' | 'void') => {
    setBusy(true); setError(''); setNotice('');
    try { await settleBetLedgerEntry(id, result); setNotice('Esito registrato.'); await refresh(); }
    catch (err: any) { setError(err?.response?.data?.detail || 'Impossibile aggiornare l’esito.'); }
    finally { setBusy(false); }
  };

  const money = (v: any) => v == null ? '—' : Number(v).toFixed(2) + ' €';
  const pct = (v: any) => v == null || !Number.isFinite(Number(v)) ? '—' : Number(v).toFixed(2) + '%';
  const selectedArchivedEvent = archivedEvents.find(item => item.event_id === eventId);
  const selectArchivedEvent = (value: string) => {
    const item = archivedEvents.find(candidate => candidate.event_id === value);
    setEventId(value);
    setOdds('');
    setLine('');
    if (!item) {
      setEvent('');
      setKickoff('');
      return;
    }
    setEvent(item.event ?? '');
    setLeague(item.league || league);
    setKickoff(item.commence_time && Number.isFinite(new Date(item.commence_time).getTime()) ? localDateTime(new Date(item.commence_time)) : '');
    const first = item.selections?.find((quote: any) => quote.market === '1x2' || quote.market === 'h2h');
    if (first) {
      setMarket(first.market);
      setSelection(first.selection);
      setOdds(String(first.odds));
      setLine(first.line == null ? '' : String(first.line));
    } else {
      setMarket('1x2');
      setSelection('HOME');
    }
  };
  const availableSelections = selectedArchivedEvent?.selections?.filter((item:any) => item.market === market) || [];
  return <div className="space-y-6">
    <header>
      <p className="eyebrow">Performance reale · dati inseriti dall’utente</p>
      <h1 className="page-title">Le mie giocate</h1>
      <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-400">Registra solo giocate effettivamente piazzate su Sisal. Il sistema non legge il tuo conto Sisal e non inventa puntate: importo, quota e orario sono inseriti manualmente. Il CLV richiede una quota Sisal archiviata per lo stesso mercato prima del kickoff.</p>
    </header>

    {error && <div role="alert" className="notice-warning">{error}</div>}
    {partialWarnings.length > 0 && <div role="status" className="notice-warning">Alcune sezioni del registro non sono disponibili: {partialWarnings.join('; ')}. Le altre informazioni restano consultabili.</div>}
    {!archivedEvents.length && <div role="status" className="rounded-xl border border-slate-800 bg-slate-900/50 p-3 text-xs text-slate-400">Archivio quote vuoto: per popolarlo apri <Link to="/quotes" className="font-semibold text-lime-300">Mercati</Link> e usa “Aggiorna feed live”. Puoi comunque completare i campi manualmente. Le quote aggregate non sono un feed ufficiale Sisal.</div>}
    {notice && <div role="status" className="notice-success">{notice}</div>}

    <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      {[
        ['Puntate registrate', analytics?.bets_total ?? '—'],
        ['Puntate chiuse', analytics?.bets_settled ?? '—'],
        ['Profitto netto', money(analytics?.net_profit)],
        ['ROI', pct(analytics?.roi_percent)],
      ].map(([label, value]) => <div key={String(label)} className="metric-card"><span>{label}</span><strong>{value}</strong><small>{label === 'ROI' && analytics?.roi_confidence_interval_95?.lower_percent != null && analytics?.roi_confidence_interval_95?.upper_percent != null && Number.isFinite(Number(analytics.roi_confidence_interval_95.lower_percent)) && Number.isFinite(Number(analytics.roi_confidence_interval_95.upper_percent)) ? 'IC 95%: ' + Number(analytics.roi_confidence_interval_95.lower_percent).toFixed(2) + '% – ' + Number(analytics.roi_confidence_interval_95.upper_percent).toFixed(2) + '%' : label === 'ROI' ? 'IC 95% non disponibile: servono 30 eventi indipendenti' : 'Solo dati registrati e verificabili'}</small></div>)}
    </section>
    <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <div className="metric-card"><span>Stake regolato</span><strong>{money(analytics?.total_staked)}</strong></div>
      <div className="metric-card"><span>Drawdown massimo</span><strong>{money(analytics?.max_drawdown_currency)}</strong></div>
      <div className="metric-card"><span>CLV medio</span><strong>{pct(analytics?.average_clv_percent)}</strong><small>{analytics?.clv_observations ?? 0} osservazioni valide</small></div>
      <div className="metric-card"><span>Copertura CLV</span><strong>{pct(analytics?.clv_coverage_percent)}</strong><small>Giocate con confronto disponibile</small></div>
    </section>

    <form onSubmit={submit} className="panel space-y-4">
      <div><h2 className="section-title">Registra una giocata realmente piazzata</h2><p className="mt-1 text-xs text-slate-500">Seleziona una partita dall’archivio per compilare i dati automaticamente. Per eventi non archiviati, apri l’inserimento manuale.</p></div>
      <div className="space-y-4">
        <label className="field-label">Partita dall’archivio Sisal<select aria-label="Partita dall’archivio Sisal" className="field-input" value={eventId} onChange={e=>selectArchivedEvent(e.target.value)}><option value="">Seleziona una partita già archiviata</option>{archivedEvents.map(item=><option key={item.event_id} value={item.event_id}>{item.event} · {item.league} · {formatArchiveDate(item.commence_time)}</option>)}</select><small className="text-xs text-slate-500">Selezionando una partita vengono compilati evento, campionato e calcio d’inizio senza nuove chiamate API.</small></label>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="field-label">Mercato<select className="field-input" value={market} onChange={e=>{const value=e.target.value;setMarket(value);const found=selectedArchivedEvent?.selections?.find((x:any)=>x.market===value);const next=found?.selection || (value==='1x2'||value==='h2h'?'HOME':value==='over_under'||value==='totals'?'OVER 2.5':'YES');setSelection(next);setOdds(found ? String(found.odds) : '');setLine(found?.line == null ? '' : String(found.line));}}> <option value="1x2">1X2</option><option value="h2h">H2H</option><option value="over_under">Over / Under</option><option value="totals">Totals</option><option value="btts">Goal / No Goal</option></select></label>
          <label className="field-label">Esito<select className="field-input" value={selection} onChange={e=>{const value=e.target.value;setSelection(value);const quote=selectedArchivedEvent?.selections?.find((x:any)=>x.market===market&&x.selection===value);if(quote){setOdds(String(quote.odds));setLine(quote.line == null ? '' : String(quote.line));}else if(selectedArchivedEvent){setOdds('');setLine('');}}}>{(availableSelections.length?availableSelections.map((x:any)=>x.selection):(market==='1x2'||market==='h2h'?['HOME','DRAW','AWAY']:market==='over_under'||market==='totals'?['OVER 2.5','UNDER 2.5']:['YES','NO'])).map((x:any)=><option key={x}>{x}</option>)}</select></label>
          <label className="field-label">Quota realmente giocata<input required className="field-input" type="number" min="1.01" max="1000" step="0.01" value={odds} onChange={e=>setOdds(e.target.value)} placeholder="2.10"/></label>
          <label className="field-label">Importo puntato (€)<input required className="field-input" type="number" min="0.01" max="100000" step="0.01" value={stake} onChange={e=>setStake(e.target.value)}/></label>
        </div>
        <details className="rounded-xl border border-slate-800 bg-slate-950/40 p-3">
          <summary className="cursor-pointer text-xs font-semibold text-slate-300">Inserimento manuale e dettagli avanzati</summary>
          <div className="mt-3 grid gap-3 sm:grid-cols-2">
            <label className="field-label">ID evento Sisal / archivio<input className="field-input" value={eventId} onChange={e=>setEventId(e.target.value)} placeholder="event_id"/></label>
            <label className="field-label">Nome partita<input className="field-input" value={event} onChange={e=>setEvent(e.target.value)} placeholder="Inter - Juventus"/></label>
            <label className="field-label">Campionato<select className="field-input" value={league} onChange={e=>setLeague(e.target.value)}>{['Serie A','Premier League','Bundesliga','La Liga','Ligue 1'].map(x=><option key={x}>{x}</option>)}</select></label>
            <label className="field-label">Linea (se prevista)<input className="field-input" type="number" step="0.01" value={line} onChange={e=>setLine(e.target.value)} placeholder="2.5"/></label>
            <label className="field-label">Orario effettivo della giocata<input className="field-input" type="datetime-local" value={placedAt} onChange={e=>setPlacedAt(e.target.value)}/></label>
            <label className="field-label">Calcio d’inizio<input className="field-input" type="datetime-local" value={kickoff} onChange={e=>setKickoff(e.target.value)}/></label>
          </div>
          <label className="field-label mt-3">Note facoltative<textarea className="field-input min-h-20" value={notes} onChange={e=>setNotes(e.target.value)} placeholder="Riferimento ricevuta, motivazione, mercato…"/></label>
          <p className="mt-2 text-xs text-slate-500">Per registrare una giocata non presente nell’archivio, inserisci manualmente ID evento e nome partita. Il record deve restare riconciliabile con un evento reale.</p>
        </details>
      </div>
      <button className="btn-primary" type="submit" disabled={busy || !eventId.trim() || !event.trim() || !validOdds || !validStake || !validLine || !validPlacedAt || !validKickoff}>{busy?'Salvataggio…':'Registra giocata'}</button>
    </form>

    <section className="panel space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2"><h2 className="section-title">Storico puntate</h2><button className="btn-secondary" disabled={busy} onClick={()=>refresh().catch(()=>setError('Aggiornamento non riuscito.'))}>Aggiorna</button></div>
      {loadingLedger ? <div className="empty-state">Caricamento dello storico delle giocate…</div>
        : partialWarnings.some(message => message.startsWith('storico delle giocate')) ? <div className="empty-state">Storico non disponibile in questo momento. I dati precedenti, se presenti, restano conservati; riprova ad aggiornare.</div>
        : !items.length ? <div className="empty-state">Nessuna puntata registrata. Inserisci una giocata reale per iniziare a costruire uno storico personale.</div> :
        <div className="space-y-3">{items.map((bet:any)=><article key={bet.id} className="rounded-xl border border-slate-800 bg-slate-950/40 p-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div><div className="font-semibold text-slate-100">{bet.event}</div><div className="mt-1 text-xs text-slate-500">{bet.league || 'Campionato non indicato'} · {bet.market} · {bet.selection} · Sisal</div></div>
            <span className="rounded-full border border-slate-700 px-2 py-1 text-xs uppercase text-slate-300">{bet.status}</span>
          </div>
          <div className="mt-3 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
            <div><small className="block text-slate-500">Quota giocata</small><strong>{Number(bet.odds).toFixed(2)}</strong></div>
            <div><small className="block text-slate-500">Stake</small><strong>{money(bet.stake)}</strong></div>
            <div><small className="block text-slate-500">Profitto</small><strong>{money(bet.profit)}</strong></div>
            <div><small className="block text-slate-500">CLV</small><strong>{bet.clv?.available?pct(bet.clv.clv_percent):'Non disponibile'}</strong><small className="block text-slate-500">{bet.clv?.closing_odds?'Quota riferimento '+Number(bet.clv.closing_odds).toFixed(2):bet.clv?.reason}</small></div>
          </div>
          {bet.status==='open' && <div className="mt-3 flex flex-wrap gap-2"><button disabled={busy} className="btn-secondary" onClick={()=>settle(bet.id,'won')}>Vinta</button><button disabled={busy} className="btn-secondary" onClick={()=>settle(bet.id,'lost')}>Persa</button><button disabled={busy} className="btn-secondary" onClick={()=>settle(bet.id,'void')}>Void / annullata</button></div>}
        </article>)}</div>}
      {analytics?.by_league?.length > 0 && <div className="overflow-x-auto"><h3 className="mb-2 text-sm font-semibold">Risultati per campionato</h3><table className="min-w-full text-left text-xs"><thead className="text-slate-500"><tr><th className="p-2">Campionato</th><th className="p-2">Puntate</th><th className="p-2">Stake</th><th className="p-2">Profitto</th><th className="p-2">ROI</th><th className="p-2">Eventi indipendenti</th></tr></thead><tbody>{analytics.by_league.map((row:any)=><tr key={row.league} className="border-t border-slate-800"><td className="p-2">{row.league}</td><td className="p-2">{row.bets_settled}</td><td className="p-2">{money(row.stake)}</td><td className="p-2">{money(row.net_profit)}</td><td className="p-2">{pct(row.roi_percent)}</td><td className="p-2">{row.independent_events}</td></tr>)}</tbody></table></div>}
      <p className="text-xs leading-5 text-slate-500">{analytics?.methodology || 'Il ROI considera soltanto puntate regolate. Il CLV non è disponibile se manca una quota Sisal archiviata prima del calcio d’inizio.'}</p>
    </section>
  </div>;
};

export default BetLedger;
