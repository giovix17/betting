import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, RefreshCw, ShieldCheck, CalendarDays, Database, DownloadCloud, Activity, CircleDot } from 'lucide-react';
import { getStoredCalendar, getDataStatus, probeLiveData } from '../services/api';

type MatchItem = { id: number; competition?: string; competition_code?: string; kickoff?: string; home_team: string; away_team: string; status?: string; source?: string };
type CalendarResponse = { items?: MatchItem[]; data_mode?: string; source?: string; is_stale?: boolean; warning?: string; message?: string; latest_source_updated_at?: string | null };
type Provider = { provider?: string; status?: string; credential_configured?: boolean; coverage?: string; coverage_note?: string; license_note?: string };
type DataStatus = {
 data_mode?: string;
 providers?: { fixtures_and_results?: Provider; pre_match_dossier?: Provider; sisal_odds?: Provider; pitchapi?: Provider };
 stored_data?: { matches?: number; historical_matches?: number; odds_snapshots_total?: number; odds_snapshots_last_24h?: number; odds_snapshots_sisal_direct?: number; odds_snapshots_sisal_aggregated?: number; latest_fixture_source_update_at?: string | null; latest_odds_observation_at?: string | null };
 capabilities?: { provider_reachability_verified?: boolean; model_predictions_validated?: boolean };
 warnings?: string[];
};
type ProbeReport = { checked_at?: string; fixtures_and_results?: any; sisal_odds?: any };

