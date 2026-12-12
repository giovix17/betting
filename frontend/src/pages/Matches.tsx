import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { getTodayMatches, getSisalOddsBoard, getOddsHistory, getOddsMovement } from '../services/api';

type MatchItem = { id: number; competition?: string; season?: string; kickoff?: string; home_team: string; away_team: string; status?: string };
type CalendarDiagnostics = { requested_date?: string; competitions_requested?: string[]; upstream_match_count?: number; normalized_match_count?: number; records_skipped?: number };
type OddsItem = { event_id?: string; event: string; league?: string; market: string; line?: number | null; selection: string; odds: number; last_update?: string; age_seconds?: number | null; is_stale?: boolean; bookmaker?: string; bookmaker_country?: string; is_exchange?: boolean; derived_from?: string | null; playable_it?: boolean };
type HistoryItem = { odds: number; fetched_at?: string; last_update?: string; is_stale?: boolean };
type MovementItem = { bookmaker: string; market: string; line?: number | null; selection: string; observations: number; opening_odds: number; latest_odds: number; delta: number | null; change_percent: number | null; minimum_odds: number; maximum_odds: number; direction: string; first_seen_at?: string; last_seen_at?: string; latest_derived_from?: string | null; latest_playable_it?: boolean; latest_is_stale?: boolean };
type MovementResponse = { items?: MovementItem[]; methodology?: string; observations_returned?: number };

