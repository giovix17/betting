import React, { useEffect, useState } from 'react';
import { getAiStatus, getDataStatus, getHealth, probeLiveData, analyzeWithAi } from '../services/api';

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
  provider_registry?: { id: string; name: string; category: string; status: string; credential_configured: boolean; enabled: boolean; last_checked_at?: string | null; capabilities: string[]; limitations: string }[];
  providers?: {
    fixtures_and_results?: { provider?: string; status?: string; coverage?: string; competitions_requested?: string[] };
    sisal_odds?: { provider?: string; status?: string; bookmakers_requested?: string[]; license_note?: string; quota_policy?: { daily_call_limit?: number; daily_calls_reserved?: number; monthly_call_limit?: number; monthly_calls_reserved?: number; automatic_polling?: boolean; shared_across_board_and_probe?: boolean } };
    pre_match_dossier?: { provider?: string; status?: string; coverage_note?: string; last_preflight?: { status?: string; message?: string; checked_at?: string }; quota_policy?: { cache_ttl_seconds?: number; automatic_polling?: boolean } };
    pitchapi?: { provider?: string; status?: string; coverage?: string; licensing_note?: string; quota_policy?: { application_daily_call_budget?: number; calls_reserved_per_dossier?: number; calls_reserved_today?: number; maximum_dossiers_by_application_budget?: number; automatic_polling?: boolean } };
  };
  stored_data?: {
    matches?: number;
    matches_with_source?: number;
    matches_with_source_timestamp?: number;
    latest_fixture_source_update_at?: string | null;
    fixture_sources?: { source: string | null; records: number }[];
    historical_matches?: number;
    odds_snapshots_total?: number;
    odds_snapshots_last_24h?: number;
    odds_snapshots_marked_stale?: number;
    odds_snapshots_sisal_direct?: number;
    odds_snapshots_sisal_aggregated?: number;
    odds_snapshots_sisal_derived?: number;
    odds_snapshots_sisal_unknown_country?: number;
    latest_odds_observation_at?: string | null;
    latest_match_kickoff_at?: string | null;
    odds_sources?: { source: string; records: number }[];
  };
  capabilities?: { provider_reachability_verified?: boolean; value_scanner_enabled?: boolean; bet_builder_enabled?: boolean; model_predictions_validated?: boolean; note?: string };
  warnings?: string[];
  league_coverage?: {
    competition: string; name: string; status: string;
    historical_matches: number; historical_seasons: { season: string; matches: number; from?: string; to?: string; distinct_sources: number }[];
    fixtures_stored: number; fixture_seasons: { season?: string; matches: number; from?: string; to?: string }[];
    quote_snapshots: number; latest_quote_at?: string | null;
  }[];
  historical_sources?: { source: string; records: number }[];
  unclassified_competition_records?: { historical_matches: number; fixtures: number };
  last_probe?: any;
};

