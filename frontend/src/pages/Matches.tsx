import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { getTodayMatches, getSisalOddsBoard, getOddsHistory } from '../services/api';

type MatchItem = { id: number; competition?: string; season?: string; kickoff?: string; home_team: string; away_team: string; status?: string };
type CalendarDiagnostics = { requested_date?: string; competitions_requested?: string[]; upstream_match_count?: number; normalized_match_count?: number; records_skipped?: number };
type OddsItem = { event_id?: string; event: string; league?: string; market: string; line?: number | null; selection: string; odds: number; last_update?: string; age_seconds?: number | null; is_stale?: boolean; bookmaker?: string; bookmaker_country?: string; is_exchange?: boolean; derived_from?: string | null; playable_it?: boolean };
type HistoryItem = { odds: number; fetched_at?: string; last_update?: string; is_stale?: boolean };

const fmtDate = (value?: string) => value ? new Date(value).toLocaleString('it-IT', { dateStyle: 'medium', timeStyle: 'short' }) : 'Orario non disponibile';
const Matches = () => {
  const [matches, setMatches] = useState<MatchItem[]>([]);
  const [mode, setMode] = useState('—');
  const [notice, setNotice] = useState('');
  const [calendarDiagnostics, setCalendarDiagnostics] = useState<CalendarDiagnostics | null>(null);
  const [odds, setOdds] = useState<OddsItem[]>([]);
  const [oddsNotice, setOddsNotice] = useState('');
  const [snapshotStats, setSnapshotStats] = useState<{ saved: number; unchanged: number } | null>(null);
  const [loadingMatches, setLoadingMatches] = useState(false);
  const [loadingOdds, setLoadingOdds] = useState(false);
  const [query, setQuery] = useState('');
  const [league, setLeague] = useState('ALL');
  const [market, setMarket] = useState('1x2');
  const [freshOnly, setFreshOnly] = useState(false);
  const [sort, setSort] = useState('kickoff');
  const [history, setHistory] = useState<Record<string, HistoryItem[]>>({});
  const [expanded, setExpanded] = useState<string | null>(null);
  const [historyError, setHistoryError] = useState('');

  const loadMatches = useCallback(async () => {
    setLoadingMatches(true); setNotice('');
    try {
      const res = await getTodayMatches();
      setMatches(res.data.items ?? []);
      setMode(res.data.data_mode ?? 'LIVE');
      setNotice(res.data.warning ?? res.data.message ?? res.data.coverage_note ?? '');
      setCalendarDiagnostics(res.data.diagnostics ?? null);
    }
    catch (e: any) { setMatches([]); setCalendarDiagnostics(null); setNotice(e?.response?.data?.detail ?? 'Calendario non raggiungibile.'); }
    finally { setLoadingMatches(false); }
  }, []);
  const loadOdds = useCallback(async () => {
    setLoadingOdds(true); setOddsNotice('');
    try { const res = await getSisalOddsBoard(undefined, market, 5000); setOdds(res.data.items ?? []); setOddsNotice(res.data.license_notice ?? ''); setSnapshotStats({ saved: Number(res.data.snapshots_saved ?? 0), unchanged: Number(res.data.snapshots_skipped_unchanged ?? 0) }); }
    catch (e: any) { setOdds([]); setOddsNotice(e?.response?.data?.detail ?? 'Feed quote non raggiungibile.'); }
    finally { setLoadingOdds(false); }
  }, [market]);
  useEffect(() => { void loadMatches(); }, [loadMatches]);
  useEffect(() => { void loadOdds(); }, [loadOdds]);

  const leagues = useMemo(() => Array.from(new Set(odds.map(o => o.league).filter(Boolean) as string[])).sort(), [odds]);
  const visibleOdds = useMemo(() => odds.filter(o => {
    const text = `${o.event} ${o.league ?? ''} ${o.selection}`.toLowerCase();
    return (!query || text.includes(query.toLowerCase())) && (league === 'ALL' || o.league === league) && (!freshOnly || !o.is_stale);
  }).sort((a,b) => sort === 'price' ? b.odds-a.odds : sort === 'event' ? a.event.localeCompare(b.event) : (a.age_seconds ?? Number.POSITIVE_INFINITY) - (b.age_seconds ?? Number.POSITIVE_INFINITY)), [odds, query, league, freshOnly, sort]);

  const toggleHistory = async (odd: OddsItem, key: string) => {
    if (expanded === key) { setExpanded(null); return; }
    setExpanded(key); setHistoryError('');
    if (!odd.event_id) { setHistoryError('Il feed non ha fornito un ID evento: storico non interrogabile.'); return; }
    try { const r = await getOddsHistory(odd.event_id, odd.market, odd.selection); setHistory(old => ({ ...old, [key]: r.data.items ?? [] })); }
    catch (e: any) { setHistoryError(e?.response?.data?.detail ?? 'Storico non disponibile.'); }
  };

  const groupedMatches = [...matches].sort((a,b) => (a.kickoff ?? '').localeCompare(b.kickoff ?? ''));
  const staleCount = odds.filter(o => o.is_stale).length;
  return <div className="space-y-7">
    <section className="flex flex-wrap items-end justify-between gap-3">
      <div><p className="eyebrow">Live data workspace</p><h1 className="page-title">Match Center</h1><p className="mt-2 text-sm text-slate-400">Calendario e mercato 1X2 con controlli di qualità e provenienza.</p></div>
      <div className="flex gap-2"><button onClick={() => void loadMatches()} disabled={loadingMatches} className="btn-secondary">{loadingMatches ? 'Aggiornamento…' : '↻ Calendario'}</button><button onClick={() => void loadOdds()} disabled={loadingOdds} className="btn-primary">{loadingOdds ? 'Aggiornamento…' : '↻ Quote'}</button></div>
    </section>
    <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <div className="metric-card"><span>Partite calendario</span><strong>{matches.length}</strong><small>Risposta provider</small></div>
      <div className="metric-card"><span>Quote caricate</span><strong>{odds.length}</strong><small>Selezioni nel feed</small></div>
      <div className="metric-card"><span>Quote stale</span><strong className={staleCount ? 'text-amber-300' : 'text-emerald-300'}>{staleCount}</strong><small>Timestamp oltre soglia o assente</small></div>
      <div className="metric-card"><span>Data mode</span><strong className="text-xl">{mode}</strong><small>Modalità dichiarata dal backend</small></div>
    </section>
    {notice && <div className="notice-warning">{notice}</div>}
    <section className="panel space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3"><div><h2 className="section-title">Calendario partite</h2><p className="text-xs text-slate-500">Orari visualizzati nel fuso locale del browser.</p></div><span className="pill-neutral">{groupedMatches.length} eventi</span></div>
      {groupedMatches.length ? <div className="grid gap-2 md:grid-cols-2 xl:grid-cols-3">{groupedMatches.map(m => <article key={m.id} className="rounded-xl border border-slate-800 bg-slate-950/50 p-4"><div className="flex justify-between gap-2 text-xs text-slate-500"><span>{m.competition ?? 'Competizione n/d'}</span><span>{m.status ?? 'Status n/d'}</span></div><div className="my-3 font-semibold">{m.home_team}<span className="mx-2 text-slate-600">vs</span>{m.away_team}</div><div className="text-xs text-slate-400">{fmtDate(m.kickoff)}</div></article>)}</div> : <div className="empty-state">{loadingMatches ? 'Caricamento calendario…' : calendarDiagnostics ? `La fonte ha restituito zero partite per il ${calendarDiagnostics.requested_date ?? 'giorno richiesto'}. Eventi upstream: ${calendarDiagnostics.upstream_match_count ?? 0}; record validi normalizzati: ${calendarDiagnostics.normalized_match_count ?? 0}; record scartati: ${calendarDiagnostics.records_skipped ?? 0}. Competizioni: ${(calendarDiagnostics.competitions_requested ?? []).join(', ') || 'tutte'}.` : 'Nessuna partita restituita dalla fonte. Non vengono inseriti eventi fittizi.'}</div>}
    </section>
    <section className="panel space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3"><div><h2 className="section-title">Quote · feed ODSS</h2><p className="mt-1 text-xs text-slate-500">Il bookmaker dichiarato non coincide necessariamente con la fonte originaria.</p></div><span className="pill-neutral">{visibleOdds.length} / {odds.length} righe</span></div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <label className="field-label lg:col-span-2">Cerca evento / squadra<input className="field-input" value={query} onChange={e => setQuery(e.target.value)} placeholder="Es. Inter, Premier League…" /></label>
        <label className="field-label">Competizione<select className="field-input" value={league} onChange={e => setLeague(e.target.value)}><option value="ALL">Tutte</option>{leagues.map(l => <option key={l}>{l}</option>)}</select></label>
        <label className="field-label">Mercato<select className="field-input" value={market} onChange={e => setMarket(e.target.value)}><option value="1x2">1X2</option><option value="over_under">Over / Under</option><option value="btts">Goal / No Goal</option><option value="double_chance">Doppia chance</option></select></label>
        <label className="field-label">Ordina<select className="field-input" value={sort} onChange={e => setSort(e.target.value)}><option value="kickoff">Aggiornamento più recente</option><option value="price">Quota più alta</option><option value="event">Evento A-Z</option></select></label>
      </div>
      <label className="flex items-center gap-2 text-sm text-slate-300"><input type="checkbox" checked={freshOnly} onChange={e => setFreshOnly(e.target.checked)} className="accent-blue-500" />Mostra solo quote non stale</label>
      {oddsNotice && <p className="text-xs text-slate-400">{oddsNotice}</p>}
      {snapshotStats && <p className="text-xs text-slate-500">Storico: {snapshotStats.saved} nuove osservazioni registrate · {snapshotStats.unchanged} invariati ignorati. Le rilevazioni ripetute non gonfiano più lo storico.</p>}
      <div className="overflow-x-auto"><table className="data-table min-w-[980px]"><thead><tr><th>Evento</th><th>Mercato</th><th>Esito</th><th>Quota</th><th>Bookmaker / origine</th><th>Aggiornata</th><th>Qualità</th><th>Storico</th></tr></thead><tbody>
        {visibleOdds.map((o,i) => { const key = `${o.event_id ?? o.event}-${o.market}-${o.selection}-${i}`; return <React.Fragment key={key}><tr><td className="font-medium">{o.event}</td><td>{o.market}{o.line != null ? ` ${o.line}` : ''}</td><td>{o.selection}</td><td className="font-mono font-semibold text-blue-200">{o.odds.toFixed(2)}</td><td><div>{o.bookmaker?.toUpperCase() ?? 'n/d'} · {o.bookmaker_country ?? 'paese n/d'}</div><small className="text-slate-500">{o.derived_from ? `Origine: ${o.derived_from}` : 'Origine non dichiarata'}{o.is_exchange ? ' · Exchange' : ''}{o.playable_it === true ? ' · IT verificata dal feed' : ' · IT non verificata'}</small>{o.playable_it === false && <small className="block text-red-300">Non verificata giocabile in Italia</small>}</td><td className="text-xs">{fmtDate(o.last_update)}</td><td><span className={o.is_stale ? 'pill-warning' : 'pill-success'}>{o.is_stale ? 'STALE' : 'RECENTE'}</span></td><td><button className="btn-compact" onClick={() => void toggleHistory(o,key)}>{expanded === key ? 'Chiudi' : 'Movimenti'}</button></td></tr>
          {expanded === key && <tr><td colSpan={8} className="bg-slate-950/70 p-4"><div className="text-sm font-semibold">Osservazioni storiche salvate</div><p className="mt-1 text-xs text-slate-500">Le osservazioni conservano bookmaker, origine e stato di giocabilità dichiarato dal feed.</p>{historyError && <p className="mt-2 text-xs text-amber-300">{historyError}</p>}{(history[key] ?? []).length ? <div className="mt-2 flex flex-wrap gap-2">{history[key].slice().reverse().map((h,j)=><span key={j} className="rounded-lg border border-slate-700 px-3 py-2 text-xs">{h.odds.toFixed(2)} · {fmtDate(h.fetched_at)}</span>)}</div> : !historyError && <p className="mt-2 text-xs text-slate-500">Nessuna osservazione storica ancora registrata per questo evento. Le rilevazioni iniziano quando il feed viene aggiornato.</p>}</td></tr>}</React.Fragment>; })}
        {!visibleOdds.length && <tr><td colSpan={8} className="p-8 text-center text-slate-500">{loadingOdds ? 'Caricamento quote…' : 'Nessuna quota corrisponde ai filtri selezionati.'}</td></tr>}
      </tbody></table></div>
    </section>
  </div>;
};
export default Matches;
