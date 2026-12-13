import React, { useCallback, useEffect, useState } from 'react';
import { getHealth, getReadiness, getCalendar, getValueScanner, getDataStatus } from '../services/api';

type MatchResponse = {
  items?: unknown[];
  data_mode?: string;
  warning?: string;
  message?: string;
};

type ScannerResponse = {
  items?: unknown[];
  status?: string;
  message?: string;
};

type DataStatus = {
  generated_at?: string;
  data_mode?: string;
  providers?: Record<string, { provider?: string; status?: string; credential_configured?: boolean; coverage?: string; coverage_note?: string }>;
  stored_data?: { matches?: number; historical_matches?: number; odds_snapshots_total?: number; odds_snapshots_last_24h?: number; odds_snapshots_marked_stale?: number; latest_odds_observation_at?: string | null; odds_sources?: { source: string; records: number }[] };
  capabilities?: { provider_reachability_verified?: boolean; value_scanner_enabled?: boolean; model_predictions_validated?: boolean; note?: string };
  warnings?: string[];
};

type ReadinessResponse = { status?: string; database?: string };

type HealthResponse = {
  status?: string;
  authentication_configured?: boolean;
  data_mode?: string;
  live_match_provider?: boolean;
  live_odds_provider?: boolean;
  value_scanner_enabled?: boolean;
  dixon_coles_fitted?: boolean;
};

const Status = ({ ok, label, detail }: { ok: boolean; label: string; detail: string }) => (
  <div className="flex items-start justify-between gap-3 border-b border-gray-800 py-3 last:border-0">
    <div>
      <div className="text-sm font-medium text-gray-200">{label}</div>
      <div className="mt-1 text-xs text-gray-500">{detail}</div>
    </div>
    <span className={`shrink-0 rounded-full px-2.5 py-1 text-xs font-semibold ${ok ? 'bg-emerald-950 text-emerald-300' : 'bg-amber-950 text-amber-300'}`}>
      {ok ? 'Configurato' : 'Non attivo'}
    </span>
  </div>
);