const fmtDate = (value?: string) => value ? new Date(value).toLocaleString('it-IT', { dateStyle: 'medium', timeStyle: 'short' }) : 'Orario non disponibile';
const fmtAge = (seconds?: number | null) => {
  if (seconds == null || !Number.isFinite(seconds)) return 'Età n/d';
  if (seconds < 60) return `${Math.max(0, Math.round(seconds))}s`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)} h`;
  return `${Math.floor(seconds / 86400)} gg`;
};
const movementLabel = (direction: string) => direction === 'shortening' ? 'In calo' : direction === 'drifting' ? 'In aumento' : direction === 'unchanged' ? 'Invariata' : 'Storico insufficiente';
const movementTone = (direction: string) => direction === 'shortening' ? 'text-amber-300' : direction === 'drifting' ? 'text-sky-300' : direction === 'unchanged' ? 'text-slate-300' : 'text-slate-500';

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
  const [italyOnly, setItalyOnly] = useState(false);
  const [sort, setSort] = useState('freshness');
  const [bookmakerFilter, setBookmakerFilter] = useState('ALL');
  const [minOdds, setMinOdds] = useState('');
  const [maxOdds, setMaxOdds] = useState('');
  const [unknownOriginOnly, setUnknownOriginOnly] = useState(false);
  const [history, setHistory] = useState<Record<string, HistoryItem[]>>({});
  const [movements, setMovements] = useState<Record<string, MovementItem[]>>({});
  const [expanded, setExpanded] = useState<string | null>(null);
  const [historyError, setHistoryError] = useState<Record<string, string>>({});
  const [movementLoading, setMovementLoading] = useState<Record<string, boolean>>({});

  const loadMatches = useCallback(async () => {
    setLoadingMatches(true); setNotice('');
    try {
      const res = await getTodayMatches();
      setMatches(res.data.items ?? []);
      setMode(res.data.data_mode ?? 'LIVE');
      setNotice(res.data.warning ?? res.data.message ?? res.data.coverage_note ?? '');
      setCalendarDiagnostics(res.data.diagnostics ?? null);
    } catch (e: any) {
      setMatches([]); setCalendarDiagnostics(null);
      setNotice(e?.response?.data?.detail ?? 'Calendario non raggiungibile.');
    } finally { setLoadingMatches(false); }
  }, []);

  const loadOdds = useCallback(async () => {
    setLoadingOdds(true); setOddsNotice('');
    try {
      const res = await getSisalOddsBoard(undefined, market, 5000);
      setOdds(res.data.items ?? []);
      setOddsNotice(res.data.license_notice ?? '');
      setSnapshotStats({ saved: Number(res.data.snapshots_saved ?? 0), unchanged: Number(res.data.snapshots_skipped_unchanged ?? 0) });
    } catch (e: any) {
      setOdds([]); setSnapshotStats(null);
      setOddsNotice(e?.response?.data?.detail ?? 'Feed quote non raggiungibile.');
    } finally { setLoadingOdds(false); }
  }, [market]);

  useEffect(() => { void loadMatches(); }, [loadMatches]);
  useEffect(() => { void loadOdds(); }, [loadOdds]);

  const leagues = useMemo(() => Array.from(new Set(odds.map(o => o.league).filter(Boolean) as string[])).sort(), [odds]);
  const bookmakers = useMemo(() => Array.from(new Set(odds.map(o => o.bookmaker).filter(Boolean) as string[])).sort(), [odds]);
  const resetFilters = () => { setQuery(''); setLeague('ALL'); setBookmakerFilter('ALL'); setFreshOnly(false); setItalyOnly(false); setUnknownOriginOnly(false); setMinOdds(''); setMaxOdds(''); setSort('freshness'); };
  const exportVisibleOdds = () => {
    const headers = ['evento','competizione','mercato','linea','selezione','quota','bookmaker','paese','origine','aggiornamento','eta_secondi','stale','giocabile_it_dichiarato'];
    const rows = visibleOdds.map(o => [o.event,o.league ?? '',o.market,o.line ?? '',o.selection,o.odds,o.bookmaker ?? '',o.bookmaker_country ?? '',o.derived_from ?? '',o.last_update ?? '',o.age_seconds ?? '',Boolean(o.is_stale),o.playable_it === true]);
    const csv = [headers, ...rows].map(row => row.map(value => {
      const raw = String(value);
      const safe = /^[=+@\t\r-]/.test(raw) ? "'" + raw : raw;
      return '"' + safe.replace(/"/g, '""') + '"';
    }).join(',')).join('\r\n');
    const blob = new Blob(["\uFEFF" + csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob); const link = document.createElement('a');
    link.href = url; link.download = `betting-match-center-${new Date().toISOString().slice(0,10)}.csv`;
    document.body.appendChild(link); link.click(); link.remove(); URL.revokeObjectURL(url);
  };
  const visibleOdds = useMemo(() => odds.filter(o => {
    const text = `${o.event} ${o.league ?? ''} ${o.selection} ${o.bookmaker ?? ''}`.toLowerCase();
    const price = Number(o.odds);
    const validPrice = Number.isFinite(price) && price > 1;
    const min = minOdds.trim() === '' ? null : Number(minOdds);
    const max = maxOdds.trim() === '' ? null : Number(maxOdds);
    return validPrice
      && (!query || text.includes(query.toLowerCase()))
      && (league === 'ALL' || league === o.league)
      && (bookmakerFilter === 'ALL' || bookmakerFilter === (o.bookmaker ?? ''))
      && (!freshOnly || !o.is_stale)
      && (!italyOnly || o.playable_it === true)
      && (!unknownOriginOnly || !o.derived_from)
      && (min === null || (Number.isFinite(min) && price >= min))
      && (max === null || (Number.isFinite(max) && price <= max));
  }).sort((a, b) => sort === 'price' ? b.odds - a.odds
    : sort === 'price-asc' ? a.odds - b.odds
    : sort === 'event' ? a.event.localeCompare(b.event)
    : sort === 'oldest' ? (b.age_seconds ?? -1) - (a.age_seconds ?? -1)
    : (a.age_seconds ?? Number.POSITIVE_INFINITY) - (b.age_seconds ?? Number.POSITIVE_INFINITY)), [odds, query, league, bookmakerFilter, freshOnly, italyOnly, unknownOriginOnly, minOdds, maxOdds, sort]);

  const toggleHistory = async (odd: OddsItem, key: string) => {
    if (expanded === key) { setExpanded(null); return; }
    setExpanded(key);
    if (history[key] || movements[key]) return;
    if (!odd.event_id) {
      setHistoryError(old => ({ ...old, [key]: 'Il feed non ha fornito un ID evento: storico non interrogabile.' }));
      return;
    }
    setMovementLoading(old => ({ ...old, [key]: true }));
    setHistoryError(old => ({ ...old, [key]: '' }));
    const results = await Promise.allSettled([
      getOddsHistory(odd.event_id, odd.market, odd.selection),
      getOddsMovement(odd.event_id, odd.market, odd.selection, odd.bookmaker ?? 'sisal'),
    ]);
    const historyResult = results[0];
    const movementResult = results[1];
    if (historyResult.status === 'fulfilled') {
      setHistory(old => ({ ...old, [key]: historyResult.value.data.items ?? [] }));
    } else {
      setHistoryError(old => ({ ...old, [key]: historyResult.reason?.response?.data?.detail ?? 'Storico non disponibile.' }));
    }
    if (movementResult.status === 'fulfilled') {
      setMovements(old => ({ ...old, [key]: (movementResult.value.data as MovementResponse).items ?? [] }));
    } else {
      setHistoryError(old => ({ ...old, [key]: movementResult.reason?.response?.data?.detail ?? 'Analisi movimenti non disponibile.' }));
    }
    setMovementLoading(old => ({ ...old, [key]: false }));
  };

  const groupedMatches = [...matches].sort((a, b) => (a.kickoff ?? '').localeCompare(b.kickoff ?? ''));
  const staleCount = odds.filter(o => o.is_stale).length;
  const invalidOddsCount = odds.filter(o => !Number.isFinite(Number(o.odds)) || Number(o.odds) <= 1).length;
  const italyCount = odds.filter(o => o.playable_it === true).length;
  const unknownOriginCount = odds.filter(o => !o.derived_from).length;
  const eventCount = new Set(odds.map(o => o.event_id).filter(Boolean)).size;
  return <div className="space-y-7">
    <section className="flex flex-wrap items-end justify-between gap-3">
      <div><p className="eyebrow">Live data workspace</p><h1 className="page-title">Match Center</h1><p className="mt-2 text-sm text-slate-400">Calendario, mercato e movimenti osservati con controlli di qualità e provenienza.</p></div>
      <div className="flex gap-2"><button onClick={() => void loadMatches()} disabled={loadingMatches} className="btn-secondary">{loadingMatches ? 'Aggiornamento…' : '↻ Calendario'}</button><button onClick={() => void loadOdds()} disabled={loadingOdds} className="btn-primary">{loadingOdds ? 'Aggiornamento…' : '↻ Quote'}</button></div>
    </section>
    <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
      <div className="metric-card"><span>Partite calendario</span><strong>{matches.length}</strong><small>Risposta provider</small></div>
      <div className="metric-card"><span>Eventi nel feed</span><strong>{eventCount}</strong><small>ID evento distinti</small></div>
      <div className="metric-card"><span>Selezioni quote</span><strong>{odds.length}</strong><small>Righe ricevute</small></div>
      <div className="metric-card"><span>Quote stale</span><strong className={staleCount ? 'text-amber-300' : 'text-emerald-300'}>{staleCount}</strong><small>Timestamp oltre soglia o assente</small></div>
      <div className="metric-card"><span>Giocabilità IT dichiarata</span><strong>{italyCount}</strong><small>Non equivale a verifica indipendente</small></div>
    </section>
    {notice && <div role="status" className="notice-warning">{notice}</div>}
    <section className="panel space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3"><div><h2 className="section-title">Calendario partite</h2><p className="text-xs text-slate-500">Orari visualizzati nel fuso locale del browser.</p></div><span className="pill-neutral">{groupedMatches.length} eventi</span></div>
      {groupedMatches.length ? <div className="grid gap-2 md:grid-cols-2 xl:grid-cols-3">{groupedMatches.map(m => <article key={m.id} className="rounded-xl border border-slate-800 bg-slate-950/50 p-4"><div className="flex justify-between gap-2 text-xs text-slate-500"><span>{m.competition ?? 'Competizione n/d'}</span><span>{m.status ?? 'Status n/d'}</span></div><div className="my-3 font-semibold">{m.home_team}<span className="mx-2 text-slate-600">vs</span>{m.away_team}</div><div className="text-xs text-slate-400">{fmtDate(m.kickoff)}</div></article>)}</div> : <div className="empty-state">{loadingMatches ? 'Caricamento calendario…' : calendarDiagnostics ? `La fonte ha restituito zero partite per il ${calendarDiagnostics.requested_date ?? 'giorno richiesto'}. Eventi upstream: ${calendarDiagnostics.upstream_match_count ?? 0}; record validi normalizzati: ${calendarDiagnostics.normalized_match_count ?? 0}; record scartati: ${calendarDiagnostics.records_skipped ?? 0}. Competizioni: ${(calendarDiagnostics.competitions_requested ?? []).join(', ') || 'tutte'}.` : 'Nessuna partita restituita dalla fonte. Non vengono inseriti eventi fittizi.'}</div>}
    </section>
    <section className="panel space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3"><div><h2 className="section-title">Quote · feed ODSS</h2><p className="mt-1 text-xs text-slate-500">Bookmaker dichiarato, origine e giocabilità sono campi distinti del feed.</p></div><span className="pill-neutral">{visibleOdds.length} / {odds.length} righe</span></div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <label className="field-label lg:col-span-2">Cerca evento / squadra<input className="field-input" value={query} onChange={e => setQuery(e.target.value)} placeholder="Es. Inter, Premier League…" /></label>
        <label className="field-label">Competizione<select className="field-input" value={league} onChange={e => setLeague(e.target.value)}><option value="ALL">Tutte</option>{leagues.map(l => <option key={l}>{l}</option>)}</select></label>
        <label className="field-label">Mercato<select className="field-input" value={market} onChange={e => setMarket(e.target.value)}><option value="1x2">1X2</option><option value="over_under">Over / Under</option><option value="btts">Goal / No Goal</option><option value="double_chance">Doppia chance</option></select></label>
        <label className="field-label">Bookmaker<select className="field-input" value={bookmakerFilter} onChange={e => setBookmakerFilter(e.target.value)}><option value="ALL">Tutti</option>{bookmakers.map(b => <option key={b} value={b}>{b}</option>)}</select></label>
        <label className="field-label">Quota minima<input className="field-input" type="number" min="1.01" step="0.01" value={minOdds} onChange={e => setMinOdds(e.target.value)} placeholder="Es. 1.50" /></label>
        <label className="field-label">Quota massima<input className="field-input" type="number" min="1.01" step="0.01" value={maxOdds} onChange={e => setMaxOdds(e.target.value)} placeholder="Es. 3.00" /></label>
        <label className="field-label">Ordina<select className="field-input" value={sort} onChange={e => setSort(e.target.value)}><option value="freshness">Più recenti</option><option value="oldest">Meno recenti</option><option value="price">Quota più alta</option><option value="price-asc">Quota più bassa</option><option value="event">Evento A-Z</option></select></label>
      </div>
      <div className="flex flex-wrap gap-4 text-sm text-slate-300">
        <label className="flex items-center gap-2"><input type="checkbox" checked={freshOnly} onChange={e => setFreshOnly(e.target.checked)} className="accent-blue-500" />Solo quote non stale</label>
        <label className="flex items-center gap-2"><input type="checkbox" checked={italyOnly} onChange={e => setItalyOnly(e.target.checked)} className="accent-blue-500" />Solo giocabilità IT dichiarata</label>
        <label className="flex items-center gap-2"><input type="checkbox" checked={unknownOriginOnly} onChange={e => setUnknownOriginOnly(e.target.checked)} className="accent-blue-500" />Solo origine non dichiarata</label>
        <button type="button" className="btn-secondary" onClick={resetFilters}>Azzera filtri</button>
        <button type="button" className="btn-secondary" onClick={exportVisibleOdds} disabled={!visibleOdds.length}>Esporta CSV ({visibleOdds.length})</button>
      </div>
      <div className="flex flex-wrap gap-3 text-xs text-slate-500">
        <span>{staleCount} stale</span><span>{italyCount} dichiarate giocabili IT</span><span>{unknownOriginCount} senza origine dichiarata</span><span>{invalidOddsCount} quote non valide escluse</span>
        {snapshotStats && <span>{snapshotStats.saved} nuove osservazioni salvate · {snapshotStats.unchanged} invariati ignorati</span>}
      </div>
      {oddsNotice && <p className="text-xs text-slate-400">{oddsNotice}</p>}
      <div className="overflow-x-auto"><table className="data-table min-w-[1080px]"><thead><tr><th>Evento</th><th>Mercato</th><th>Esito</th><th>Quota</th><th>Bookmaker / origine</th><th>Aggiornata</th><th>Età</th><th>Qualità</th><th>Analisi</th></tr></thead><tbody>
        {visibleOdds.map((o, i) => {
          const key = `${o.event_id ?? o.event}-${o.market}-${o.selection}-${i}`;
          const provenanceWarning = Boolean(o.derived_from && o.bookmaker && o.derived_from.toLowerCase() !== o.bookmaker.toLowerCase());
          return <React.Fragment key={key}>
            <tr><td className="font-medium">{o.event}<small className="block text-slate-500">{o.league ?? 'Competizione n/d'}</small></td><td>{o.market}{o.line != null ? ` ${o.line}` : ''}</td><td>{o.selection}</td><td className="font-mono font-semibold text-blue-200">{Number(o.odds).toFixed(2)}</td>
              <td><div>{o.bookmaker?.toUpperCase() ?? 'n/d'} · {o.bookmaker_country ?? 'paese n/d'}</div><small className="text-slate-500">{o.derived_from ? `Origine: ${o.derived_from}` : 'Origine non dichiarata'}{o.is_exchange ? ' · Exchange' : ''}</small>{provenanceWarning && <small className="block text-amber-300">Bookmaker e origine differiscono</small>}<small className={o.playable_it === true ? 'block text-emerald-300' : 'block text-slate-500'}>{o.playable_it === true ? 'Giocabilità IT dichiarata dal feed' : 'Giocabilità IT non verificata'}</small></td>
              <td className="text-xs">{fmtDate(o.last_update)}</td><td className="text-xs">{fmtAge(o.age_seconds)}</td><td><span className={o.is_stale || o.age_seconds == null ? 'pill-warning' : 'pill-success'}>{o.is_stale ? 'STALE' : o.age_seconds == null ? 'ETÀ N/D' : 'RECENTE'}</span></td>
              <td><button className="btn-compact" onClick={() => void toggleHistory(o, key)}>{expanded === key ? 'Chiudi' : 'Movimenti'}</button></td></tr>
            {expanded === key && <tr><td colSpan={9} className="bg-slate-950/70 p-4">
              <div className="flex flex-wrap items-center justify-between gap-2"><div className="text-sm font-semibold">Analisi storica osservata · {o.event} · {o.selection}</div><span className="text-xs text-slate-500">Evento ID: {o.event_id ?? 'non disponibile'}</span></div>
              <p className="mt-1 text-xs text-slate-500">La prima osservazione salvata non è necessariamente l'apertura del mercato. Nessuna variazione viene stimata senza almeno due rilevazioni.</p>
              {movementLoading[key] && <p className="mt-3 text-sm text-slate-400">Caricamento storico e movimenti…</p>}
              {historyError[key] && <p role="alert" className="mt-2 text-xs text-amber-300">{historyError[key]}</p>}
              {(movements[key] ?? []).length > 0 && <div className="mt-3 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">{movements[key].map((m, j) => <div key={j} className="rounded-xl border border-slate-800 bg-slate-900/70 p-3"><div className="text-xs text-slate-500">{m.bookmaker.toUpperCase()} · {m.market} · {m.selection}</div><div className={`mt-2 text-sm font-semibold ${movementTone(m.direction)}`}>{movementLabel(m.direction)}</div><div className="mt-1 font-mono text-lg">{Number(m.latest_odds).toFixed(2)}{m.change_percent != null && <span className="ml-2 text-xs">({m.change_percent > 0 ? '+' : ''}{m.change_percent.toFixed(2)}%)</span>}</div><div className="mt-2 grid grid-cols-2 gap-2 text-xs text-slate-400"><span>Prima vista: {Number(m.opening_odds).toFixed(2)}</span><span>Ultima: {m.latest_odds.toFixed(2)}</span><span>Min / max: {Number(m.minimum_odds).toFixed(2)} / {Number(m.maximum_odds).toFixed(2)}</span><span>Osservazioni: {m.observations}</span></div><div className="mt-2 text-[11px] text-slate-500">{fmtDate(m.first_seen_at)} → {fmtDate(m.last_seen_at)}</div>{m.latest_is_stale && <div className="mt-2 text-xs text-amber-300">Ultima osservazione stale</div>}</div>)}</div>}
              {!movementLoading[key] && !(movements[key] ?? []).length && !historyError[key] && <p className="mt-3 text-sm text-slate-500">Nessun movimento calcolabile per questa selezione: servono almeno due osservazioni salvate.</p>}
              {(history[key] ?? []).length > 0 && <div className="mt-4"><div className="text-xs font-semibold text-slate-400">Osservazioni recenti</div><div className="mt-2 flex flex-wrap gap-2">{history[key].slice().reverse().map((h, j) => <span key={j} className="rounded-lg border border-slate-700 px-3 py-2 text-xs">{h.odds.toFixed(2)} · {fmtDate(h.fetched_at)}{h.is_stale ? ' · stale' : ''}</span>)}</div></div>}
            </td></tr>}
          </React.Fragment>;
        })}
        {!visibleOdds.length && <tr><td colSpan={9} className="p-8 text-center text-slate-500">{loadingOdds ? 'Caricamento quote…' : 'Nessuna quota corrisponde ai filtri selezionati.'}</td></tr>}
      </tbody></table></div>
      <p className="text-xs text-slate-600">Le informazioni sono descrittive. L'origine dichiarata dal feed non certifica l'accessibilità della quota presso un operatore italiano.</p>
    </section>
  </div>;
};
export default Matches;