const dateOf = (value?: string) => { if (!value) return null; const date = new Date(value); return Number.isNaN(date.getTime()) ? null : date; };
const dayKey = (value?: string) => { const date = dateOf(value); return date ? new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Rome', year: 'numeric', month: '2-digit', day: '2-digit' }).format(date) : 'unknown'; };
const dateLabel = (value?: string) => { const date = dateOf(value); return date ? new Intl.DateTimeFormat('it-IT', { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'Europe/Rome' }).format(date) : 'Data n/d'; };
const timeLabel = (value?: string) => { const date = dateOf(value); return date ? new Intl.DateTimeFormat('it-IT', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Rome' }).format(date) : '—'; };
const finished = (status?: string) => ['FINISHED', 'AWARDED', 'CANCELLED'].includes((status || '').toUpperCase());
const todayKey = () => dayKey(new Date().toISOString());
const statusText = (provider?: Provider) => {
 if (!provider) return 'Non configurato';
 if (provider.status === 'reachable') return 'Raggiungibile';
 if (provider.status === 'configured_not_probed') return 'Configurato · da verificare';
 if (provider.status === 'configured_but_mode_disabled') return 'Configurato · modalità disattivata';
 if (provider.status === 'missing_credentials') return 'Credenziali mancanti';
 if (provider.status === 'disabled') return 'Disattivato';
 if (provider.status === 'error') return 'Errore provider';
 if (provider.status === 'cooldown') return 'In attesa · limite 15 min';
 if (provider.status === 'not_requested') return 'Non richiesto';
 if (provider.status === 'not_implemented') return 'Non implementato';
 if (provider.status === 'blocked_licensing') return 'Bloccato · licenza';
 return provider.status || 'Non verificato';
};
const statusTone = (provider?: Provider) => provider?.status === 'reachable' ? 'status-good' : provider?.status === 'error' || provider?.status === 'missing_credentials' ? 'status-bad' : 'status-warn';
const fmtDate = (value?: string | null) => { if (!value) return 'Mai'; const date = new Date(value); return Number.isNaN(date.getTime()) ? 'n/d' : date.toLocaleString('it-IT', { dateStyle: 'short', timeStyle: 'short', timeZone: 'Europe/Rome' }); };

function ProviderRow({ title, provider, detail }: { title: string; provider?: Provider; detail: string }) {
 return <div className="provider-row">
  <span className={'provider-dot ' + statusTone(provider)} />
  <div className="min-w-0 flex-1"><strong>{title}</strong><p>{detail}</p></div>
  <span className={'provider-state ' + statusTone(provider)}>{statusText(provider)}</span>
 </div>;
}

export default function Dashboard() {
 const [calendar, setCalendar] = useState<CalendarResponse>({});
 const [status, setStatus] = useState<DataStatus>({});
 const [loading, setLoading] = useState(true);
 const [probing, setProbing] = useState(false);
 const [error, setError] = useState('');
 const [probeReport, setProbeReport] = useState<ProbeReport | null>(null);
 const [lastChecked, setLastChecked] = useState('');

 const refresh = useCallback(async () => {
  setLoading(true); setError('');
  const [calendarResult, statusResult] = await Promise.allSettled([getStoredCalendar(14), getDataStatus()]);
  if (calendarResult.status === 'fulfilled') setCalendar(calendarResult.value.data);
  else setError(calendarResult.reason?.response?.data?.detail || calendarResult.reason?.message || 'Archivio partite non raggiungibile.');
  if (statusResult.status === 'fulfilled') setStatus(statusResult.value.data);
  else setError(current => current ? current + ' · Stato fonti non disponibile.' : 'Stato delle fonti non disponibile.');
  setLastChecked(new Date().toLocaleTimeString('it-IT'));
  setLoading(false);
 }, []);
 useEffect(() => { void refresh(); }, [refresh]);

 const fixturesProvider = status.providers?.fixtures_and_results;
 const oddsProvider = status.providers?.sisal_odds;
 const canAcquireFixtures = status.data_mode === 'LIVE' && fixturesProvider?.credential_configured === true;
 const canAcquireOdds = oddsProvider?.credential_configured === true;
 const canAcquire = canAcquireFixtures || canAcquireOdds;
 const upcoming = useMemo(() => (calendar.items || []).filter(match => !finished(match.status) && dateOf(match.kickoff))
  .sort((a,b) => (a.kickoff || '').localeCompare(b.kickoff || '')).slice(0, 8), [calendar]);
 const todayCount = upcoming.filter(match => dayKey(match.kickoff) === todayKey()).length;
 const directOdds = status.stored_data?.odds_snapshots_sisal_direct ?? 0;
 const aggregatedOdds = status.stored_data?.odds_snapshots_sisal_aggregated ?? 0;
 const quoteCount = status.stored_data?.odds_snapshots_total ?? 0;
 const historyCount = status.stored_data?.historical_matches ?? 0;
 const stale = calendar.is_stale === true;
 const dateNow = new Intl.DateTimeFormat('it-IT', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'Europe/Rome' }).format(new Date());

 const acquire = async () => {
  if (!canAcquire) return;
  setProbing(true); setError(''); setProbeReport(null);
  try {
   const result = await probeLiveData();
   setProbeReport(result.data);
   await refresh();
  } catch (e: any) {
   setError(e?.response?.data?.detail || e?.message || 'Acquisizione non riuscita.');
  } finally { setProbing(false); }
 };

 const fixtureReport = probeReport?.fixtures_and_results;
 const oddsReport = probeReport?.sisal_odds;
 const fixtureDetail = fixturesProvider?.coverage || 'Calendario e risultati secondo il piano del provider.';
 const oddsDetail = oddsProvider?.license_note || 'Quote Sisal fornite da un aggregatore indipendente, non da un endpoint ufficiale Sisal.';
 const noKeysMessage = !canAcquire
  ? 'Nessuna fonte live è pronta. Per le fixture servono FOOTBALL_DATA_API_KEY e DATA_MODE=LIVE; per le quote serve ODDS_API_KEY. Le chiavi vanno configurate solo nelle variabili d’ambiente del backend Render.'
  : null;

 return <div className="dashboard-page">
  <section className="dashboard-heading">
   <div><p className="eyebrow">FOOTBALL INTELLIGENCE · {dateNow}</p><h2 className="page-title">Centro operativo</h2><p className="dashboard-intro">Un flusso unico: partite, dossier, quote osservate e storico. Le acquisizioni live partono solo su richiesta; questo comando aggiorna fixture e quote e può consumare una richiesta del provider quote.</p></div>
   <div className="dashboard-actions">
    <button onClick={() => void refresh()} disabled={loading || probing} className="btn-secondary"><RefreshCw size={15} className={loading ? 'animate-spin' : ''}/> Ricarica archivio</button>
    <button onClick={() => void acquire()} disabled={!canAcquire || probing || loading} className="btn-primary"><DownloadCloud size={15}/> {probing ? 'Acquisizione…' : 'Aggiorna fonti configurate'}</button>
   </div>
  </section>
  {error && <div role="alert" className="notice-warning">{error}</div>}
  {stale && <div role="status" className="notice-warning">Le fixture archiviate non hanno un aggiornamento recente verificabile. Acquisisci nuove fonti prima di basarti sugli orari.</div>}
  {noKeysMessage && <div className="notice-warning"><strong>Fonti live non configurate.</strong> {noKeysMessage} <Link to="/settings" className="inline-link">Apri diagnostica</Link></div>}
  {probeReport && <section className="probe-report">
   <div><strong>Esito acquisizione</strong><span>{fmtDate(probeReport.checked_at)}</span></div>
   <div className="probe-report-grid">
    <div><small>Fixture · football-data.org</small><b>{fixtureReport?.status === 'reachable' ? String(fixtureReport.matches_persisted ?? 0) + ' salvate' : statusText({status:fixtureReport?.status})}</b><p>{fixtureReport?.message || fixtureReport?.coverage_note || (fixtureReport?.status === 'skipped' ? 'Non acquisito: modalità o credenziale non disponibile.' : '')}</p></div>
    <div><small>Quote etichettate Sisal · aggregatore indipendente</small><b>{oddsReport?.status === 'reachable' ? String(oddsReport.snapshots_saved ?? 0) + ' nuovi snapshot' : statusText({status:oddsReport?.status})}</b><p>{oddsReport?.message || oddsReport?.license_notice || (oddsReport?.status === 'skipped' ? 'Non acquisito: credenziale non configurata.' : '')}</p></div>
   </div>
  </section>}

  <section className="dashboard-kpis" aria-label="Riepilogo dati archiviati">
   <div><span><CalendarDays size={15}/> Partite oggi</span><strong>{loading ? '—' : todayCount}</strong><small>fixture nel database locale</small></div>
   <div><span><Database size={15}/> Fixture archiviate</span><strong>{loading ? '—' : (status.stored_data?.matches ?? 0).toLocaleString('it-IT')}</strong><small>record con fonte dichiarata</small></div>
   <div><span><Activity size={15}/> Quote osservate</span><strong>{loading ? '—' : quoteCount.toLocaleString('it-IT')}</strong><small>{directOdds.toLocaleString('it-IT')} dirette · {aggregatedOdds.toLocaleString('it-IT')} aggregate</small></div>
   <div><span><ShieldCheck size={15}/> Storico risultati</span><strong>{loading ? '—' : historyCount.toLocaleString('it-IT')}</strong><small>partite con risultato importato</small></div>
  </section>

  <section className="dashboard-main-grid">
   <div className="dashboard-agenda">
    <div className="dashboard-section-heading"><div><p className="eyebrow">CALENDARIO ARCHIVIATO</p><h3>Prossime partite</h3></div><Link to="/matches">Apri calendario <ArrowRight size={14}/></Link></div>
    <div className="dashboard-match-list">
     {loading && !calendar.items?.length && <p className="dashboard-empty">Lettura archivio…</p>}
     {!loading && !upcoming.length && <div className="dashboard-empty"><CircleDot size={22}/><strong>Nessuna fixture archiviata</strong><span>{calendar.message || 'Acquisisci le fixture dal provider per iniziare.'}</span><button className="btn-secondary" onClick={() => void acquire()} disabled={!canAcquire || probing}>Aggiorna fonti configurate</button></div>}
     {upcoming.map(match => <article key={match.id} className="dashboard-match">
      <div className="dashboard-match-clock"><strong>{timeLabel(match.kickoff)}</strong><span>{dateLabel(match.kickoff)}</span></div>
      <div className="dashboard-match-teams"><strong>{match.home_team}</strong><span>vs</span><strong>{match.away_team}</strong><small>{match.competition || match.competition_code || 'Competizione n/d'}</small></div>
      <Link to={'/dossier?matchId=' + match.id} aria-label={'Apri dossier ' + match.home_team + ' - ' + match.away_team} className="dashboard-match-open"><ArrowRight size={17}/></Link>
     </article>)}
    </div>
   </div>
   <aside className="dashboard-integrity">
    <div className="dashboard-section-heading"><div><p className="eyebrow">CONNESSIONI</p><h3>Stato delle fonti</h3></div><Link to="/settings" aria-label="Apri diagnostica"><ArrowRight size={16}/></Link></div>
    <ProviderRow title="Fixture e risultati" provider={fixturesProvider} detail={fixtureDetail}/>
    <ProviderRow title="Quote Sisal (aggregatore)" provider={oddsProvider} detail={oddsDetail}/>
    <ProviderRow title="Dossier avanzato" provider={status.providers?.pre_match_dossier} detail={status.providers?.pre_match_dossier?.coverage_note || 'Calendario, risultati, classifica e forma quando coperti.'}/>
    <div className="dashboard-integrity-note"><strong>Quote ufficiali Sisal:</strong> {directOdds > 0 ? String(directOdds) + ' osservazioni first-party identificate.' : 'nessuna osservazione first-party archiviata.'} I prezzi dell’aggregatore restano distinti e non sono presentati come feed ufficiale.</div>
    <div className="dashboard-integrity-foot">Ultimo controllo pagina: {lastChecked || '—'} · Ultimo aggiornamento fixture: {fmtDate(status.stored_data?.latest_fixture_source_update_at)} · Quote: {fmtDate(status.stored_data?.latest_odds_observation_at)}</div>
   </aside>
  </section>

  <section className="dashboard-workflow">
   <span>FLUSSO DI LAVORO</span>
   <Link to="/matches"><b>01</b> Cerca una partita <ArrowRight size={14}/></Link>
   <Link to="/dossier"><b>02</b> Esamina il dossier <ArrowRight size={14}/></Link>
   <Link to="/quotes"><b>03</b> Analizza le quote <ArrowRight size={14}/></Link>
   <Link to="/bet-ledger"><b>04</b> Registra e misura <ArrowRight size={14}/></Link>
   <Link to="/historical"><b>05</b> Valida lo storico <ArrowRight size={14}/></Link>
  </section>
 </div>;
}
