import React, { useCallback, useEffect, useState } from 'react';
import { getHealth, getCalendar, getValueScanner, getDataStatus, probeLiveData } from '../services/api';

type MatchResponse = { items?: unknown[]; data_mode?: string; warning?: string; message?: string };
type ScannerResponse = { items?: unknown[]; status?: string; message?: string };
type ProviderProbe = { status?: string; message?: string; source?: string; matches_received?: number; matches_persisted?: number; quotes_received?: number; snapshots_saved?: number; unchanged_or_invalid_skipped?: number; rate_limit_remaining?: number; rate_limit_reset?: string; requested_date?: string; requested_date_to?: string; coverage_note?: string; license_notice?: string };
type ProbeResponse = { checked_at?: string; cooldown_seconds?: number; fixtures_and_results?: ProviderProbe; sisal_odds?: ProviderProbe };
type DataStatus = {
  generated_at?: string; data_mode?: string;
  providers?: Record<string, { provider?: string; status?: string; credential_configured?: boolean; coverage?: string; coverage_note?: string }>;
  stored_data?: { matches?: number; historical_matches?: number; odds_snapshots_total?: number; odds_snapshots_last_24h?: number; odds_snapshots_marked_stale?: number; latest_odds_observation_at?: string | null; odds_sources?: { source: string; records: number }[] };
  capabilities?: { provider_reachability_verified?: boolean; value_scanner_enabled?: boolean; model_predictions_validated?: boolean; note?: string };
  warnings?: string[];
};
type HealthResponse = { status?: string; authentication_configured?: boolean; data_mode?: string; live_match_provider?: boolean; live_odds_provider?: boolean; value_scanner_enabled?: boolean; dixon_coles_fitted?: boolean };

const Status = ({ ok, label, detail }: { ok: boolean; label: string; detail: string }) => (
  <div className="flex items-start justify-between gap-3 border-b border-gray-800 py-3 last:border-0">
    <div><div className="text-sm font-medium text-gray-200">{label}</div><div className="mt-1 text-xs text-gray-500">{detail}</div></div>
    <span className={`shrink-0 rounded-full px-2.5 py-1 text-xs font-semibold ${ok ? 'bg-emerald-950 text-emerald-300' : 'bg-amber-950 text-amber-300'}`}>{ok ? 'Configurato' : 'Non attivo'}</span>
  </div>
);
const ProbeState = ({ label, result }: { label: string; result?: ProviderProbe }) => {
  const status = result?.status ?? 'not_checked';
  const ok = status === 'reachable';
  const tone = ok ? 'text-emerald-300' : status === 'error' ? 'text-red-300' : 'text-amber-300';
  return <div className="rounded-lg border border-gray-800 bg-gray-950/60 p-3">
    <div className="flex flex-wrap items-center justify-between gap-2"><strong className="text-sm text-gray-200">{label}</strong><span className={`text-xs font-semibold uppercase ${tone}`}>{status === 'reachable' ? 'Raggiungibile' : status === 'error' ? 'Errore' : status === 'skipped' ? 'Saltato' : 'Non verificato'}</span></div>
    <p className="mt-2 text-xs text-gray-400">{result?.message ?? result?.coverage_note ?? 'Nessun controllo live eseguito in questa sessione.'}</p>
    {result && <div className="mt-3 grid grid-cols-2 gap-2 text-xs">
      {result.matches_received !== undefined && <div><span className="text-gray-500">Partite ricevute</span><strong className="ml-2 text-gray-200">{result.matches_received}</strong></div>}
      {result.matches_persisted !== undefined && <div><span className="text-gray-500">Partite salvate</span><strong className="ml-2 text-gray-200">{result.matches_persisted}</strong></div>}
      {result.quotes_received !== undefined && <div><span className="text-gray-500">Quote ricevute</span><strong className="ml-2 text-gray-200">{result.quotes_received}</strong></div>}
      {result.snapshots_saved !== undefined && <div><span className="text-gray-500">Nuovi snapshot</span><strong className="ml-2 text-gray-200">{result.snapshots_saved}</strong></div>}
      {result.unchanged_or_invalid_skipped !== undefined && <div><span className="text-gray-500">Invariati / scartati</span><strong className="ml-2 text-gray-200">{result.unchanged_or_invalid_skipped}</strong></div>}
      {result.rate_limit_remaining !== undefined && <div><span className="text-gray-500">Quota residua</span><strong className="ml-2 text-gray-200">{result.rate_limit_remaining}</strong></div>}
    </div>}
    {result?.license_notice && <p className="mt-2 text-[11px] leading-4 text-amber-300">{result.license_notice}</p>}
  </div>;
};