const Dashboard = () => {
  const [matchData, setMatchData] = useState<MatchResponse>({});
  const [scannerData, setScannerData] = useState<ScannerResponse>({});
  const [health, setHealth] = useState<HealthResponse>({});
  const [readiness, setReadiness] = useState<ReadinessResponse>({});
  const [dataStatus, setDataStatus] = useState<DataStatus>({});
  const [errors, setErrors] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [lastChecked, setLastChecked] = useState<Date | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setErrors([]);
    const [healthResult, readinessResult, matchesResult, scannerResult, statusResult] = await Promise.allSettled([
      getHealth(),
      getReadiness(),
      getCalendar(7),
      getValueScanner(),
      getDataStatus(),
    ]);
    const nextErrors: string[] = [];

    if (healthResult.status === 'fulfilled') setHealth(healthResult.value.data);
    else {
      const reason = healthResult.reason;
      const status = reason?.response?.status;
      const detail = reason?.response?.data?.detail ?? reason?.message ?? 'errore di rete o CORS';
      nextErrors.push(`Health check non raggiungibile${status ? ' (HTTP ' + status + ')' : ''}: ${detail}`);
    }

    if (readinessResult.status === 'fulfilled') setReadiness(readinessResult.value.data);\n    else setReadiness({ status: 'unavailable', database: 'unavailable' });\n\n    if (matchesResult.status === 'fulfilled') setMatchData(matchesResult.value.data);
    else nextErrors.push(matchesResult.reason?.response?.data?.detail ?? 'Impossibile recuperare il calendario.');

    if (scannerResult.status === 'fulfilled') setScannerData(scannerResult.value.data);
    else nextErrors.push('Stato del Value Scanner non disponibile.');

    if (statusResult.status === 'fulfilled') setDataStatus(statusResult.value.data);
    else nextErrors.push('Diagnostica dettagliata delle fonti non disponibile.');
    setErrors(nextErrors);
    setLastChecked(new Date());
    setLoading(false);
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);

  const matchCount = matchData.items?.length ?? 0;
  const scannerReady = health.value_scanner_enabled === true && scannerData.status === 'READY';
  const providerConfigured = health.live_match_provider === true;
  const oddsConfigured = health.live_odds_provider === true;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-blue-400">Control room</p>
          <h1 className="mt-2 text-2xl font-bold">Betting Intelligence</h1>
          <p className="mt-1 text-sm text-gray-400">Monitoraggio fonti, copertura e affidabilità operativa.</p>
        </div>
        <div className="flex items-center gap-3">
          {lastChecked && <span className="text-xs text-gray-500">Ultimo controllo: {lastChecked.toLocaleTimeString('it-IT')}</span>}
          <button onClick={() => void refresh()} disabled={loading} className="rounded-lg border border-gray-700 px-3 py-2 text-sm font-medium text-gray-200 hover:bg-gray-800 disabled:opacity-50">
            {loading ? 'Controllo…' : 'Aggiorna stato'}
          </button>
        </div>
      </div>

      {errors.length > 0 && (
        <div role="alert" className="rounded-xl border border-red-900 bg-red-950/30 p-4 text-sm text-red-300">
          {errors.map(error => <p key={error}>{error}</p>)}
        </div>
      )}

      <section className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <div className="rounded-xl border border-gray-800 bg-gray-900/70 p-4">
          <div className="text-xs uppercase tracking-wide text-gray-500">Partite nei prossimi 7 giorni</div>
          <div className="mt-2 text-3xl font-semibold tabular-nums">{matchCount}</div>
          <div className="mt-1 text-xs text-gray-500">Calendario restituito dalla fonte live</div>
        </div>
        <div className="rounded-xl border border-gray-800 bg-gray-900/70 p-4">
          <div className="text-xs uppercase tracking-wide text-gray-500">Modalità dati</div>
          <div className="mt-2 text-3xl font-semibold">{matchData.data_mode ?? health.data_mode ?? '—'}</div>
          <div className="mt-1 text-xs text-gray-500">Modalità dichiarata dal backend</div>
        </div>
        <div className="rounded-xl border border-gray-800 bg-gray-900/70 p-4">
          <div className="text-xs uppercase tracking-wide text-gray-500">Value Scanner</div>
          <div className="mt-2 text-2xl font-semibold">{scannerReady ? 'Pronto' : 'Disattivato'}</div>
          <div className="mt-1 text-xs text-gray-500">Nessuna opportunità mostrata come verificata senza validazione</div>
        </div>
        <div className="rounded-xl border border-gray-800 bg-gray-900/70 p-4">
          <div className="text-xs uppercase tracking-wide text-gray-500">Modello statistico</div>
          <div className="mt-2 text-2xl font-semibold">{health.dixon_coles_fitted ? 'Addestrato' : 'Non disponibile'}</div>
          <div className="mt-1 text-xs text-gray-500">Addestramento non equivale a calibrazione o validazione fuori campione</div>
        </div>
      </section>

      <section className="rounded-xl border border-gray-800 bg-gray-900/50 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div><h2 className="text-base font-semibold">Copertura dati effettiva</h2><p className="mt-1 text-xs text-gray-500">Conteggi persistiti nel database, distinti dalle sole credenziali configurate.</p></div>
          <span className="text-xs text-gray-500">{dataStatus.generated_at ? new Date(dataStatus.generated_at).toLocaleString('it-IT') : 'Diagnostica non disponibile'}</span>
        </div>
        <div className="mt-4 grid grid-cols-2 gap-3 xl:grid-cols-4">
          {[
            ['Partite', dataStatus.stored_data?.matches],
            ['Archivio storico', dataStatus.stored_data?.historical_matches],
            ['Snapshot quote', dataStatus.stored_data?.odds_snapshots_total],
            ['Quote ultime 24h', dataStatus.stored_data?.odds_snapshots_last_24h],\n            ['Quote obsolete', dataStatus.stored_data?.odds_snapshots_marked_stale],
          ].map(([label, value]) => <div key={String(label)} className="rounded-lg border border-gray-800 bg-gray-950/60 p-3"><div className="text-xs text-gray-500">{label}</div><div className="mt-1 text-2xl font-semibold tabular-nums">{typeof value === 'number' ? value.toLocaleString('it-IT') : '—'}</div></div>)}
        </div>
        {dataStatus.warnings?.length ? <div className="mt-4 space-y-2">{dataStatus.warnings.map((warning, index) => <p key={index} className="rounded-lg border border-amber-900/60 bg-amber-950/20 px-3 py-2 text-xs text-amber-200">{warning}</p>)}</div> : <p className="mt-3 text-xs text-emerald-300">Nessun avviso operativo restituito dal backend.</p>}
        <div className="mt-3 flex flex-wrap gap-x-5 gap-y-2 text-xs text-gray-500">\n          <span>Ultima osservazione quote: {dataStatus.stored_data?.latest_odds_observation_at ? new Date(dataStatus.stored_data.latest_odds_observation_at).toLocaleString('it-IT') : 'nessuna registrata'}</span>\n          <span>Database: {readiness.database === 'connected' ? 'connesso' : 'non verificato'}</span>\n        </div>\n        <p className="mt-3 text-xs text-gray-500">{dataStatus.capabilities?.note ?? 'La configurazione delle credenziali non prova la raggiungibilità dei provider.'}</p>
      </section>

      <section className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-xl border border-gray-800 bg-gray-900/50 p-5">
          <h2 className="text-base font-semibold">Stato delle integrazioni</h2>
          <p className="mt-1 text-xs text-gray-500">La presenza delle credenziali non garantisce che il servizio esterno risponda.</p>
          <div className="mt-3">
            <Status ok={health.status === 'ok'} label="Backend API" detail={health.status === 'ok' ? 'Health endpoint raggiungibile' : 'Health endpoint non confermato'} />\n            <Status ok={readiness.status === 'ready' && readiness.database === 'connected'} label="Database" detail={readiness.database === 'connected' ? 'Connessione database verificata in tempo reale' : 'Connessione database non verificata: controlla /ready e DATABASE_URL'} />
            <Status ok={health.authentication_configured === true} label="Autenticazione" detail="Protezione della sessione applicativa" />
            <Status ok={providerConfigured} label="Football-data.org" detail="Credenziale configurata per il calendario live" />
            <Status ok={oddsConfigured} label="ODSS odds feed" detail="Credenziale configurata per il recupero quote" />
            <Status ok={health.value_scanner_enabled === true} label="Value Scanner" detail="Abilitazione subordinata a dati e modello verificati" />
          </div>
        </div>

        <div className="rounded-xl border border-gray-800 bg-gray-900/50 p-5">
          <h2 className="text-base font-semibold">Qualità e limiti attuali</h2>
          <div className="mt-3 space-y-3 text-sm text-gray-300">
            {(matchData.warning || matchData.message) && <p className="rounded-lg bg-amber-950/30 p-3 text-amber-200">{matchData.warning ?? matchData.message}</p>}
            {scannerData.message && <p className="rounded-lg bg-gray-800 p-3 text-gray-300">{scannerData.message}</p>}
            <ul className="list-disc space-y-2 pl-5 text-gray-400">
              <li>Le quote ODSS sono un feed aggregato: origine e bookmaker vanno letti separatamente.</li>
              <li>Le quote storiche vengono salvate per supportare analisi dei movimenti, non per certificare da sole un vantaggio.</li>
              <li>Le previsioni restano disattivate finché mapping, dati storici e calibrazione non superano test fuori campione.</li>
            </ul>
          </div>
        </div>
      </section>
    </div>
  );
};

export default Dashboard;