const statusLabel = (status?: string) => ({
  disabled: 'Disattivato',
  missing_credentials: 'Credenziali mancanti',
  configured_not_probed: 'Configurato · non verificato',
  configured_but_mode_disabled: 'Configurato · modalità disattivata',
  error: 'Errore verifica provider',
  blocked_licensing: 'Bloccato · licenza betting da verificare',
  reachable: 'Raggiungibile · verificato',
  not_implemented: 'Non implementato',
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

const formatDate = (value?: string | null) => {
  if (!value) return 'Nessuna osservazione';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? 'Timestamp non valido' : date.toLocaleString('it-IT', { timeZone: 'Europe/Rome' });
};

const Settings = () => {
  const [health, setHealth] = useState<Health>({});
  const [data, setData] = useState<DataStatus>({});
  const [error, setError] = useState('');
  const [checked, setChecked] = useState('');
  const [loading, setLoading] = useState(false);
  const [probing, setProbing] = useState(false);
  const [probeResult, setProbeResult] = useState<any>(null);
  const [aiStatus, setAiStatus] = useState<any>({});
  const [aiQuestion, setAiQuestion] = useState('Analizza i fatti disponibili, separando evidenze, interpretazioni e informazioni mancanti.');
  const [aiContext, setAiContext] = useState('');
  const [aiResult, setAiResult] = useState<any>(null);
  const [aiLoading, setAiLoading] = useState(false);
  const [aiError, setAiError] = useState('');

  const refresh = async () => {
    setError('');
    setLoading(true);
    const results = await Promise.allSettled([getHealth(), getDataStatus(), getAiStatus()]);
    const labels = ['health backend', 'stato dati', 'stato AI'];
    const failures: string[] = [];
    results.forEach((result, index) => {
      if (result.status === 'fulfilled') {
        if (index === 0) setHealth(result.value.data);
        if (index === 1) setData(result.value.data);
        if (index === 2) setAiStatus(result.value.data);
      } else {
        const status = result.reason?.response?.status;
        failures.push(labels[index] + ': ' + (status ? 'HTTP ' + status : result.reason?.message ?? 'non raggiungibile'));
        if (index === 2) setAiStatus({ enabled: false, active_provider: null, providers: {}, daily_requests_used: 0, daily_request_limit: 10, unavailable: true });
      }
    });
    setError(failures.length ? 'Alcune sezioni non sono raggiungibili (' + failures.join('; ') + '). Le altre restano disponibili: verifica URL API e deploy backend.' : '');
    setChecked(new Date().toLocaleString('it-IT'));
    setLoading(false);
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

  const runAiAnalysis = async () => {
    setAiError('');
    setAiResult(null);
    setAiLoading(true);
    try {
      const result = await analyzeWithAi(aiQuestion, aiContext);
      setAiResult(result.data);
      setAiStatus((current: any) => ({ ...current, daily_requests_used: (current.daily_requests_used ?? 0) + (result.data.cached ? 0 : 1) }));
    } catch (e: any) {
      setAiError(e?.response?.data?.detail ?? e?.message ?? 'Analisi AI non riuscita.');
    } finally {
      setAiLoading(false);
    }
  };

  useEffect(() => { void refresh(); }, []);

  const stored = data.stored_data ?? {};
  const providers = data.providers ?? {};
  const capabilities = data.capabilities ?? {};
  const historicalSourceGroups = (data.historical_sources ?? []).reduce((groups, item) => {
    const name = item.source.replace(/\\s+sha256:[a-f0-9]+/i, '').trim();
    groups[name] = (groups[name] ?? 0) + item.records;
    return groups;
  }, {} as Record<string, number>);
  const backendOk = health.status === 'ok';
  const liveVerified = capabilities.provider_reachability_verified === true;
  const modelReady = capabilities.model_predictions_validated === true;

  return <div className="space-y-6">
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div><p className="eyebrow">Impostazioni</p><h1 className="page-title">Stato della piattaforma</h1><p className="mt-2 max-w-2xl text-sm text-slate-400">Una sintesi chiara delle fonti, della copertura e delle funzioni realmente disponibili.</p></div>
      <div className="flex flex-wrap gap-2">
        <button className="btn-secondary" onClick={() => void refresh()} disabled={loading || probing}>{loading ? 'Controllo…' : '↻ Aggiorna stato'}</button>
        <button className="btn-primary" onClick={() => void runProbe()} disabled={probing || loading}>{probing ? 'Verifica provider…' : '▶ Verifica e acquisisci fixture + quote'}</button>
      </div>
    </div>

    {error && <p role="alert" className="rounded-xl border border-red-900 bg-red-950/30 p-3 text-sm text-red-300">{error}</p>}
    <section className="grid gap-3 sm:grid-cols-3">
      <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4"><p className="text-[11px] uppercase tracking-wide text-slate-500">Backend</p><p className={`mt-2 text-lg font-semibold ${backendOk ? 'text-emerald-300' : 'text-amber-300'}`}>{backendOk ? 'Raggiungibile' : 'Non raggiungibile'}</p></div>
      <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4"><p className="text-[11px] uppercase tracking-wide text-slate-500">Fonti live</p><p className={`mt-2 text-lg font-semibold ${liveVerified ? 'text-emerald-300' : 'text-amber-300'}`}>{liveVerified ? 'Verificate' : 'Non verificate'}</p></div>
      <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4"><p className="text-[11px] uppercase tracking-wide text-slate-500">Modelli</p><p className={`mt-2 text-lg font-semibold ${modelReady ? 'text-emerald-300' : 'text-amber-300'}`}>{modelReady ? 'Validati' : 'Non validati'}</p></div>
    </section>
    <p className="text-xs text-slate-500">Le verifiche live consumano quota API. Il sistema limita le richieste e applica una pausa di 15 minuti tra i controlli.</p>
    {probeResult && <section className="panel space-y-3"><h2 className="section-title">Esito ultima acquisizione</h2><div className="grid gap-3 sm:grid-cols-2">{(['fixtures_and_results', 'sisal_odds'] as const).map(key => { const item = probeResult[key] ?? {}; const label = key === 'fixtures_and_results' ? 'Partite e risultati · football-data.org' : 'Quote Sisal · aggregatore'; return <div key={key} className="rounded-lg border border-slate-800 p-3"><div className="text-sm font-semibold text-slate-200">{label}</div><div className={item.status === 'reachable' ? 'mt-1 text-sm text-emerald-300' : item.status === 'error' ? 'mt-1 text-sm text-rose-300' : 'mt-1 text-sm text-amber-300'}>{item.status ?? '—'}</div><div className="mt-2 text-xs text-slate-400">{item.matches_received !== undefined ? item.matches_received + ' partite ricevute · ' + item.matches_persisted + ' salvate' : item.quotes_received !== undefined ? item.quotes_received + ' quote ricevute · ' + item.snapshots_saved + ' snapshot nuovi · ' + item.unchanged_or_invalid_skipped + ' invariati/non validi ignorati' : item.message ?? ''}</div>{item.quota_note && <div className="mt-2 text-xs text-slate-500">{item.quota_note}</div>}{item.http_status && <div className="mt-1 text-xs text-rose-300">HTTP {item.http_status}</div>}</div>; })}</div><p className="text-xs text-slate-500">Verifica eseguita: {probeResult.checked_at ? new Date(probeResult.checked_at).toLocaleString('it-IT') : '—'}. Il controllo interroga soltanto i provider configurati e rispetta i limiti di consumo.</p></section>}

    <details className="panel">
      <summary className="cursor-pointer text-sm font-semibold text-slate-200">AI Analyst · funzione opzionale <span className="ml-2 text-xs font-normal text-slate-500">Apri</span></summary>
      <div className="mt-4 space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3"><div><p className="eyebrow">Optional intelligence layer</p><h2 className="section-title">AI Analyst · OpenRouter Free</h2><p className="mt-1 text-sm text-slate-400">Analizza testi, report e informazioni che inserisci tu. L'AI non recupera notizie in autonomia e non sostituisce le statistiche.</p></div><span className={aiStatus.enabled ? 'rounded-full border border-emerald-800 bg-emerald-950/30 px-3 py-1 text-xs text-emerald-300' : 'rounded-full border border-slate-700 px-3 py-1 text-xs text-slate-400'}>{aiStatus.enabled ? 'Provider configurato' : 'In attesa di API key'}</span></div>
      <div className="grid gap-3 sm:grid-cols-2"><div className="rounded-lg border border-slate-800 p-3"><div className="text-sm font-semibold text-slate-200">Google Gemini · disattivato</div><div className="mt-1 text-xs text-slate-400">Chiave eventualmente presente: non utilizzata</div><div className="mt-2 text-xs text-slate-500">Disabilitato intenzionalmente: non possiamo verificare se il progetto Google abbia la fatturazione attiva. Nessuna chiamata Gemini verrà effettuata.</div></div><div className="rounded-lg border border-slate-800 p-3"><div className="text-sm font-semibold text-slate-200">OpenRouter · modelli free</div><div className="mt-1 text-xs text-slate-400">{aiStatus.providers?.openrouter?.configured ? 'API key configurata' : 'Non configurato'} · {aiStatus.providers?.openrouter?.model ?? 'openrouter/free'}</div><div className="mt-2 text-xs text-slate-500">Instradamento su modelli gratuiti disponibili; capacità e limiti possono variare.</div></div></div>
      <div className="flex flex-wrap gap-3 text-xs text-slate-400"><span>Provider attivo: {aiStatus.active_provider ?? 'nessuno'}</span><span>Richieste giornaliere: {aiStatus.daily_requests_used ?? 0}/{aiStatus.daily_request_limit ?? 10}</span><span>Fallback automatico: disattivato (zero costi)</span></div>
      <div><label className="mb-1 block text-sm font-medium text-slate-300">Domanda</label><textarea className="w-full rounded-lg border border-slate-700 bg-slate-950 p-3 text-sm text-slate-100" rows={2} maxLength={1000} value={aiQuestion} onChange={e => setAiQuestion(e.target.value)} /></div>
      <div><label className="mb-1 block text-sm font-medium text-slate-300">Contesto da analizzare (massimo 6.000 caratteri)</label><textarea className="w-full rounded-lg border border-slate-700 bg-slate-950 p-3 text-sm text-slate-100" rows={6} maxLength={6000} value={aiContext} onChange={e => setAiContext(e.target.value)} placeholder="Incolla qui un report, una notizia, statistiche o appunti da analizzare. L'AI userà solo questo testo." /></div>
      {aiError && <p role="alert" className="rounded-lg border border-red-900 bg-red-950/30 p-3 text-sm text-red-300">{aiError}</p>}
      <div className="flex flex-wrap items-center justify-between gap-3"><p className="max-w-2xl text-xs text-slate-500">Limite prudenziale: massimo {aiStatus.daily_request_limit ?? 10} richieste al giorno per processo, cache di 6 ore e una richiesta ogni 3 secondi. Nessuna chiamata parte automaticamente.</p><button className="btn-primary" onClick={() => void runAiAnalysis()} disabled={!aiStatus.enabled || aiLoading || !aiQuestion.trim() || aiContext.trim().length < 30}>{aiLoading ? 'Analisi in corso…' : 'Analizza con AI'}</button></div>
      {!aiStatus.enabled && <p className="rounded-lg border border-amber-900/60 bg-amber-950/20 p-3 text-sm text-amber-200">Per attivare questa funzione gratuita, configura OPENROUTER_API_KEY nelle variabili d'ambiente del backend Render. Sono ammessi solo openrouter/free e modelli con suffisso :free. La chiave Gemini non viene usata. Le chiavi non vanno inserite nel frontend o nel repository. Non verrà effettuata alcuna richiesta finché non configuri una chiave.</p>}
      {aiResult && <div className="rounded-xl border border-sky-900/60 bg-slate-950/70 p-4"><div className="mb-3 flex flex-wrap items-center justify-between gap-2"><strong className="text-sm text-slate-100">Risultato AI</strong><span className="text-xs text-slate-500">{aiResult.provider} · {aiResult.model}{aiResult.cached ? ' · cache' : ''}{aiResult.fallback_used ? ' · fallback' : ''}</span></div><div className="whitespace-pre-wrap text-sm leading-6 text-slate-200">{aiResult.text}</div><p className="mt-3 border-t border-slate-800 pt-3 text-xs text-slate-500">{aiResult.disclaimer}</p></div>}
    </div>
    </details>

    <section className="grid grid-cols-2 gap-3 xl:grid-cols-4">
      <Metric label="Partite archiviate" value={stored.matches ?? '—'} detail="Record calendario nel database" />
      <Metric label="Storico verificato" value={stored.historical_matches ?? '—'} detail="Risultati importati con fonte" />
      <Metric label="Snapshot quote" value={stored.odds_snapshots_total ?? '—'} detail="Osservazioni persistite" />
      <Metric label="Quote ultime 24h" value={stored.odds_snapshots_last_24h ?? '—'} detail="Nuove osservazioni recenti" />
    </section>

    <section className="panel">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div><h2 className="section-title">Copertura reale · cinque campionati</h2><p className="mt-1 text-xs text-slate-500">Conteggi ricavati esclusivamente dai record presenti nel database. Uno zero significa che non risultano dati archiviati, non che il campionato non abbia partite.</p></div>
        <span className="rounded-full border border-slate-700 px-3 py-1 text-[11px] text-slate-400">{data.league_coverage?.length ?? 0}/5 competizioni censite</span>
      </div>
      <div className="mt-4 overflow-x-auto">
        <table className="w-full min-w-[620px] text-left text-sm">
          <thead><tr className="border-b border-slate-800 text-[11px] uppercase tracking-wide text-slate-500"><th className="py-2 pr-3">Campionato</th><th className="py-2 pr-3">Risultati storici</th><th className="py-2 pr-3">Stagioni</th><th className="py-2 pr-3">Fixture</th><th className="py-2">Snapshot quote</th></tr></thead>
          <tbody>{(data.league_coverage ?? []).map(league => <tr key={league.competition} className="border-b border-slate-800/70 last:border-0">
            <td className="py-3 pr-3"><div className="font-medium text-slate-200">{league.name}</div><div className="text-[10px] text-slate-500">{league.competition} · {league.status === 'available' ? 'dati presenti' : 'nessun dato'}</div></td>
            <td className="py-3 pr-3 tabular-nums text-slate-200">{league.historical_matches.toLocaleString('it-IT')}</td>
            <td className="py-3 pr-3 tabular-nums text-slate-300">{league.historical_seasons.length}</td>
            <td className="py-3 pr-3 tabular-nums text-slate-300">{league.fixtures_stored.toLocaleString('it-IT')}</td>
            <td className="py-3 tabular-nums text-slate-300">{league.quote_snapshots.toLocaleString('it-IT')}</td>
          </tr>)}</tbody>
        </table>
      </div>
      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        <div className="rounded-lg border border-slate-800 bg-slate-950/50 p-3"><div className="text-xs font-semibold text-slate-300">Provenienza risultati storici</div>{Object.keys(historicalSourceGroups).length ? Object.entries(historicalSourceGroups).map(([source, records]) => <div key={source} className="mt-2 flex justify-between gap-3 text-xs text-slate-400"><span>{source}</span><strong className="shrink-0 text-slate-200">{records.toLocaleString('it-IT')}</strong></div>) : <p className="mt-2 text-xs text-slate-500">Nessun risultato storico importato.</p>}</div>
        <div className="rounded-lg border border-slate-800 bg-slate-950/50 p-3"><div className="text-xs font-semibold text-slate-300">Competizioni non classificate</div><p className="mt-2 text-xs text-slate-400">Risultati storici: {data.unclassified_competition_records?.historical_matches ?? 0}</p><p className="mt-1 text-xs text-slate-400">Fixture: {data.unclassified_competition_records?.fixtures ?? 0}</p><p className="mt-2 text-[11px] text-slate-500">Non vengono assegnati automaticamente a uno dei cinque campionati se il nome non è riconosciuto.</p></div>
      </div>
    </section>

    <details className="panel">
      <summary className="cursor-pointer list-none text-sm font-semibold text-slate-200">Dettagli tecnici <span className="ml-2 text-xs font-normal text-slate-500">Provider, quote, provenienza e avvisi · Apri</span></summary>
      <div className="mt-4 space-y-4">
    <section className="panel">
      <h2 className="section-title">Fonti dati e stato operativo</h2>
      <p className="mt-1 text-xs text-slate-500">“Configurato · non verificato” significa che la credenziale esiste, non che il provider sia raggiungibile o abbia restituito dati.</p>
      <div className="mt-3">
        <StatusRow label="Backend API" value={health.status === 'ok' ? 'Raggiungibile' : 'Non confermata'} />
        <div className="mt-3 overflow-x-auto">
          <table className="w-full min-w-[640px] text-left text-xs">
            <thead><tr className="border-b border-slate-800 text-[10px] uppercase tracking-wide text-slate-500"><th className="py-2 pr-3">Provider</th><th className="py-2 pr-3">Stato</th><th className="py-2 pr-3">Credenziale</th><th className="py-2">Copertura / limiti</th></tr></thead>
            <tbody>{(data.provider_registry ?? []).map(provider => <tr key={provider.id} className="border-b border-slate-800/70 align-top last:border-0">
              <td className="py-3 pr-3"><div className="font-medium text-slate-200">{provider.name}</div><div className="mt-1 text-[10px] text-slate-500">{provider.category}</div></td>
              <td className="py-3 pr-3 text-slate-300">{statusLabel(provider.status)}</td>
              <td className="py-3 pr-3 text-slate-400">{provider.credential_configured ? 'Configurata' : 'Assente'}</td>
              <td className="py-3 text-slate-400"><div>{provider.capabilities.length ? provider.capabilities.join(' · ') : 'Nessuna capacità attiva'}</div><div className="mt-1 text-[10px] text-slate-500">{provider.limitations}</div></td>
            </tr>)}</tbody>
          </table>
          {!data.provider_registry?.length && <p className="py-3 text-xs text-slate-500">Registro provider non disponibile.</p>}
        </div>
        <div className="mt-3 border-t border-slate-800 pt-3">
          <div className="text-xs font-semibold text-slate-400">Budget e dettagli operativi</div>
          <StatusRow label={providers.pre_match_dossier?.provider ?? "football-data.org + PitchAPI"} value={statusLabel(providers.pre_match_dossier?.status ?? (health.live_match_provider ? "configured_not_probed" : "missing_credentials"))} detail={(providers.pre_match_dossier?.coverage_note ?? "Dossier prepartita: dati disponibili solo se restituiti dal provider.") + " · Cache 6h; nessun polling automatico."} />
          <StatusRow label={providers.pitchapi?.provider ?? 'PitchAPI'} value={statusLabel(providers.pitchapi?.status)} detail={(providers.pitchapi?.coverage ?? 'Disattivato per uso betting finché non viene confermata la licenza.') + ' · ' + (providers.pitchapi?.licensing_note ?? 'In attesa di autorizzazione scritta per integrazione betting.')} />
          <StatusRow label={providers.sisal_odds?.provider ?? 'Quote Sisal via aggregatore'} value={statusLabel(providers.sisal_odds?.status)} detail={(providers.sisal_odds?.bookmakers_requested ?? []).join(', ') + ' · Budget condiviso: ' + (providers.sisal_odds?.quota_policy?.daily_calls_reserved ?? 0) + '/' + (providers.sisal_odds?.quota_policy?.daily_call_limit ?? 14) + ' richieste oggi, ' + (providers.sisal_odds?.quota_policy?.monthly_calls_reserved ?? 0) + '/' + (providers.sisal_odds?.quota_policy?.monthly_call_limit ?? 450) + ' questo mese. Cache e limiti condivisi tra board e verifica manuale.'} />
        </div>
        <StatusRow label="Modalità dati" value={data.data_mode ?? health.data_mode ?? '—'} />
        <StatusRow label="Almeno una fonte verificata" value={capabilities.provider_reachability_verified ? 'Sì' : 'No'} />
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
          <div><div className="text-slate-500">Ultimo aggiornamento dichiarato dal provider fixture</div><div className="mt-1 font-medium text-slate-200">{formatDate(stored.latest_fixture_source_update_at)}</div></div>
          <div><div className="text-slate-500">Fixture con fonte / timestamp tracciati</div><div className="mt-1 font-medium text-slate-200">{stored.matches_with_source ?? 0} / {stored.matches_with_source_timestamp ?? 0} con provenienza · {stored.matches ?? 0} totali</div></div>
          <div><div className="text-slate-500">Fonti delle fixture</div>{(stored.fixture_sources ?? []).map(item => <div key={item.source ?? "unknown"} className="mt-1 flex justify-between gap-3 text-slate-300"><span>{item.source ?? "Fonte non registrata"}</span><strong>{item.records}</strong></div>)}</div>
          <div><div className="text-slate-500">Snapshot marcati obsoleti</div><div className="mt-1 font-medium text-slate-200">{stored.odds_snapshots_marked_stale ?? '—'}</div></div>
          <div><div className="text-slate-500">Quote Sisal via aggregatore</div><div className="mt-1 font-medium text-slate-200">{stored.odds_snapshots_sisal_aggregated ?? "—"}</div></div>
          <div><div className="text-slate-500">Quote da fonte ufficiale Sisal</div><div className="mt-1 font-medium text-slate-200">{stored.odds_snapshots_sisal_direct ?? "—"}</div><div className="mt-1 text-[10px] text-slate-500">Solo fonti first-party esplicitamente identificate.</div></div>
          <div><div className="text-slate-500">Copie di altri bookmaker escluse</div><div className="mt-1 font-medium text-amber-300">{stored.odds_snapshots_sisal_derived ?? '—'}</div></div>
          <div><div className="text-slate-500">Paese non verificato · escluse</div><div className="mt-1 font-medium text-amber-300">{stored.odds_snapshots_sisal_unknown_country ?? '—'}</div></div>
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
      </div>
    </details>
  </div>;
};

export default Settings;