const Dashboard = () => {
  const [matchData, setMatchData] = useState<MatchResponse>({});
  const [scannerData, setScannerData] = useState<ScannerResponse>({});
  const [health, setHealth] = useState<HealthResponse>({});
  const [dataStatus, setDataStatus] = useState<DataStatus>({});
  const [probe, setProbe] = useState<ProbeResponse | null>(null);
  const [errors, setErrors] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [probing, setProbing] = useState(false);
  const [probeError, setProbeError] = useState('');
  const [lastChecked, setLastChecked] = useState<Date | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true); setErrors([]);
    const [healthResult, matchesResult, scannerResult, statusResult] = await Promise.allSettled([getHealth(), getCalendar(7), getValueScanner(), getDataStatus()]);
    const nextErrors: string[] = [];
    if (healthResult.status === 'fulfilled') setHealth(healthResult.value.data);
    else { const reason = healthResult.reason; const status = reason?.response?.status; const detail = reason?.response?.data?.detail ?? reason?.message ?? 'errore di rete o CORS'; nextErrors.push(`Health check non raggiungibile${status ? ' (HTTP ' + status + ')' : ''}: ${detail}`); }
    if (matchesResult.status === 'fulfilled') setMatchData(matchesResult.value.data);
    else nextErrors.push(matchesResult.reason?.response?.data?.detail ?? 'Impossibile recuperare il calendario.');
    if (scannerResult.status === 'fulfilled') setScannerData(scannerResult.value.data);
    else nextErrors.push('Stato del Value Scanner non disponibile.');
    if (statusResult.status === 'fulfilled') setDataStatus(statusResult.value.data);
    else nextErrors.push('Diagnostica dettagliata delle fonti non disponibile.');
    setErrors(nextErrors); setLastChecked(new Date()); setLoading(false);
  }, []);

  const runProbe = async () => {
    setProbing(true); setProbeError('');
    try {
      const result = await probeLiveData();
      setProbe(result.data);
      await refresh();
    } catch (error: any) {
      const status = error?.response?.status;
      const retryAfter = error?.response?.headers?.['retry-after'];
      const detail = error?.response?.data?.detail;
      setProbeError(status === 429
        ? `Controllo già eseguito. ${detail ?? (retryAfter ? `Riprova tra ${retryAfter} secondi.` : 'Attendi il cooldown di 15 minuti.')}`
        : detail ?? error?.message ?? 'Controllo provider non riuscito.');
    } finally { setProbing(false); }
  };

  useEffect(() => { void refresh(); }, [refresh]);
  const matchCount = matchData.items?.length ?? 0;
  const scannerReady = health.value_scanner_enabled === true && scannerData.status === 'READY';
  const providerConfigured = health.live_match_provider === true;
  const oddsConfigured = health.live_odds_provider === true;
  const probeAt = probe?.checked_at ? new Date(probe.checked_at).toLocaleString('it-IT') : '';

  return <div className="space-y-6">
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div><p className="text-xs font-semibold uppercase tracking-[0.18em] text-blue-400">Control room</p><h1 className="mt-2 text-2xl font-bold">Betting Intelligence</h1><p className="mt-1 text-sm text-gray-400">Monitoraggio fonti, copertura e affidabilità operativa.</p></div>
      <div className="flex items-center gap-3">{lastChecked && <span className="text-xs text-gray-500">Ultimo controllo: {lastChecked.toLocaleTimeString('it-IT')}</span>}<button onClick={() => void refresh()} disabled={loading || probing} className="rounded-lg border border-gray-700 px-3 py-2 text-sm font-medium text-gray-200 hover:bg-gray-800 disabled:opacity-50">{loading ? 'Controllo…' : 'Aggiorna stato'}</button></div>
    </div>

    {errors.length > 0 && <div role="alert" className="rounded-xl border border-red-900 bg-red-950/30 p-4 text-sm text-red-300">{errors.map(error => <p key={error}>{error}</p>)}</div>}

    <section className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <div className="rounded-xl border border-gray-800 bg-gray-900/70 p-4"><div className="text-xs uppercase tracking-wide text-gray-500">Partite nei prossimi 7 giorni</div><div className="mt-2 text-3xl font-semibold tabular-nums">{matchCount}</div><div className="mt-1 text-xs text-gray-500">Calendario restituito dalla fonte live</div></div>
      <div className="rounded-xl border border-gray-800 bg-gray-900/70 p-4"><div className="text-xs uppercase tracking-wide text-gray-500">Modalità dati</div><div className="mt-2 text-3xl font-semibold">{matchData.data_mode ?? health.data_mode ?? '—'}</div><div className="mt-1 text-xs text-gray-500">Modalità dichiarata dal backend</div></div>
      <div className="rounded-xl border border-gray-800 bg-gray-900/70 p-4"><div className="text-xs uppercase tracking-wide text-gray-500">Value Scanner</div><div className="mt-2 text-2xl font-semibold">{scannerReady ? 'Pronto' : 'Disattivato'}</div><div className="mt-1 text-xs text-gray-500">Nessuna opportunità mostrata come verificata senza validazione</div></div>
      <div className="rounded-xl border border-gray-800 bg-gray-900/70 p-4"><div className="text-xs uppercase tracking-wide text-gray-500">Modello statistico</div><div className="mt-2 text-2xl font-semibold">{health.dixon_coles_fitted ? 'Addestrato' : 'Non disponibile'}</div><div className="mt-1 text-xs text-gray-500">Addestramento non equivale a calibrazione o validazione fuori campione</div></div>
    </section>

    <section className="rounded-xl border border-blue-900/60 bg-blue-950/15 p-5">
      <div className="flex flex-wrap items-start justify-between gap-3"><div className="max-w-3xl"><p className="text-xs font-semibold uppercase tracking-wider text-blue-300">Diagnostica attiva · chiamate reali</p><h2 className="mt-1 text-base font-semibold text-white">Verifica e sincronizza i provider</h2><p className="mt-1 text-xs leading-5 text-gray-400">Esegue un controllo esplicito su calendario e feed quote, salva solo osservazioni valide e aggiornate e mostra gli esiti restituiti dai provider. Non parte alcun polling automatico.</p></div><button onClick={() => void runProbe()} disabled={probing || loading} className="rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50">{probing ? 'Verifica in corso…' : '▶ Verifica fonti live'}</button></div>
      {probeError && <p role="alert" className="mt-3 rounded-lg border border-red-900 bg-red-950/30 p-3 text-xs text-red-300">{probeError}</p>}
      {probe && <><div className="mt-3 text-[11px] text-gray-500">Ultima prova: {probeAt} · intervallo minimo tra prove: 15 minuti</div><div className="mt-3 grid gap-3 md:grid-cols-2"><ProbeState label="Calendario e risultati · football-data.org" result={probe.fixtures_and_results}/><ProbeState label="Quote · feed ODSS configurato per Sisal" result={probe.sisal_odds}/></div></>}
      {!probe && <p className="mt-3 text-xs text-gray-500">Nessuna prova live eseguita in questa sessione. Le credenziali configurate non vengono considerate una verifica di raggiungibilità.</p>}
    </section>

    <section className="rounded-xl border border-gray-800 bg-gray-900/50 p-5">
      <div className="flex flex-wrap items-center justify-between gap-2"><div><h2 className="text-base font-semibold">Copertura dati effettiva</h2><p className="mt-1 text-xs text-gray-500">Conteggi persistiti nel database, distinti dalle sole credenziali configurate.</p></div><span className="text-xs text-gray-500">{dataStatus.generated_at ? new Date(dataStatus.generated_at).toLocaleString('it-IT') : 'Diagnostica non disponibile'}</span></div>
      <div className="mt-4 grid grid-cols-2 gap-3 xl:grid-cols-4">{[['Partite', dataStatus.stored_data?.matches], ['Archivio storico', dataStatus.stored_data?.historical_matches], ['Snapshot quote', dataStatus.stored_data?.odds_snapshots_total], ['Quote ultime 24h', dataStatus.stored_data?.odds_snapshots_last_24h], ['Quote obsolete', dataStatus.stored_data?.odds_snapshots_marked_stale]].map(([label, value]) => <div key={String(label)} className="rounded-lg border border-gray-800 bg-gray-950/60 p-3"><div className="text-xs text-gray-500">{label}</div><div className="mt-1 text-2xl font-semibold tabular-nums">{typeof value === 'number' ? value.toLocaleString('it-IT') : '—'}</div></div>)}</div>
      {dataStatus.stored_data?.latest_odds_observation_at && <p className="mt-3 text-xs text-gray-500">Ultima osservazione quote: {new Date(dataStatus.stored_data.latest_odds_observation_at).toLocaleString('it-IT')}</p>}
      {dataStatus.stored_data?.odds_sources?.length ? <div className="mt-3 flex flex-wrap gap-2">{dataStatus.stored_data.odds_sources.map(item => <span key={item.source} className="rounded-full border border-gray-700 px-3 py-1 text-xs text-gray-400">{item.source}: {item.records.toLocaleString('it-IT')}</span>)}</div> : null}
      {dataStatus.warnings?.length ? <div className="mt-4 space-y-2">{dataStatus.warnings.map((warning, index) => <p key={index} className="rounded-lg border border-amber-900/60 bg-amber-950/20 px-3 py-2 text-xs text-amber-200">{warning}</p>)}</div> : <p className="mt-3 text-xs text-emerald-300">Nessun avviso operativo restituito dal backend.</p>}
      <p className="mt-3 text-xs text-gray-500">{dataStatus.capabilities?.note ?? 'La configurazione delle credenziali non prova la raggiungibilità dei provider.'}</p>
    </section>

    <section className="grid gap-4 lg:grid-cols-2">
      <div className="rounded-xl border border-gray-800 bg-gray-900/50 p-5"><h2 className="text-base font-semibold">Stato delle integrazioni</h2><p className="mt-1 text-xs text-gray-500">La presenza delle credenziali non garantisce che il servizio esterno risponda.</p><div className="mt-3"><Status ok={health.status === 'ok'} label="Backend API" detail={health.status === 'ok' ? 'Health endpoint raggiungibile' : 'Health endpoint non confermato'}/><Status ok={health.authentication_configured === true} label="Autenticazione" detail="Protezione della sessione applicativa"/><Status ok={providerConfigured} label="Football-data.org" detail="Credenziale configurata per il calendario live"/><Status ok={oddsConfigured} label="ODSS odds feed" detail="Credenziale configurata per il recupero quote"/><Status ok={health.value_scanner_enabled === true} label="Value Scanner" detail="Abilitazione subordinata a dati e modello verificati"/></div></div>
      <div className="rounded-xl border border-gray-800 bg-gray-900/50 p-5"><h2 className="text-base font-semibold">Qualità e limiti attuali</h2><div className="mt-3 space-y-3 text-sm text-gray-300">{(matchData.warning || matchData.message) && <p className="rounded-lg bg-amber-950/30 p-3 text-amber-200">{matchData.warning ?? matchData.message}</p>}{scannerData.message && <p className="rounded-lg bg-gray-800 p-3 text-gray-300">{scannerData.message}</p>}<ul className="list-disc space-y-2 pl-5 text-gray-400"><li>Il feed ODSS è un aggregatore indipendente: non è un'API ufficiale Sisal.</li><li>Le quote storiche documentano i movimenti, ma non certificano da sole un vantaggio.</li><li>Le previsioni restano disattivate finché mapping, dati storici e calibrazione non superano test fuori campione.</li></ul></div></div>
    </section>
  </div>;
};
export default Dashboard;
