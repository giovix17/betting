import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, RefreshCw, Clock3, ShieldCheck, ShieldAlert, CalendarDays, Activity, CircleDot } from 'lucide-react';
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

function IntegrityRow({ label, ok, detail }: { label: string; ok: boolean; detail: string }) {
  return <div className="integrity-row">
    <span className={ok ? 'integrity-icon integrity-ok' : 'integrity-icon integrity-warn'}>{ok ? <ShieldCheck size={16} /> : <ShieldAlert size={16} />}</span>
    <div className="min-w-0"><strong>{label}</strong><p>{detail}</p></div>
    <span className={ok ? 'integrity-state integrity-state-ok' : 'integrity-state'}>{ok ? 'Verificato' : 'Non verificato'}</span>
  </div>;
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
    else setStatusError('Stato delle fonti non verificabile.');
    setLoading(false);
  }, []);
  useEffect(() => { void refresh(); }, [refresh]);

  const upcoming = useMemo(() => (calendar.items || []).filter(match => !finished(match.status) && dateOf(match.kickoff))
    .sort((a,b) => (a.kickoff || '').localeCompare(b.kickoff || '')).slice(0, 8), [calendar]);
  const todayCount = upcoming.filter(match => dayKey(match.kickoff) === todayKey()).length;
  const sourceOk = status.capabilities?.provider_reachability_verified === true;
  const modelOk = status.capabilities?.model_predictions_validated === true;
  const directOdds = status.stored_data?.odds_snapshots_sisal_direct ?? 0;
  const stale = calendar.is_stale === true || calendar.data_mode === 'STALE_CACHE';
  const dateNow = new Intl.DateTimeFormat('it-IT', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'Europe/Rome' }).format(new Date());

  return <div className="dashboard-page">
    <section className="dashboard-heading">
      <div><p className="eyebrow">IL TUO CENTRO OPERATIVO <span>·</span> {dateNow}</p><h2 className="page-title">Il calcio, letto con metodo.</h2><p className="dashboard-intro">Calendario, dossier e mercato in un unico flusso. Le informazioni non verificate restano dichiarate come tali.</p></div>
      <div className="dashboard-actions"><Link to="/matches" className="btn-primary">Esplora le partite <ArrowRight size={16} /></Link><button onClick={() => void refresh()} disabled={loading} className="btn-secondary"><RefreshCw size={15} className={loading ? 'animate-spin' : ''} /> Aggiorna</button></div>
    </section>
    {(error || statusError || calendar.warning || calendar.message) && <div role="status" className="notice-warning">{error || statusError || calendar.warning || calendar.message}</div>}
    {stale && <div role="status" className="notice-warning">Calendario in cache: verifica data e orario sulla fonte prima di utilizzare queste informazioni.</div>}

    <section className="dashboard-kpis" aria-label="Riepilogo operativo">
      <div><span><CalendarDays size={15} /> Partite oggi</span><strong>{loading ? '—' : todayCount}</strong><small>nel calendario disponibile</small></div>
      <div><span><Clock3 size={15} /> Prossimi incontri</span><strong>{loading ? '—' : upcoming.length}</strong><small>finestra di 7 giorni</small></div>
      <div><span><Activity size={15} /> Quote Sisal dirette</span><strong>{loading ? '—' : directOdds.toLocaleString('it-IT')}</strong><small>osservazioni first-party archiviate</small></div>
    </section>

    <section className="dashboard-main-grid">
      <div className="dashboard-agenda">
        <div className="dashboard-section-heading"><div><p className="eyebrow">PROGRAMMA</p><h3>Prossime partite</h3></div><Link to="/matches">Apri calendario <ArrowRight size={14} /></Link></div>
        <div className="dashboard-match-list">
          {loading && !calendar.items?.length && <p className="dashboard-empty">Caricamento calendario…</p>}
          {!loading && !upcoming.length && <div className="dashboard-empty"><CircleDot size={22} /><strong>Nessuna partita disponibile</strong><span>Non ci sono incontri nel periodo restituito dalla fonte.</span><Link to="/matches">Controlla il calendario</Link></div>}
          {upcoming.map(match => <article key={match.id} className="dashboard-match">
            <div className="dashboard-match-clock"><strong>{timeLabel(match.kickoff)}</strong><span>{dateLabel(match.kickoff)}</span></div>
            <div className="dashboard-match-teams"><strong>{match.home_team}</strong><span>vs</span><strong>{match.away_team}</strong><small>{match.competition || match.competition_code || 'Competizione non indicata'}</small></div>
            <Link to={'/dossier?matchId=' + match.id} aria-label={'Apri dossier ' + match.home_team + ' - ' + match.away_team} className="dashboard-match-open"><ArrowRight size={17} /></Link>
          </article>)}
        </div>
      </div>
      <aside className="dashboard-integrity">
        <div className="dashboard-section-heading"><div><p className="eyebrow">CONTROLLO FONTI</p><h3>Integrità dei dati</h3></div><Link to="/settings" aria-label="Apri diagnostica"><ArrowRight size={16} /></Link></div>
        <IntegrityRow label="Provider live" ok={sourceOk} detail={sourceOk ? 'Raggiungibilità verificata.' : 'Connessione non verificata.'} />
        <IntegrityRow label="Modello predittivo" ok={modelOk} detail={modelOk ? 'Validazione disponibile.' : 'Probabilità non abilitate all’uso operativo.'} />
        <IntegrityRow label="Quote Sisal first-party" ok={directOdds > 0} detail={directOdds > 0 ? directOdds.toLocaleString('it-IT') + ' osservazioni dirette.' : 'Nessuna osservazione diretta archiviata.'} />
        <p className="dashboard-integrity-note">Le quote aggregate non equivalgono a quote ufficiali Sisal. Il Value Scanner resta protetto finché dati e modello non superano i controlli.</p>
      </aside>
    </section>
    <section className="dashboard-workflow"><span>IL FLUSSO</span><Link to="/matches"><b>01</b> Trova la partita <ArrowRight size={14} /></Link><Link to="/dossier"><b>02</b> Leggi il dossier <ArrowRight size={14} /></Link><Link to="/quotes"><b>03</b> Confronta il mercato <ArrowRight size={14} /></Link><Link to="/bet-ledger"><b>04</b> Valuta i risultati <ArrowRight size={14} /></Link></section>
  </div>;
}
