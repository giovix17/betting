import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { getCalendar, getDataStatus } from '../services/api';

type MatchItem = {
  id: number; competition?: string; competition_code?: string; kickoff?: string;
  home_team: string; away_team: string; status?: string; home_score?: number | null;
  away_score?: number | null; is_stale?: boolean; source?: string;
};
type MatchResponse = { items?: MatchItem[]; data_mode?: string; warning?: string; message?: string; source?: string; is_stale?: boolean };
type DataStatus = { data_mode?: string; stored_data?: { matches?: number; odds_snapshots_total?: number; odds_snapshots_sisal_direct?: number; odds_snapshots_sisal_aggregated?: number }; capabilities?: { value_scanner_enabled?: boolean; note?: string }; warnings?: string[] };

const validDate = (value?: string) => {
  if (!value) return null;
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? null : parsed;
};
const dateLabel = (value?: string) => {
  const parsed = validDate(value);
  return parsed ? new Intl.DateTimeFormat('it-IT', { weekday: 'short', day: '2-digit', month: 'short', timeZone: 'Europe/Rome' }).format(parsed) : 'Data da verificare';
};
const timeLabel = (value?: string) => {
  const parsed = validDate(value);
  return parsed ? new Intl.DateTimeFormat('it-IT', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Rome' }).format(parsed) : '—';
};
const isFinished = (status?: string) => ['FINISHED', 'AWARDED', 'CANCELLED'].includes((status || '').toUpperCase());

export default function Dashboard() {
  const [calendar, setCalendar] = useState<MatchResponse>({});
  const [status, setStatus] = useState<DataStatus>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [statusError, setStatusError] = useState('');
  const refresh = useCallback(async () => {
    setLoading(true); setError('');
    const [matchesResult, statusResult] = await Promise.allSettled([getCalendar(7), getDataStatus()]);
    if (matchesResult.status === 'fulfilled') setCalendar(matchesResult.value.data);
    else setError(matchesResult.reason?.response?.data?.detail || matchesResult.reason?.message || 'Calendario momentaneamente non disponibile.');
    if (statusResult.status === 'fulfilled') { setStatus(statusResult.value.data); setStatusError(''); }
    else setStatusError('Lo stato delle fonti non è raggiungibile. I dati del calendario restano consultabili, ma la copertura non è verificata.');
    setLoading(false);
  }, []);
  useEffect(() => { void refresh(); }, [refresh]);

  const matches = useMemo(() => (calendar.items || []).filter(match => !isFinished(match.status)).sort((a,b) => (a.kickoff || '').localeCompare(b.kickoff || '')).slice(0, 8), [calendar]);
  const dataMode = calendar.is_stale || calendar.data_mode === 'STALE_CACHE' ? 'Dati in cache' : calendar.data_mode === 'LIVE' ? 'Calendario aggiornato' : calendar.data_mode === 'DISABLED' ? 'Fonte non attiva' : calendar.data_mode === 'MOCK' ? 'Modalità demo' : 'Stato non verificato';
  const scannerReady = status.capabilities?.value_scanner_enabled === true;

  return <div className="space-y-7">
    <section className="overflow-hidden rounded-[28px] border border-slate-800 bg-[radial-gradient(ellipse_at_top_right,_rgba(34,211,238,.13),_transparent_45%),linear-gradient(135deg,#111d30,#0b1220_65%)] p-6 sm:p-9">
      <div className="max-w-3xl">
        <p className="text-[11px] font-bold uppercase tracking-[.22em] text-cyan-300">La tua piattaforma calcistica</p>
        <h1 className="mt-3 text-3xl font-bold tracking-tight text-white sm:text-4xl">Prima le partite.<br/><span className="text-cyan-300">Poi i dati. Infine le decisioni.</span></h1>
        <p className="mt-4 max-w-2xl text-sm leading-6 text-slate-300">Un unico punto di partenza per consultare il calendario, leggere le quote Sisal disponibili e verificare se i dati sono abbastanza solidi. Se non c’è evidenza, la piattaforma non suggerisce una giocata.</p>
        <div className="mt-6 flex flex-wrap gap-3">
          <Link to="/matches" className="rounded-xl bg-cyan-400 px-5 py-3 text-sm font-bold text-slate-950 transition hover:bg-cyan-300">Esplora le partite <span aria-hidden="true">→</span></Link>
          <Link to="/quotes" className="rounded-xl border border-slate-600 bg-slate-900/60 px-5 py-3 text-sm font-semibold text-white transition hover:border-cyan-400/60">Consulta le quote</Link>
          <Link to="/settings" className="rounded-xl border border-slate-700 px-4 py-3 text-sm font-medium text-slate-300 transition hover:border-slate-500">Stato delle fonti</Link>
        </div>
      </div>
      <div className="mt-8 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded-2xl border border-white/10 bg-black/20 p-4"><p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">Partite in calendario</p><p className="mt-2 text-3xl font-bold text-white">{calendar.items?.length ?? '—'}</p></div>
        <div className="rounded-2xl border border-white/10 bg-black/20 p-4"><p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">Prossime da seguire</p><p className="mt-2 text-3xl font-bold text-white">{matches.length}</p></div>
        <div className="rounded-2xl border border-white/10 bg-black/20 p-4"><p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">Quote Sisal via aggregatore</p><p className="mt-2 text-3xl font-bold text-white">{status.stored_data?.odds_snapshots_sisal_aggregated ?? '—'}</p></div>
        <div className="rounded-2xl border border-white/10 bg-black/20 p-4"><p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">Stato calendario</p><p className="mt-2 text-sm font-bold text-cyan-200">{dataMode}</p></div>
      </div>
    </section>

    {error && <div role="alert" className="rounded-xl border border-amber-800/70 bg-amber-950/30 p-4 text-sm text-amber-200">{error}</div>}
    {statusError && <div role="status" className="rounded-xl border border-amber-900/50 bg-amber-950/20 p-3 text-xs text-amber-200">{statusError}</div>}

    <section className="grid gap-4 lg:grid-cols-[1.5fr_1fr]">
      <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-5 sm:p-6">
        <div className="flex items-center justify-between gap-3"><div><p className="text-[10px] font-bold uppercase tracking-[.18em] text-slate-500">Calendario</p><h2 className="mt-1 text-xl font-bold text-white">Le prossime partite</h2></div><Link to="/matches" className="text-xs font-semibold text-cyan-300 hover:text-cyan-200">Tutte le partite →</Link></div>
        <div className="mt-5 divide-y divide-slate-800">
          {loading && !calendar.items?.length ? <p className="py-8 text-center text-sm text-slate-500">Caricamento calendario…</p> : matches.map(match => <article key={match.id} className="flex items-center gap-3 py-4 first:pt-0 last:pb-0">
            <div className="w-16 shrink-0 text-center"><p className="text-xs font-bold uppercase text-cyan-300">{timeLabel(match.kickoff)}</p><p className="mt-1 text-[10px] text-slate-500">{dateLabel(match.kickoff)}</p></div>
            <Link to={`/dossier?matchId=${match.id}`} className="min-w-0 flex-1 rounded-lg focus-visible:outline focus-visible:outline-2 focus-visible:outline-cyan-400"><p className="truncate text-sm font-semibold text-white">{match.home_team} <span className="font-normal text-slate-500">vs</span> {match.away_team}</p><p className="mt-1 truncate text-[11px] text-slate-500">{match.competition || match.competition_code || 'Competizione non indicata'}</p></Link>
            <Link to={`/dossier?matchId=${match.id}`} className="shrink-0 text-xs font-semibold text-cyan-300 hover:text-cyan-200">Analizza →</Link>
          </article>)}
          {!loading && !matches.length && <div className="py-8 text-center"><p className="text-sm font-semibold text-slate-300">Nessuna partita disponibile</p><p className="mt-1 text-xs text-slate-500">Controlla il calendario completo o lo stato delle fonti.</p><Link to="/settings" className="mt-3 inline-block text-xs font-semibold text-cyan-300">Verifica le fonti →</Link></div>}
        </div>
      </div>
      <div className="space-y-4">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-5">
          <p className="text-[10px] font-bold uppercase tracking-[.18em] text-slate-500">Come usare la piattaforma</p>
          <ol className="mt-4 space-y-4">
            <li className="flex gap-3"><span className="grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-cyan-400/10 text-xs font-bold text-cyan-300">1</span><div><p className="text-sm font-semibold text-white">Scegli una partita</p><p className="mt-1 text-xs leading-5 text-slate-500">Consulta calendario e dettagli dell’incontro.</p></div></li>
            <li className="flex gap-3"><span className="grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-cyan-400/10 text-xs font-bold text-cyan-300">2</span><div><p className="text-sm font-semibold text-white">Controlla le informazioni</p><p className="mt-1 text-xs leading-5 text-slate-500">Forma, contesto e quote sono mostrati solo se disponibili.</p></div></li>
            <li className="flex gap-3"><span className="grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-cyan-400/10 text-xs font-bold text-cyan-300">3</span><div><p className="text-sm font-semibold text-white">Valuta senza forzare</p><p className="mt-1 text-xs leading-5 text-slate-500">Se modello o dati non sono validati, il risultato corretto è NO BET.</p></div></li>
          </ol>
        </div>
        <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-5">
          <div className="flex items-center justify-between gap-2"><p className="text-sm font-semibold text-white">Stato delle analisi</p><span className={scannerReady ? 'rounded-full bg-emerald-950 px-2.5 py-1 text-[10px] font-bold text-emerald-300' : 'rounded-full bg-amber-950 px-2.5 py-1 text-[10px] font-bold text-amber-300'}>{scannerReady ? 'Disponibile' : 'Non abilitato'}</span></div>
          <p className="mt-2 text-xs leading-5 text-slate-400">{scannerReady ? 'I controlli di abilitazione risultano superati. Verifica comunque ogni singola analisi.' : 'Lo scanner resta disattivato finché dati, quote e modelli non superano i controlli richiesti. Puoi consultare comunque partite e prezzi osservati.'}</p>
          <Link to="/historical" className="mt-3 inline-block text-xs font-semibold text-cyan-300">Vedi validazione e storico →</Link>
        </div>
      </div>
    </section>

    <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-800 pt-4">
      <p className="text-[11px] text-slate-600">Campionati mostrati in base alla copertura effettiva del calendario, con priorità alle cinque principali leghe europee. Quote: feed aggregato con filtro Sisal, quando disponibili.</p>
      <button onClick={() => void refresh()} disabled={loading} className="rounded-lg border border-slate-700 px-3 py-2 text-xs font-semibold text-slate-300 hover:border-cyan-500/60 hover:text-white disabled:opacity-50">{loading ? 'Aggiornamento…' : '↻ Aggiorna dati'}</button>
    </div>
  </div>;
}
