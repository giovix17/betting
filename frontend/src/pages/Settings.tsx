import React, { useEffect, useState } from 'react';
import { getDataStatus, getHealth, probeLiveData } from '../services/api';

type Health = {
  status?: string;
  authentication_configured?: boolean;
  data_mode?: string;
  live_match_provider?: boolean;
  live_odds_provider?: boolean;
  value_scanner_enabled?: boolean;
  dixon_coles_fitted?: boolean;
};

type DataStatus = {
  generated_at?: string;
  data_mode?: string;
  providers?: {
    fixtures_and_results?: { provider?: string; status?: string; coverage?: string; competitions_requested?: string[] };
    sisal_odds?: { provider?: string; status?: string; bookmakers_requested?: string[]; license_note?: string };
  };
  stored_data?: {
    matches?: number;
    historical_matches?: number;
    odds_snapshots_total?: number;
    odds_snapshots_last_24h?: number;
    odds_snapshots_marked_stale?: number;
    latest_odds_observation_at?: string | null;
    latest_match_kickoff_at?: string | null;
    odds_sources?: { source: string; records: number }[];
  };
  capabilities?: { provider_reachability_verified?: boolean; value_scanner_enabled?: boolean; bet_builder_enabled?: boolean; model_predictions_validated?: boolean; note?: string };
  warnings?: string[];
  last_probe?: any;
};

const statusLabel = (status?: string) => ({
  disabled: 'Disattivato',
  missing_credentials: 'Credenziali mancanti',
  configured_not_probed: 'Configurato · non verificato',
  configured_but_mode_disabled: 'Configurato · modalità disattivata',
  reachable: 'Raggiungibile · verificato',
}[status ?? ''] ?? 'Non disponibile');

const StatusRow = ({ label, value, detail }: { label: string; value: string; detail?: string }) => (
  <div className="flex flex-col gap-1 border-b border-slate-800 py-3 last:border-0 sm:flex-row sm:items-center sm:justify-between sm:gap-4">
    <div><div className="text-sm font-medium text-slate-200">{label}</div>{detail && <div className="mt-1 text-xs text-slate-500">{detail}</div>}</div>
    <strong className="text-sm text-slate-100">{value}</strong>
  </div>
);

const Metric = ({ label, value, detail }: { label: string; value: number | string; detail: string }) => (
  <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
    <div className="text-xs uppercase tracking-wide text-slate-500">{label}</div>
    <div className="mt-2 text-2xl font-semibold tabular-nums text-slate-100">{value}</div>
    <div className="mt-1 text-xs text-slate-500">{detail}</div>
  </div>
);

const formatDate = (value?: string | null) => value ? new Date(value).toLocaleString('it-IT') : 'Nessuna osservazione';

