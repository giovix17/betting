import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { getCalendar, getDataStatus } from '../services/api';

type MatchItem = {
  id: number; competition?: string; competition_code?: string; kickoff?: string;
  home_team: string; away_team: string; status?: string; home_score?: number | null;
  away_score?: number | null; is_stale?: boolean; source?: string;
};
type MatchResponse = { items?: MatchItem[]; data_mode?: string; warning?: string; message?: string; source?: string; is_stale?: boolean };
type DataStatus = {
  data_mode?: string;
  stored_data?: { matches?: number; odds_snapshots_sisal_direct?: number; odds_snapshots_sisal_aggregated?: number };
  capabilities?: { provider_reachability_verified?: boolean; model_predictions_validated?: boolean; value_scanner_enabled?: boolean; note?: string };
  warnings?: string[];
};

const dateValue = (value?: string) => {
  if (!value) return null;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
};
const dateLabel = (value?: string) => {
  const date = dateValue(value);
  return date ? new Intl.DateTimeFormat('it-IT', { weekday: 'short', day: '2-digit', month: 'short', timeZone: 'Europe/Rome' }).format(date) : 'Data da verificare';
};
const timeLabel = (value?: string) => {
  const date = dateValue(value);
  return date ? new Intl.DateTimeFormat('it-IT', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Rome' }).format(date) : '—';
};
const isFinished = (status?: string) => ['FINISHED', 'AWARDED', 'CANCELLED'].includes((status || '').toUpperCase());

function StateLine({ label, ok, positive, detail }: { label: string; ok: boolean; positive?: boolean; detail: string }) {
  const good = positive ? ok : !ok;
  return <div className="flex items-start gap-3 border-b border-slate-800 py-3 last:border-0">
    <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${good ? 'bg-emerald-400' : 'bg-amber-400'}`} />
    <div className="min-w-0"><p className="text-sm font-medium text-slate-200">{label}</p><p className="mt-0.5 text-xs leading-5 text-slate-500">{detail}</p></div>
    <span className={`ml-auto shrink-0 text-[11px] font-semibold ${good ? 'text-emerald-300' : 'text-amber-300'}`}>{good ? 'OK' : 'Attenzione'}</span>
  </div>;
}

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
    else setStatusError('Stato fonti non disponibile: la qualità dei dati non può essere confermata.');
    setLoading(false);
  }, []);
  useEffect(() => { void refresh(); }, [refresh]);

  const matches = useMemo(() => (calendar.items || []).filter(match => !isFinished(match.status))
    .sort((a,b) => (a.kickoff || '').localeCompare(b.kickoff || '')).slice(0, 8), [calendar]);
  const sourceVerified = status.capabilities?.provider_reachability_verified === true;
  const predictionsValidated = status.capabilities?.model_predictions_validated === true;
  const officialSisal = status.stored_data?.odds_snapshots_sisal_direct ?? 0;
  const calendarLabel = calendar.is_stale || calendar.data_mode === 'STALE_CACHE' ? 'Cache non aggiornata'
    : calendar.data_mode === 'LIVE' ? 'Calendario disponibile'
    : calendar.data_mode === 'DISABLED' ? 'Fonte non attiva'
    : calendar.data_mode === 'MOCK' ? 'Dati demo' : 'Non verificato';

  return <div className="space-y-7">
    <section className="flex flex-wrap items-end justify-between gap-4">
      <div><p className="eyebrow">Match centre</p><h2 className="page-title">Le partite, senza rumore.</h2><p className="mt-2 max-w-2xl text-sm text-slate-400">Seleziona un incontro, consulta le evidenze e verifica la qualità delle informazioni prima di prendere qualsiasi decisione.</p></div>
      <button onClick={() => void refresh()} disabled={loading} className="btn-secondary">{loading ? 'Aggiornamento…' : '↻ Aggiorna'}</button>
    </section>

    {(error || statusError || calendar.warning || calendar.message) && <div role="status" className="rounded-xl border border-amber-800/60 bg-amber-950/20 px-4 py-3 text-sm text-amber-200">{error || statusError || calendar.warning || calendar.message}</div>}

    <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4"><p className="text-[11px] font-medium uppercase tracking-wide text-slate-500">Calendario</p><p className="mt-2 text-lg font-semibold text-white">{calendarLabel}</p><p className="mt-1 text-xs text-slate-500">{calendar.items?.length ?? 0} incontri restituiti</p></div>
      <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4"><p className="text-[11px] font-medium uppercase tracking-wide text-slate-500">Fonti live</p><p className={`mt-2 text-lg font-semibold ${sourceVerified ? 'text-emerald-300' : 'text-amber-300'}`}>{sourceVerified ? 'Verificate' : 'Non verificate'}</p><p className="mt-1 text-xs text-slate-500">Raggiungibilità provider</p></div>
      <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4"><p className="text-[11px] font-medium uppercase tracking-wide text-slate-500">Quote ufficiali Sisal</p><p className="mt-2 text-lg font-semibold text-white">{officialSisal.toLocaleString('it-IT')}</p><p className="mt-1 text-xs text-slate-500">{officialSisal > 0 ? 'Osservazioni first-party' : 'Non disponibili · aggregatore separato'}</p></div>
      <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4"><p className="text-[11px] font-medium uppercase tracking-wide text-slate-500">Modelli</p><p className={`mt-2 text-lg font-semibold ${predictionsValidated ? 'text-emerald-300' : 'text-amber-300'}`}>{predictionsValidated ? 'Validati' : 'Non validati'}</p><p className="mt-1 text-xs text-slate-500">Nessun segnale automatico senza validazione</p></div>
    </section>

    <section className="grid gap-5 xl:grid-cols-[minmax(0,1.7fr)_minmax(280px,.8fr)]">
      <div className="overflow-hidden rounded-2xl border border-slate-800 bg-slate-900/40">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 px-5 py-4">
          <div><p className="eyebrow">Prossimi 7 giorni</p><h3 className="mt-1 text-lg font-semibold text-white">Calendario partite</h3></div>
          <Link to="/matches" className="text-xs font-semibold text-cyan-300 hover:text-cyan-200">Tutte le partite →</Link>
        </div>
        <div className="divide-y divide-slate-800">
          {loading && !calendar.items?.length ? <p className="px-5 py-10 text-center text-sm text-slate-500">Caricamento calendario…</p> : matches.map(match => <article key={match.id} className="flex items-center gap-3 px-5 py-4 transition hover:bg-slate-800/30">
            <div className="w-16 shrink-0 text-center"><p className="text-xs font-semibold text-cyan-300">{timeLabel(match.kickoff)}</p><p className="mt-1 text-[10px] capitalize text-slate-500">{dateLabel(match.kickoff)}</p></div>
            <div className="min-w-0 flex-1"><p className="truncate text-sm font-semibold text-white">{match.home_team} <span className="font-normal text-slate-500">vs</span> {match.away_team}</p><p className="mt-1 truncate text-[11px] text-slate-500">{match.competition || match.competition_code || 'Competizione non indicata'}</p></div>
            <Link to={`/dossier?matchId=${match.id}`} className="shrink-0 rounded-lg border border-slate-700 px-3 py-2 text-xs font-semibold text-slate-200 transition hover:border-cyan-400 hover:text-cyan-200">Analizza</Link>
          </article>)}
          {!loading && !matches.length && <div className="px-5 py-12 text-center"><p className="text-sm font-semibold text-slate-300">Nessuna partita disponibile</p><p className="mt-1 text-xs text-slate-500">Non ci sono incontri nel periodo selezionato o il calendario non è raggiungibile.</p><Link to="/matches" className="mt-3 inline-block text-xs font-semibold text-cyan-300">Apri calendario completo →</Link></div>}
        </div>
      </div>

      <aside className="space-y-4">
        <section className="rounded-2xl border border-slate-800 bg-slate-900/40 p-5">
          <p className="eyebrow">Affidabilità</p><h3 className="mt-1 text-lg font-semibold text-white">Prima le evidenze</h3>
          <div className="mt-3">
            <StateLine label="Fonti dati" ok={sourceVerified} positive detail={sourceVerified ? 'Almeno un provider ha superato la verifica di raggiungibilità.' : 'Le credenziali configurate non bastano: serve una verifica live riuscita.'} />
            <StateLine label="Previsioni" ok={predictionsValidated} positive detail={predictionsValidated ? 'I controlli di validazione risultano superati.' : 'I modelli non hanno ancora superato i controlli richiesti.'} />
            <StateLine label="Quote ufficiali" ok={officialSisal > 0} positive detail={officialSisal > 0 ? 'Sono presenti osservazioni da fonte ufficiale.' : 'Le quote aggregate non vengono presentate come prezzi ufficiali Sisal.'} />
          </div>
          <Link to="/settings" className="mt-4 inline-flex text-xs font-semibold text-cyan-300 hover:text-cyan-200">Diagnostica fonti →</Link>
        </section>
        <section className="rounded-2xl border border-slate-800 bg-slate-900/40 p-5">
          <p className="eyebrow">Strumenti</p><h3 className="mt-1 text-lg font-semibold text-white">Approfondisci</h3>
          <div className="mt-4 space-y-2">
            <Link to="/historical" className="flex items-center justify-between rounded-lg border border-slate-800 px-3 py-3 text-sm text-slate-300 hover:border-slate-600 hover:text-white">Storico e validazione <span>→</span></Link>
            <Link to="/intelligence" className="flex items-center justify-between rounded-lg border border-slate-800 px-3 py-3 text-sm text-slate-300 hover:border-slate-600 hover:text-white">Qualità dei dati <span>→</span></Link>
            <Link to="/bet-ledger" className="flex items-center justify-between rounded-lg border border-slate-800 px-3 py-3 text-sm text-slate-300 hover:border-slate-600 hover:text-white">Registro personale <span>→</span></Link>
          </div>
        </section>
      </aside>
    </section>
    <p className="text-[11px] leading-5 text-slate-600">La disponibilità di una quota o di una statistica non ne certifica accuratezza, aggiornamento o giocabilità. Il sistema privilegia l'assenza di segnale quando le evidenze non sono sufficienti.</p>
  </div>;
}
