import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { getCalendar, getDataStatus } from '../services/api';

type MatchItem = { id: number; competition?: string; competition_code?: string; kickoff?: string; home_team: string; away_team: string; status?: string };
type CalendarResponse = { items?: MatchItem[]; data_mode?: string; source?: string; is_stale?: boolean; warning?: string; message?: string };
type DataStatus = { capabilities?: { provider_reachability_verified?: boolean; model_predictions_validated?: boolean }; stored_data?: { odds_snapshots_sisal_direct?: number } };

const dateOf = (value?: string) => { if (!value) return null; const date = new Date(value); return Number.isNaN(date.getTime()) ? null : date; };
const dayKey = (value?: string) => { const date = dateOf(value); return date ? new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Rome', year: 'numeric', month: '2-digit', day: '2-digit' }).format(date) : 'unknown'; };
const dateLabel = (value?: string) => { const date = dateOf(value); return date ? new Intl.DateTimeFormat('it-IT', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'Europe/Rome' }).format(date) : 'Data da verificare'; };
const timeLabel = (value?: string) => { const date = dateOf(value); return date ? new Intl.DateTimeFormat('it-IT', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Rome' }).format(date) : '—'; };
const finished = (status?: string) => ['FINISHED', 'AWARDED', 'CANCELLED'].includes((status || '').toUpperCase());
const todayKey = () => dayKey(new Date().toISOString());

function StatusItem({ label, ok, detail }: { label: string; ok: boolean; detail: string }) {
  return <div className="flex items-start gap-3 border-b border-slate-800/80 py-3 last:border-0"><span className={'mt-1.5 h-2 w-2 shrink-0 rounded-full ' + (ok ? 'bg-lime-300' : 'bg-amber-400')} /><div><p className="text-sm font-medium text-slate-200">{label}</p><p className="mt-1 text-xs leading-5 text-slate-500">{detail}</p></div></div>;
}

export default function Dashboard() {
  const [calendar, setCalendar] = useState<CalendarResponse>({});
  const [status, setStatus] = useState<DataStatus>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [statusError, setStatusError] = useState('');
  const refresh = useCallback(async () => {
    setLoading(true); setError(''); setStatusError('');
    const [calendarResult, statusResult] = await Promise.allSettled([getCalendar(7), getDataStatus()]);
    if (calendarResult.status === 'fulfilled') setCalendar(calendarResult.value.data);
    else setError(calendarResult.reason?.response?.data?.detail || calendarResult.reason?.message || 'Calendario non disponibile.');
    if (statusResult.status === 'fulfilled') setStatus(statusResult.value.data);
    else setStatusError('Non è stato possibile verificare lo stato delle fonti.');
    setLoading(false);
  }, []);
  useEffect(() => { void refresh(); }, [refresh]);

  const upcoming = useMemo(() => (calendar.items || []).filter(match => !finished(match.status) && dateOf(match.kickoff))
    .sort((a,b) => (a.kickoff || '').localeCompare(b.kickoff || '')).slice(0, 7), [calendar]);
  const todayCount = upcoming.filter(match => dayKey(match.kickoff) === todayKey()).length;
  const sourceOk = status.capabilities?.provider_reachability_verified === true;
  const modelOk = status.capabilities?.model_predictions_validated === true;
  const directOdds = status.stored_data?.odds_snapshots_sisal_direct ?? 0;
  const stale = calendar.is_stale === true || calendar.data_mode === 'STALE_CACHE';
  const dateNow = new Intl.DateTimeFormat('it-IT', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'Europe/Rome' }).format(new Date());

  return <div className="space-y-7">
    <section className="flex flex-wrap items-end justify-between gap-4">
      <div><p className="eyebrow">Matchday workspace · {dateNow}</p><h2 className="page-title">Buona sera.</h2><p className="mt-2 max-w-2xl text-sm text-slate-400">Tutte le informazioni operative sulle partite, senza segnali forzati e senza confondere dati osservati e previsioni.</p></div>
      <div className="flex gap-2"><Link to="/matches" className="btn-secondary">Cerca partite</Link><button onClick={() => void refresh()} disabled={loading} className="btn-primary">{loading ? 'Aggiornamento…' : 'Aggiorna'}</button></div>
    </section>
    {(error || statusError || calendar.warning || calendar.message) && <div role="status" className="notice-warning">{error || statusError || calendar.warning || calendar.message}</div>}
    {stale && <div role="status" className="notice-warning">Il calendario proviene da una copia non aggiornata. Verifica gli orari prima di utilizzare queste informazioni.</div>}
    <section className="workspace-overview-strip">
      <div><span>Partite oggi</span><strong>{loading ? '—' : todayCount}</strong></div>
      <div><span>Prossime 7 partite</span><strong>{loading ? '—' : upcoming.length}</strong></div>
      <div><span>Fonti verificate</span><strong className={sourceOk ? 'text-lime-300' : 'text-amber-300'}>{sourceOk ? 'Sì' : 'No'}</strong></div>
      <div><span>Modello validato</span><strong className={modelOk ? 'text-lime-300' : 'text-amber-300'}>{modelOk ? 'Sì' : 'No'}</strong></div>
    </section>
    <section className="grid gap-5 xl:grid-cols-[minmax(0,1.65fr)_minmax(290px,.75fr)]">
      <div className="workspace-surface overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800/80 px-5 py-4"><div><p className="eyebrow">Agenda</p><h3 className="mt-1 text-lg font-semibold text-white">Prossimi incontri</h3></div><Link to="/matches" className="text-xs font-semibold text-lime-300 hover:text-lime-200">Calendario completo →</Link></div>
        <div className="divide-y divide-slate-800/70">
          {loading && !calendar.items?.length && <p className="px-5 py-12 text-center text-sm text-slate-500">Caricamento partite…</p>}
          {!loading && !upcoming.length && <div className="px-5 py-12 text-center"><p className="font-semibold text-slate-200">Nessun incontro disponibile</p><p className="mt-1 text-xs text-slate-500">Il calendario non contiene partite nel periodo richiesto.</p><Link to="/matches" className="mt-3 inline-block text-xs text-lime-300">Apri il calendario →</Link></div>}
          {upcoming.map(match => <article key={match.id} className="workspace-match-row">
            <div className="workspace-match-time"><strong>{timeLabel(match.kickoff)}</strong><span>{dateLabel(match.kickoff)}</span></div>
            <div className="min-w-0 flex-1"><p className="truncate text-sm font-semibold text-white">{match.home_team}<span className="mx-2 text-slate-600">—</span>{match.away_team}</p><p className="mt-1 truncate text-xs text-slate-500">{match.competition || match.competition_code || 'Competizione non indicata'}</p></div>
            <Link to={'/dossier?matchId=' + match.id} className="workspace-row-action">Apri analisi <span>↗</span></Link>
          </article>)}
        </div>
      </div>
      <aside className="space-y-4">
        <section className="workspace-surface p-5"><p className="eyebrow">Data integrity</p><h3 className="mt-1 text-lg font-semibold text-white">Affidabilità operativa</h3>
          <div className="mt-3">
            <StatusItem label="Connessione provider" ok={sourceOk} detail={sourceOk ? 'Almeno una fonte ha superato una verifica live.' : 'La raggiungibilità delle fonti non è stata verificata.'} />
            <StatusItem label="Probabilità del modello" ok={modelOk} detail={modelOk ? 'La validazione risulta disponibile.' : 'Non usare probabilità non validate per stimare il valore.'} />
            <StatusItem label="Quote ufficiali Sisal" ok={directOdds > 0} detail={directOdds > 0 ? directOdds.toLocaleString('it-IT') + ' osservazioni first-party archiviate.' : 'Nessuna osservazione first-party. Le quote aggregate restano distinte.'} />
          </div>
          <Link to="/settings" className="mt-4 inline-flex text-xs font-semibold text-lime-300">Dettagli fonti e diagnostica →</Link>
        </section>
        <section className="workspace-surface p-5"><p className="eyebrow">Flusso di lavoro</p><h3 className="mt-1 text-lg font-semibold text-white">Da dove iniziare</h3>
          <div className="mt-4 space-y-2"><Link to="/matches" className="workspace-quick-link"><span>01</span><strong>Trova una partita</strong><b>→</b></Link><Link to="/dossier" className="workspace-quick-link"><span>02</span><strong>Esamina il dossier</strong><b>→</b></Link><Link to="/quotes" className="workspace-quick-link"><span>03</span><strong>Controlla il mercato</strong><b>→</b></Link></div>
        </section>
      </aside>
    </section>
    <p className="text-[11px] leading-5 text-slate-600">Le quote aggregate non sono conferme di giocabilità presso Sisal. Il Value Scanner resta bloccato finché non sono disponibili dati e modelli sufficientemente validati.</p>
  </div>;
}