const Settings = () => {
  const [health, setHealth] = useState<Health>({});
  const [data, setData] = useState<DataStatus>({});
  const [error, setError] = useState('');
  const [checked, setChecked] = useState('');
  const [loading, setLoading] = useState(false);
  const [probing, setProbing] = useState(false);
  const [probeResult, setProbeResult] = useState<any>(null);

  const refresh = async () => {
    setError('');
    setLoading(true);
    try {
      const [healthResult, dataResult] = await Promise.all([getHealth(), getDataStatus()]);
      setHealth(healthResult.data);
      setData(dataResult.data);
      setChecked(new Date().toLocaleString('it-IT'));
    } catch (e: any) {
      setError(e?.response?.data?.detail ?? e?.message ?? 'Controllo dati non disponibile.');
    } finally {
      setLoading(false);
    }
  };

  const runProbe = async () => {
    setError('');
    setProbeResult(null);
    setProbing(true);
    try {
      const result = await probeLiveData();
      setProbeResult(result.data);
      await refresh();
    } catch (e: any) {
      setError(e?.response?.data?.detail ?? e?.message ?? 'Verifica live non riuscita.');
    } finally {
      setProbing(false);
    }
  };

  useEffect(() => { void refresh(); }, []);

  const stored = data.stored_data ?? {};
  const providers = data.providers ?? {};
  const capabilities = data.capabilities ?? {};

  return <div className="space-y-5">
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div><p className="eyebrow">System status</p><h1 className="page-title">Stato del sistema</h1><p className="mt-2 text-sm text-slate-400">Controllo configurazione, copertura e freschezza dei dati realmente salvati. Nessuna chiave segreta viene esposta.</p></div>
      <div className="flex flex-wrap gap-2">
        <button className="btn-secondary" onClick={() => void refresh()} disabled={loading || probing}>{loading ? 'Controllo…' : '↻ Aggiorna stato'}</button>
        <button className="btn-primary" onClick={() => void runProbe()} disabled={probing || loading}>{probing ? 'Verifica provider…' : '▶ Verifica e acquisisci dati live'}</button>
      </div>
    </div>

    {error && <p role="alert" className="rounded-xl border border-red-900 bg-red-950/30 p-3 text-sm text-red-300">{error}</p>}
    <p className="text-xs text-slate-500">La verifica esegue al massimo una richiesta per provider configurato e impone 15 minuti di pausa tra le prove, per proteggere le quote API. Le quote vengono salvate solo se nuove o modificate.</p>
    {probeResult && <section className="panel space-y-3"><h2 className="section-title">Esito ultima acquisizione</h2><div className="grid gap-3 sm:grid-cols-2">{(['fixtures_and_results', 'sisal_odds'] as const).map(key => { const item = probeResult[key] ?? {}; return <div key={key} className="rounded-lg border border-slate-800 p-3"><div className="text-sm font-semibold text-slate-200">{key === 'fixtures_and_results' ? 'Partite e risultati' : 'Quote Sisal (aggregatore)'}</div><div className={item.status === 'reachable' ? 'mt-1 text-sm text-emerald-300' : 'mt-1 text-sm text-amber-300'}>{item.status ?? '—'}</div><div className="mt-2 text-xs text-slate-400">{item.matches_received !== undefined ? item.matches_received + ' partite ricevute · ' + item.matches_persisted + ' salvate' : item.quotes_received !== undefined ? item.quotes_received + ' quote ricevute · ' + item.snapshots_saved + ' snapshot nuovi · ' + item.unchanged_or_invalid_skipped + ' invariati/non validi ignorati' : item.message ?? ''}</div>{item.http_status && <div className="mt-1 text-xs text-rose-300">HTTP {item.http_status}</div>}</div>; })}</div><p className="text-xs text-slate-500">Verifica eseguita: {probeResult.checked_at ? new Date(probeResult.checked_at).toLocaleString('it-IT') : '—'}. I provider possono rispondere correttamente anche con zero eventi disponibili nella data richiesta.</p></section>}

    <section className="grid grid-cols-2 gap-3 xl:grid-cols-4">
      <Metric label="Partite archiviate" value={stored.matches ?? '—'} detail="Record calendario nel database" />
      <Metric label="Storico verificato" value={stored.historical_matches ?? '—'} detail="Risultati importati con fonte" />
      <Metric label="Snapshot quote" value={stored.odds_snapshots_total ?? '—'} detail="Osservazioni persistite" />
      <Metric label="Quote ultime 24h" value={stored.odds_snapshots_last_24h ?? '—'} detail="Nuove osservazioni recenti" />
    </section>

    <section className="panel">
      <h2 className="section-title">Fonti dati e stato operativo</h2>
      <p className="mt-1 text-xs text-slate-500">“Configurato · non verificato” significa che la credenziale esiste, non che il provider sia raggiungibile o abbia restituito dati.</p>
      <div className="mt-3">
        <StatusRow label="Backend API" value={health.status === 'ok' ? 'Raggiungibile' : 'Non confermata'} />
        <StatusRow label={providers.fixtures_and_results?.provider ?? 'Football-data.org'} value={statusLabel(providers.fixtures_and_results?.status)} detail={providers.fixtures_and_results?.coverage} />
        <StatusRow label={providers.sisal_odds?.provider ?? 'Quote Sisal via aggregatore'} value={statusLabel(providers.sisal_odds?.status)} detail={(providers.sisal_odds?.bookmakers_requested ?? []).join(', ')} />
        <StatusRow label="Modalità dati" value={data.data_mode ?? health.data_mode ?? '—'} />
        <StatusRow label="Provider effettivamente verificati" value={capabilities.provider_reachability_verified ? 'Sì' : 'No'} />
        <StatusRow label="Value Scanner" value={capabilities.value_scanner_enabled ? 'Abilitato' : 'Disattivato'} />
        <StatusRow label="Bet Builder" value={capabilities.bet_builder_enabled ? 'Abilitato' : 'Disattivato'} />
        <StatusRow label="Previsioni validate" value={capabilities.model_predictions_validated ? 'Sì' : 'No'} />
      </div>
    </section>

    <section className="grid gap-4 lg:grid-cols-2">
      <div className="panel">
        <h2 className="section-title">Freschezza e provenienza</h2>
        <div className="mt-3 space-y-3 text-sm">
          <div><div className="text-slate-500">Ultima osservazione quote</div><div className="mt-1 font-medium text-slate-200">{formatDate(stored.latest_odds_observation_at)}</div></div>
          <div><div className="text-slate-500">Ultimo kickoff archiviato</div><div className="mt-1 font-medium text-slate-200">{formatDate(stored.latest_match_kickoff_at)}</div></div>
          <div><div className="text-slate-500">Snapshot marcati obsoleti</div><div className="mt-1 font-medium text-slate-200">{stored.odds_snapshots_marked_stale ?? '—'}</div></div>
          <div><div className="text-slate-500">Fonti degli snapshot</div>{(stored.odds_sources ?? []).length ? (stored.odds_sources ?? []).map(item => <div key={item.source} className="mt-1 flex justify-between gap-3 text-slate-300"><span>{item.source}</span><strong>{item.records}</strong></div>) : <div className="mt-1 text-slate-500">Nessuna fonte archiviata</div>}</div>
        </div>
      </div>
      <div className="panel">
        <h2 className="section-title">Avvisi e limiti</h2>
        <div className="mt-3 space-y-2">{(data.warnings ?? []).length ? (data.warnings ?? []).map((warning, index) => <p key={index} className="rounded-lg border border-amber-900/60 bg-amber-950/20 p-3 text-sm text-amber-200">{warning}</p>) : <p className="text-sm text-slate-400">Nessun avviso restituito.</p>}</div>
        <p className="mt-3 text-xs text-slate-500">{providers.sisal_odds?.license_note ?? 'Verificare sempre i termini del provider prima di condividere dati o segnali.'}</p>
        <p className="mt-3 text-xs text-slate-500">{capabilities.note}</p>
      </div>
    </section>

    <section className="panel">
      <h2 className="section-title">Gestione chiavi e sicurezza</h2>
      <p className="mt-2 text-sm text-slate-400">Le API key devono restare nelle variabili d'ambiente del servizio backend Render. Non inserirle qui, nel repository o in richieste di supporto. Per ruotarle, aggiorna il secret nel provider e poi la variabile sul backend.</p>
      <p className="mt-3 text-xs text-slate-500">Ultimo controllo: {checked || '—'}.</p>
    </section>
  </div>;
};

export default Settings;
