import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { getStoredCalendar, probeLiveData } from '../services/api';

type MatchItem = { id: number; competition?: string; competition_code?: string; kickoff?: string; home_team: string; away_team: string; status?: string; matchday?: number | null };
type CalendarResponse = { items?: MatchItem[]; source?: string; data_mode?: string; is_stale?: boolean; warning?: string; message?: string };
const TZ = 'Europe/Rome';
const parsedDate = (value?: string) => { if (!value) return null; const d = new Date(value); return Number.isNaN(d.getTime()) ? null : d; };
const dayKey = (value?: string) => { const d = parsedDate(value); return d ? new Intl.DateTimeFormat('en-CA', { timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit' }).format(d) : 'unknown'; };
const dayLabel = (value?: string) => { const d = parsedDate(value); return d ? new Intl.DateTimeFormat('it-IT', { weekday: 'long', day: 'numeric', month: 'long', timeZone: TZ }).format(d) : 'Data non disponibile'; };
const timeLabel = (value?: string) => { const d = parsedDate(value); return d ? new Intl.DateTimeFormat('it-IT', { hour: '2-digit', minute: '2-digit', timeZone: TZ }).format(d) : '—'; };
const statusOf = (value?: string): 'LIVE' | 'FINISHED' | 'POSTPONED' | 'UPCOMING' => {
 const key = (value || '').toUpperCase();
 if (['IN_PLAY','PAUSED','LIVE'].includes(key)) return 'LIVE';
 if (['FINISHED','AWARDED'].includes(key)) return 'FINISHED';
 if (['POSTPONED','SUSPENDED','CANCELLED'].includes(key)) return 'POSTPONED';
 return 'UPCOMING';
};
const statusLabel = (value?: string) => ({ LIVE: 'In corso', FINISHED: 'Terminata', POSTPONED: 'Rinviata', UPCOMING: 'Programmata' }[statusOf(value)] || 'Programmata');
const exportCsv = (items: MatchItem[]) => {
 const safe = (v: unknown) => { const s = String(v ?? ''); return '"' + (/^[=+\-@\t\r]/.test(s) ? "'" + s : s).replace(/"/g, '""') + '"'; };
 const rows = [['data_ora','competizione','casa','trasferta','stato','giornata'].map(safe).join(';'), ...items.map(m => [parsedDate(m.kickoff)?.toLocaleString('it-IT', { timeZone: TZ }) ?? '', m.competition ?? '', m.home_team, m.away_team, statusLabel(m.status), m.matchday ?? ''].map(safe).join(';'))];
 const url = URL.createObjectURL(new Blob(['\uFEFF' + rows.join('\r\n')], { type: 'text/csv;charset=utf-8' }));
 const a = document.createElement('a'); a.href = url; a.download = 'calendario-partite.csv'; document.body.appendChild(a); a.click(); a.remove(); window.setTimeout(() => URL.revokeObjectURL(url), 1000);
};

function MatchRow({ match, favorite, onFavorite }: { match: MatchItem; favorite: boolean; onFavorite: () => void }) {
 return <article className="match-list-row">
  <div className="match-list-time"><strong>{timeLabel(match.kickoff)}</strong><span>{match.matchday ? 'Giornata ' + match.matchday : statusLabel(match.status)}</span></div>
  <div className="match-list-teams"><strong>{match.home_team}</strong><span>—</span><strong>{match.away_team}</strong><small>{match.competition || match.competition_code || 'Competizione non indicata'}</small></div>
  <button type="button" className={favorite ? 'match-favorite match-favorite-active' : 'match-favorite'} aria-label={favorite ? 'Rimuovi dai preferiti' : 'Aggiungi ai preferiti'} aria-pressed={favorite} onClick={onFavorite}>{favorite ? '★' : '☆'}</button>
  <Link to={'/dossier?matchId=' + match.id} className="match-open-link">Analizza <span>↗</span></Link>
 </article>;
}

export default function Matches() {
 const [data, setData] = useState<CalendarResponse>({});
 const [days, setDays] = useState(7);
 const [search, setSearch] = useState('');
 const [competition, setCompetition] = useState('ALL');
 const [status, setStatus] = useState('ALL');
 const [favoritesOnly, setFavoritesOnly] = useState(false);
 const [favorites, setFavorites] = useState<number[]>(() => { try { const v = JSON.parse(localStorage.getItem('betting_favorite_matches') || '[]'); return Array.isArray(v) ? v.filter((x: any) => Number.isSafeInteger(x) && x > 0) : []; } catch { return []; } });
 const [loading, setLoading] = useState(false);
 const [error, setError] = useState('');
 const [syncing, setSyncing] = useState(false);
 const [syncMessage, setSyncMessage] = useState('');
 const refresh = useCallback(async () => { setLoading(true); setError(''); try { const r = await getStoredCalendar(days); setData(r.data); } catch (e: any) { setError(e?.response?.data?.detail || e?.message || 'Calendario non disponibile.'); } finally { setLoading(false); } }, [days]);
 useEffect(() => { void refresh(); }, [refresh]);

 const acquireLive = async () => {
  setSyncing(true); setSyncMessage(''); setError('');
  try {
   const result = await probeLiveData();
   const fixtures = result.data.fixtures_and_results || {};
   const odds = result.data.sisal_odds || {};
   const fixtureText = fixtures.status === 'reachable'
    ? String(fixtures.matches_persisted ?? 0) + ' fixture salvate'
    : 'Fixture: ' + (fixtures.message || fixtures.status || 'non acquisite');
   const oddsText = odds.status === 'reachable'
    ? String(odds.snapshots_saved ?? 0) + ' nuove quote archiviate'
    : 'Quote: ' + (odds.message || odds.status || 'non acquisite');
   setSyncMessage(fixtureText + ' · ' + oddsText);
   await refresh();
  } catch (e: any) {
   setError(e?.response?.data?.detail || e?.message || 'Acquisizione live non riuscita.');
  } finally { setSyncing(false); }
 };
 useEffect(() => { try { localStorage.setItem('betting_favorite_matches', JSON.stringify(favorites)); } catch { /* Browser storage unavailable. */ } }, [favorites]);
 const competitions = useMemo(() => Array.from(new Set((data.items || []).map(x => x.competition).filter(Boolean) as string[])).sort((a,b) => a.localeCompare(b, 'it')), [data]);
 const rows = useMemo(() => (data.items || []).filter(m => {
   const term = search.trim().toLocaleLowerCase('it');
   const text = (m.home_team + ' ' + m.away_team + ' ' + (m.competition || '')).toLocaleLowerCase('it');
   return (!term || text.includes(term)) && (competition === 'ALL' || m.competition === competition) && (status === 'ALL' || statusOf(m.status) === status) && (!favoritesOnly || favorites.includes(m.id));
 }).sort((a,b) => (a.kickoff || '').localeCompare(b.kickoff || '')), [data, search, competition, status, favoritesOnly, favorites]);
 const groups = useMemo(() => { const map = new Map<string, MatchItem[]>(); rows.forEach(m => { const key = dayKey(m.kickoff); map.set(key, [...(map.get(key) || []), m]); }); return Array.from(map.entries()); }, [rows]);
 const toggleFavorite = (id: number) => setFavorites(current => current.includes(id) ? current.filter(x => x !== id) : [...current, id]);
 const stale = data.is_stale === true || data.data_mode === 'STALE_CACHE';
 const liveCount = rows.filter(m => statusOf(m.status) === 'LIVE').length;
 return <div className="space-y-6">
  <header className="flex flex-wrap items-end justify-between gap-4"><div><p className="eyebrow">Match centre / calendario</p><h1 className="page-title">Partite</h1><p className="mt-2 max-w-2xl text-sm text-slate-400">Cerca gli incontri dei cinque principali campionati. Apri una partita per consultare il dossier e la copertura informativa.</p></div><div className="flex gap-2"><button className="btn-secondary" onClick={() => exportCsv(rows)} disabled={!rows.length}>Esporta CSV</button><button className="btn-secondary" onClick={() => void refresh()} disabled={loading || syncing}>{loading ? 'Lettura…' : 'Ricarica archivio'}</button><button className="btn-primary" onClick={() => void acquireLive()} disabled={loading || syncing}>{syncing ? 'Acquisizione…' : 'Acquisisci dati live'}</button></div></header>
  {error && <div role="alert" className="notice-warning">{error}</div>}
  {syncMessage && <div role="status" className="notice-warning">{syncMessage} · controllo soggetto ai limiti del provider e al cooldown di 15 minuti.</div>}
  {stale && <div role="status" className="notice-warning">Calendario in cache: controlla orari e stato prima dell'uso.</div>}
  {data.warning && <div role="status" className="notice-warning">{data.warning}</div>}
  <section className="match-toolbar">
   <label className="match-search"><span aria-hidden="true">⌕</span><input value={search} onChange={e => setSearch(e.target.value)} placeholder="Cerca squadra o competizione…" aria-label="Cerca squadra o competizione" /></label>
   <select className="field-input match-filter" value={competition} onChange={e => setCompetition(e.target.value)} aria-label="Campionato"><option value="ALL">Tutti i campionati</option>{competitions.map(c => <option key={c} value={c}>{c}</option>)}</select>
   <select className="field-input match-filter" value={days} onChange={e => setDays(Number(e.target.value))} aria-label="Periodo"><option value={3}>3 giorni</option><option value={7}>7 giorni</option><option value={14}>14 giorni</option></select>
   <button className={favoritesOnly ? 'match-filter-button active' : 'match-filter-button'} onClick={() => setFavoritesOnly(v => !v)} aria-pressed={favoritesOnly}>★ Preferiti {favorites.length ? '(' + favorites.length + ')' : ''}</button>
  </section>
  <div className="flex flex-wrap items-center justify-between gap-3"><div className="flex flex-wrap gap-1.5">{[['ALL','Tutte'],['UPCOMING','Programmate'],['LIVE','Live'],['FINISHED','Terminate'],['POSTPONED','Rinviate']].map(([value,label]) => <button key={value} onClick={() => setStatus(value)} className={status === value ? 'match-status-tab active' : 'match-status-tab'}>{label}</button>)}</div><span className="text-xs text-slate-500">{rows.length} incontri · {liveCount} live · fonte {data.source || 'non indicata'}</span></div>
  <section className="workspace-surface overflow-hidden">
   {loading && !data.items?.length ? <div className="empty-state m-4">Caricamento calendario…</div> : !groups.length ? <div className="empty-state m-4"><strong className="block text-slate-300">{data.items?.length ? 'Nessun risultato' : 'Calendario vuoto'}</strong><span className="mt-2 block">{data.items?.length ? 'Modifica i filtri per visualizzare altri incontri.' : 'Non sono disponibili partite nel periodo selezionato.'}</span></div> : groups.map(([key,items]) => <div key={key}><div className="match-day-heading"><strong>{dayLabel(items[0]?.kickoff)}</strong><span>{items.length} {items.length === 1 ? 'partita' : 'partite'}</span></div>{items.map(match => <MatchRow key={match.id} match={match} favorite={favorites.includes(match.id)} onFavorite={() => toggleFavorite(match.id)} />)}</div>)}
  </section>
  <p className="text-xs text-slate-600">Orari in Europe/Rome. La disponibilità dipende dalla copertura del provider; i dati in cache sono segnalati e non vengono presentati come aggiornati.</p>
 </div>;
}
