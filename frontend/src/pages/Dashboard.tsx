import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { getHealth, getCalendar, getValueScanner, getDataStatus, probeLiveData } from '../services/api';

type MatchItem = {
  id: number; competition?: string; competition_code?: string; kickoff?: string;
  home_team: string; away_team: string; status?: string; home_score?: number | null;
  away_score?: number | null; is_stale?: boolean; source?: string;
};
type MatchResponse = { items?: MatchItem[]; data_mode?: string; warning?: string; message?: string; date_from?: string; date_to?: string; source?: string; is_stale?: boolean };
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

const ITALY_TZ = 'Europe/Rome';
const dayKey = (value?: string) => value ? new Intl.DateTimeFormat('en-CA', { timeZone: ITALY_TZ, year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date(value)) : '';
const dayLabel = (value?: string) => value ? new Intl.DateTimeFormat('it-IT', { timeZone: ITALY_TZ, weekday: 'long', day: '2-digit', month: 'long' }).format(new Date(value)) : 'Data non disponibile';
const timeLabel = (value?: string) => value ? new Intl.DateTimeFormat('it-IT', { timeZone: ITALY_TZ, hour: '2-digit', minute: '2-digit' }).format(new Date(value)) : 'Orario n/d';
const statusLabel = (status?: string) => {
  const key = (status || '').toUpperCase();
  if (['FINISHED', 'AWARDED'].includes(key)) return 'Terminata';
  if (['IN_PLAY', 'PAUSED', 'LIVE'].includes(key)) return 'In corso';
  if (['POSTPONED', 'SUSPENDED'].includes(key)) return 'Rinviata / sospesa';
  if (key === 'CANCELLED') return 'Annullata';
  return 'Programmato';
};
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
  const [search, setSearch] = useState('');
  const [dayFilter, setDayFilter] = useState<'TODAY' | 'TOMORROW' | 'ALL'>('TODAY');
  const [favoriteIds, setFavoriteIds] = useState<number[]>(() => {
    try { return JSON.parse(window.localStorage.getItem('betting_favorite_matches') || '[]'); }
    catch { return []; }
  });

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
    try { const result = await probeLiveData(); setProbe(result.data); await refresh(); }
    catch (error: any) {
      const status = error?.response?.status;
      const retryAfter = error?.response?.headers?.['retry-after'];
      const detail = error?.response?.data?.detail;
      setProbeError(status === 429 ? `Controllo già eseguito. ${detail ?? (retryAfter ? `Riprova tra ${retryAfter} secondi.` : 'Attendi il cooldown di 15 minuti.')}` : detail ?? error?.message ?? 'Controllo provider non riuscito.');
    } finally { setProbing(false); }
  };

  useEffect(() => { void refresh(); }, [refresh]);
  const matches = matchData.items ?? [];
  const today = dayKey(new Date().toISOString());
  const tomorrowDate = new Date(Date.now() + 24 * 60 * 60 * 1000).toISOString();
  const tomorrow = dayKey(tomorrowDate);
  const visibleMatches = useMemo(() => matches
    .filter(match => !['FINISHED', 'AWARDED', 'CANCELLED'].includes((match.status || '').toUpperCase()))
    .filter(match => dayFilter === 'ALL' || (dayFilter === 'TODAY' ? dayKey(match.kickoff) === today : dayKey(match.kickoff) === tomorrow))
    .filter(match => !search.trim() || `${match.home_team} ${match.away_team} ${match.competition || ''}`.toLowerCase().includes(search.trim().toLowerCase()))
    .sort((a, b) => (a.kickoff || '').localeCompare(b.kickoff || '')),
  [matches, dayFilter, today, tomorrow, search]);
  const competitions = new Set(matches.map(match => match.competition).filter(Boolean));
  const todayCount = matches.filter(match => dayKey(match.kickoff) === today && !['FINISHED', 'AWARDED', 'CANCELLED'].includes((match.status || '').toUpperCase())).length;
  const scannerReady = health.value_scanner_enabled === true && scannerData.status === 'READY';
  const providerConfigured = health.live_match_provider === true;
  const oddsConfigured = health.live_odds_provider === true;
  const probeAt = probe?.checked_at ? new Date(probe.checked_at).toLocaleString('it-IT') : '';
  const staleCalendar = matchData.is_stale === true || matchData.data_mode === 'STALE_CACHE' || matches.some(match => match.is_stale === true);

  const toggleFavorite = (id: number) => setFavoriteIds(current => {
    const next = current.includes(id) ? current.filter(value => value !== id) : [...current, id];
    try { window.localStorage.setItem('betting_favorite_matches', JSON.stringify(next)); } catch { /* local-only fallback */ }
    return next;
  });

  return <div className="space-y-6">
    <section className="relative overflow-hidden rounded-3xl border border-slate-800 bg-gradient-to-br from-slate-900 via-[#101b31] to-slate-950 p-5 sm:p-7">
      <div className="absolute -right-20 -top-24 h-72 w-72 rounded-full bg-blue-500/10 blur-3xl" />
      <div className="relative flex flex-wrap items-end justify-between gap-4">
        <div className="max-w-3xl"><p className="text-xs font-semibold uppercase tracking-[0.2em] text-cyan-300">Il tuo centro di analisi calcistica</p><h1 className="mt-2 text-3xl font-bold tracking-tight text-white sm:text-4xl">La giornata, sotto controllo.</h1><p className="mt-3 max-w-2xl text-sm leading-6 text-slate-300">Trova le partite, controlla la copertura dei dati e approfondisci le quote. Le informazioni non disponibili vengono segnalate: nessuna previsione viene inventata.</p></div>
        <div className="flex flex-wrap gap-2"><button onClick={() => void refresh()} disabled={loading || probing} className="rounded-xl border border-slate-600 bg-slate-900/70 px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-50">{loading ? 'Aggiornamento…' : '↻ Aggiorna'}</button><Link to="/matches" className="rounded-xl bg-cyan-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-cyan-500">Apri tutte le partite →</Link></div>
      </div>
      <div className="relative mt-6 grid grid-cols-2 gap-3 xl:grid-cols-4">
        <div className="rounded-2xl border border-white/5 bg-black/20 p-4"><p className="text-[11px] uppercase tracking-wider text-slate-400">Partite oggi</p><p className="mt-2 text-3xl font-bold tabular-nums text-white">{todayCount}</p><p className="mt-1 text-[11px] text-slate-500">Nel calendario disponibile</p></div>
        <div className="rounded-2xl border border-white/5 bg-black/20 p-4"><p className="text-[11px] uppercase tracking-wider text-slate-400">Prossimi 7 giorni</p><p className="mt-2 text-3xl font-bold tabular-nums text-white">{matches.length}</p><p className="mt-1 text-[11px] text-slate-500">{competitions.size} competizioni presenti</p></div>
        <div className="rounded-2xl border border-white/5 bg-black/20 p-4"><p className="text-[11px] uppercase tracking-wider text-slate-400">Preferiti</p><p className="mt-2 text-3xl font-bold tabular-nums text-white">{favoriteIds.length}</p><p className="mt-1 text-[11px] text-slate-500">Salvati su questo browser</p></div>
        <div className="rounded-2xl border border-white/5 bg-black/20 p-4"><p className="text-[11px] uppercase tracking-wider text-slate-400">Stato dati</p><p className="mt-2 text-xl font-bold text-white">{staleCalendar ? 'Calendario da cache' : matchData.data_mode === 'LIVE' ? 'Calendario ricevuto' : matchData.data_mode === 'MOCK' ? 'Dati demo' : matchData.data_mode === 'DISABLED' ? 'Calendario disattivato' : 'Non verificato'}</p><p className="mt-1 text-[11px] text-slate-500">{lastChecked ? `Controllo ${lastChecked.toLocaleTimeString('it-IT')}` : 'In attesa del primo controllo'}</p></div>
      </div>
    </section>

    <section className="grid gap-3 md:grid-cols-3">
      <Link to="/best-bets" className="group rounded-2xl border border-blue-900/60 bg-blue-950/20 p-4 transition hover:border-blue-500/60 hover:bg-blue-950/35"><div className="text-xs font-semibold uppercase tracking-wider text-blue-300">01 · Mercato</div><h2 className="mt-2 text-lg font-semibold text-white">Esplora le quote</h2><p className="mt-1 text-sm leading-5 text-slate-400">Consulta le osservazioni recenti del feed e la completezza dei mercati.</p><span className="mt-3 inline-block text-sm font-semibold text-blue-300 group-hover:translate-x-1 transition">Apri opportunità →</span></Link>
      <Link to="/matches" className="group rounded-2xl border border-slate-700 bg-slate-900/60 p-4 transition hover:border-slate-500 hover:bg-slate-900"><div className="text-xs font-semibold uppercase tracking-wider text-cyan-300">02 · Calendario</div><h2 className="mt-2 text-lg font-semibold text-white">Cerca una partita</h2><p className="mt-1 text-sm leading-5 text-slate-400">Filtra per squadra, competizione, data e copertura quote.</p><span className="mt-3 inline-block text-sm font-semibold text-cyan-300 group-hover:translate-x-1 transition">Apri calendario →</span></Link>
      <Link to="/historical" className="group rounded-2xl border border-slate-700 bg-slate-900/60 p-4 transition hover:border-slate-500 hover:bg-slate-900"><div className="text-xs font-semibold uppercase tracking-wider text-violet-300">03 · Verifica</div><h2 className="mt-2 text-lg font-semibold text-white">Controlla lo storico</h2><p className="mt-1 text-sm leading-5 text-slate-400">Consulta gli strumenti storici senza confondere dati osservati e performance validate.</p><span className="mt-3 inline-block text-sm font-semibold text-violet-300 group-hover:translate-x-1 transition">Apri performance →</span></Link>
    </section>

    {errors.length > 0 && <div role="alert" className="rounded-xl border border-red-900 bg-red-950/30 p-4 text-sm text-red-300">{errors.map(error => <p key={error}>{error}</p>)}</div>}
    {matchData.warning && <div className="rounded-xl border border-amber-900/70 bg-amber-950/25 p-3 text-sm text-amber-200">{matchData.warning}</div>}

    <section className="rounded-2xl border border-slate-800 bg-slate-900/50 p-4 sm:p-5">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
        <div><p className="text-xs font-semibold uppercase tracking-wider text-cyan-300">Match Radar · calendario</p><h2 className="mt-1 text-xl font-semibold text-white">Partite da approfondire</h2><p className="mt-1 text-sm text-slate-400">Elenco ordinato per orario. Non è una classifica di pronostici: la copertura di statistiche e quote va verificata nel dettaglio.</p></div>
        <Link to="/matches" className="text-sm font-semibold text-cyan-300 hover:text-cyan-200">Filtri avanzati →</Link>
      </div>
      <div className="mt-4 grid gap-2 sm:grid-cols-[1fr_auto]">
        <input aria-label="Cerca squadra o competizione" className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2.5 text-sm text-white placeholder:text-slate-500" value={search} onChange={event => setSearch(event.target.value)} placeholder="Cerca squadra o competizione…" />
        <div className="flex rounded-xl border border-slate-700 bg-slate-950 p-1"><button onClick={() => setDayFilter('TODAY')} className={`rounded-lg px-3 py-2 text-xs font-semibold ${dayFilter === 'TODAY' ? 'bg-cyan-600 text-white' : 'text-slate-400 hover:text-white'}`}>Oggi</button><button onClick={() => setDayFilter('TOMORROW')} className={`rounded-lg px-3 py-2 text-xs font-semibold ${dayFilter === 'TOMORROW' ? 'bg-cyan-600 text-white' : 'text-slate-400 hover:text-white'}`}>Domani</button><button onClick={() => setDayFilter('ALL')} className={`rounded-lg px-3 py-2 text-xs font-semibold ${dayFilter === 'ALL' ? 'bg-cyan-600 text-white' : 'text-slate-400 hover:text-white'}`}>7 giorni</button></div>
      </div>
      <div className="mt-4 space-y-3">
        {loading && !matches.length && <div className="rounded-xl border border-slate-800 p-8 text-center text-sm text-slate-400">Caricamento calendario…</div>}
        {!loading && !errors.length && !visibleMatches.length && <div className="rounded-xl border border-dashed border-slate-700 p-7 text-center"><h3 className="font-semibold text-white">Nessuna partita in questa selezione</h3><p className="mt-2 text-sm text-slate-400">La fonte gratuita potrebbe non coprire tutte le competizioni. Prova a visualizzare i prossimi sette giorni o apri il calendario completo.</p><Link to="/matches" className="mt-3 inline-block text-sm font-semibold text-cyan-300">Vai al Centro Partite →</Link></div>}
        {visibleMatches.slice(0, 8).map(match => <article key={match.id} className="rounded-xl border border-slate-800 bg-slate-950/70 p-4 transition hover:border-slate-600">
          <div className="flex flex-wrap items-center justify-between gap-2"><div className="flex flex-wrap items-center gap-2"><span className="rounded-md bg-slate-800 px-2 py-1 text-[11px] text-slate-300">{match.competition || 'Competizione n/d'}</span><span className="text-[11px] text-slate-500">{dayLabel(match.kickoff)}</span>{match.is_stale && <span className="rounded-md bg-amber-950 px-2 py-1 text-[10px] text-amber-300">Cache locale</span>}</div><div className="text-right"><div className="text-lg font-bold tabular-nums text-cyan-300">{timeLabel(match.kickoff)}</div><div className="text-[10px] text-slate-500">{statusLabel(match.status)}</div></div></div>
          <div className="mt-3 grid items-center gap-2 sm:grid-cols-[1fr_auto_1fr_auto]"><div className="font-semibold text-white sm:text-right">{match.home_team}</div><div className="text-center text-xs font-bold text-slate-600">VS</div><div className="font-semibold text-white">{match.away_team}</div><div className="flex items-center gap-2 sm:justify-end"><button onClick={() => toggleFavorite(match.id)} aria-pressed={favoriteIds.includes(match.id)} className={`rounded-lg border px-2.5 py-2 text-xs ${favoriteIds.includes(match.id) ? 'border-amber-500/50 bg-amber-500/10 text-amber-200' : 'border-slate-700 text-slate-400 hover:text-amber-200'}`}>{favoriteIds.includes(match.id) ? '★ Salvata' : '☆ Salva'}</button><Link to={`/match/${match.id}`} className="rounded-lg bg-slate-800 px-3 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-700">Dossier →</Link></div></div>
        </article>)}
        {visibleMatches.length > 8 && <p className="pt-1 text-center text-xs text-slate-500">Visualizzate 8 di {visibleMatches.length} partite. <Link to="/matches" className="font-semibold text-cyan-300">Apri tutte</Link></p>}
      </div>
    </section>

    <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4"><div className="text-xs text-slate-500">Value Scanner</div><div className="mt-2 text-xl font-semibold text-white">{scannerReady ? 'Pronto' : 'Disattivato'}</div><p className="mt-1 text-xs text-slate-500">{scannerData.message || 'Attivazione subordinata a probabilità calibrate e dati verificati.'}</p></div>
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4"><div className="text-xs text-slate-500">Modello statistico</div><div className="mt-2 text-xl font-semibold text-white">{health.dixon_coles_fitted ? 'Addestrato' : 'Non disponibile'}</div><p className="mt-1 text-xs text-slate-500">L'addestramento non equivale a validazione fuori campione.</p></div>
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4"><div className="text-xs text-slate-500">Snapshot quote salvati</div><div className="mt-2 text-xl font-semibold text-white">{dataStatus.stored_data?.odds_snapshots_total?.toLocaleString('it-IT') ?? '—'}</div><p className="mt-1 text-xs text-slate-500">Ultime 24 ore: {dataStatus.stored_data?.odds_snapshots_last_24h?.toLocaleString('it-IT') ?? '—'}</p></div>
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4"><div className="text-xs text-slate-500">Ultima osservazione quote</div><div className="mt-2 text-sm font-semibold text-white">{dataStatus.stored_data?.latest_odds_observation_at ? new Date(dataStatus.stored_data.latest_odds_observation_at).toLocaleString('it-IT') : 'Non disponibile'}</div><p className="mt-1 text-xs text-slate-500">Le quote possono essere obsolete o non più eseguibili.</p></div>
    </section>

    <details className="rounded-2xl border border-slate-800 bg-slate-900/40 p-4 sm:p-5">
      <summary className="cursor-pointer list-none text-sm font-semibold text-slate-200">Diagnostica tecnica e stato delle fonti <span className="ml-2 text-xs font-normal text-slate-500">Apri strumenti avanzati</span></summary>
      <div className="mt-4 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3"><div><h3 className="font-semibold text-white">Verifica e sincronizza i provider</h3><p className="mt-1 text-xs text-slate-500">Chiamata manuale, senza polling automatico. Cooldown minimo 15 minuti.</p></div><button onClick={() => void runProbe()} disabled={probing || loading} className="rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-500 disabled:opacity-50">{probing ? 'Verifica in corso…' : 'Verifica fonti live'}</button></div>
        {probeError && <p role="alert" className="rounded-lg border border-red-900 bg-red-950/30 p-3 text-xs text-red-300">{probeError}</p>}
        {probe && <><p className="text-[11px] text-gray-500">Ultima prova: {probeAt}</p><div className="grid gap-3 md:grid-cols-2"><ProbeState label="Calendario · football-data.org" result={probe.fixtures_and_results}/><ProbeState label="Quote · feed ODSS" result={probe.sisal_odds}/></div></>}
        <div className="grid gap-4 lg:grid-cols-2">
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4"><h3 className="font-semibold text-white">Stato integrazioni</h3><div className="mt-2"><Status ok={health.status === 'ok'} label="Backend API" detail="Health endpoint"/><Status ok={health.authentication_configured === true} label="Autenticazione" detail="Protezione sessione"/><Status ok={providerConfigured} label="Football-data.org" detail="Credenziale calendario"/><Status ok={oddsConfigured} label="ODSS odds feed" detail="Credenziale quote"/><Status ok={health.value_scanner_enabled === true} label="Value Scanner" detail="Dati e modello verificati"/></div></div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4"><h3 className="font-semibold text-white">Copertura persistita</h3><div className="mt-3 grid grid-cols-2 gap-2 text-xs">{[['Partite',dataStatus.stored_data?.matches],['Archivio storico',dataStatus.stored_data?.historical_matches],['Snapshot quote',dataStatus.stored_data?.odds_snapshots_total],['Quote obsolete',dataStatus.stored_data?.odds_snapshots_marked_stale]].map(([label,value])=><div key={String(label)} className="rounded-lg bg-slate-900 p-3"><div className="text-slate-500">{label}</div><div className="mt-1 text-lg font-semibold text-white">{typeof value === 'number' ? value.toLocaleString('it-IT') : '—'}</div></div>)}</div>{dataStatus.warnings?.map((warning,index)=><p key={index} className="mt-2 rounded-lg bg-amber-950/30 p-2 text-xs text-amber-200">{warning}</p>)}<p className="mt-3 text-xs text-slate-500">{dataStatus.capabilities?.note || 'Credenziali configurate non equivalgono a provider raggiungibili.'}</p></div>
        </div>
        {(matchData.warning || matchData.message || scannerData.message) && <div className="space-y-2 text-xs text-slate-400">{matchData.warning || matchData.message}{scannerData.message && <p>{scannerData.message}</p>}</div>}
      </div>
    </details>
    <p className="text-[11px] leading-5 text-slate-600">Fonti soggette a copertura, ritardi e limiti del piano gratuito. Nessuna previsione o quota viene garantita; le scommesse comportano rischio di perdita.</p>
  </div>;
};
export default Dashboard;
