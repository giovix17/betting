import React, { FormEvent, useEffect, useState } from 'react';
import HistoricalCoverage from '../components/HistoricalCoverage';
import SisalArchiveCoverage from '../components/SisalArchiveCoverage';
import ModelCalibration from '../components/ModelCalibration';
import {
  getHistoricalSummary,
  importHistoricalCsv,
  importOpenFootballJson,
  syncOpenFootballSerieA,
  syncOpenFootballSerieAArchive,
  syncOpenFootballTopFiveArchive,
  prepareSerieAResearchEngine,
  prepareTopFiveResearchModels,
  runHistoricalBacktest,
  runCalibratedEnsembleBacktest,
  getOddsAnalytics,
} from '../services/api';

type Dataset = {
  competition: string;
  season: string;
  matches: number;
  from: string;
  to: string;
};

type Summary = {
  datasets: Dataset[];
  total_matches: number;
};

type PerformanceAnalytics = {
  window_hours: number;
  quotes_observed: number;
  events_observed: number;
  bookmakers_observed: number;
  stale_quotes: number;
  fresh_quotes: number;
  complete_1x2_markets: number;
  latest_observation_at?: string | null;
  markets: Array<{
    event_id: string;
    event: string;
    league?: string;
    complete_bookmakers: number;
    average_overround: number;
    selections: Record<string, { best_odds: number; best_bookmaker: string; minimum_odds: number; maximum_odds: number; bookmakers_compared: number }>;
  }>;
  methodology: string;
};

type BacktestResult = {
  backtest_run_id: number;
  training_matches: number;
  test_matches_available: number;
  test_matches_evaluated: number;
  skipped_unseen_teams: number;
  cutoff_date: string;
  metrics: {
    accuracy: number;
    log_loss: number;
    uniform_baseline_log_loss: number;
    brier_score: number;
    uniform_baseline_brier: number;
    brier_skill_vs_uniform: number;
    top_class_expected_calibration_error: number;
    confidence_intervals_95?: { accuracy?: { lower: number | null; upper: number | null }; brier_score?: { lower: number | null; upper: number | null }; log_loss?: { lower: number | null; upper: number | null } };
    uncertainty_note?: string;
  };
  warning: string;
};

const Historical = () => {
  const [competition, setCompetition] = useState('SA');
  const [season, setSeason] = useState('2025-2026');
  const [file, setFile] = useState<File | null>(null);
  const [summary, setSummary] = useState<Summary>({ datasets: [], total_matches: 0 });
  const [importResult, setImportResult] = useState('');
  const [backtest, setBacktest] = useState<BacktestResult | null>(null);
  const [calibratedBacktest, setCalibratedBacktest] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [engineResult, setEngineResult] = useState<any>(null);
  const [topFiveResult, setTopFiveResult] = useState<any>(null);
  const [performance, setPerformance] = useState<PerformanceAnalytics | null>(null);
  const [performanceError, setPerformanceError] = useState('');

  const refreshSummary = async () => {
    const response = await getHistoricalSummary();
    setSummary(response.data);
  };

  const refreshPerformance = async () => {
    setPerformanceError('');
    try {
      const response = await getOddsAnalytics(168);
      setPerformance(response.data as PerformanceAnalytics);
    } catch (err) {
      setPerformanceError(err instanceof Error ? err.message : 'Analisi quote non disponibile.');
    }
  };

  useEffect(() => {
    refreshSummary().catch(() => setError('Impossibile leggere lo storico: verifica che il backend sia avviato.'));
    refreshPerformance();
  }, []);

  const handleImport = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!file) {
      setError('Seleziona prima un file CSV.');
      return;
    }
    setBusy(true);
    setError('');
    setNotice('');
    setImportResult('');
    setBacktest(null);
    try {
      const csv = await file.text();
      const response = file.name.toLowerCase().endsWith('.json')
        ? await importOpenFootballJson(csv, competition, season)
        : await importHistoricalCsv(csv, competition, season);
      const result = response.data;
      setImportResult(
        String(result.inserted) + ' risultati importati · ' + String(result.duplicates) +
        ' duplicati · ' + String(result.rejected_rows) + ' righe scartate'
      );
      setNotice('Importazione completata. I risultati restano dati storici, non partite live.');
      await refreshSummary();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Importazione non riuscita.');
    } finally {
      setBusy(false);
    }
  };

  const handleBacktest = async () => {
    setBusy(true);
    setError('');
    setNotice('');
    setBacktest(null);
    try {
      const response = await runHistoricalBacktest(competition, season);
      setBacktest(response.data);
      setNotice('Backtest completato: il modello è stato addestrato solo sul periodo precedente alla data di cutoff.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Backtest non disponibile. Controlla copertura e storico importato.');
    } finally {
      setBusy(false);
    }
  };

  const handleCalibratedBacktest = async () => {
    setBusy(true);
    setError('');
    setNotice('');
    setCalibratedBacktest(null);
    try {
      const response = await runCalibratedEnsembleBacktest(competition, season);
      setCalibratedBacktest(response.data);
      setNotice('Ensemble calibrato su validation e valutato su un test cronologico separato.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Ensemble calibrato non disponibile. Verifica numero di giornate, copertura e convergenza.');
    } finally {
      setBusy(false);
    }
  };

  const handleAutomaticSync = async () => {
    if (competition !== 'SA') return;
    setBusy(true);
    setError('');
    setNotice('');
    setImportResult('');
    setBacktest(null);
    try {
      const response = await syncOpenFootballSerieA(season);
      const result = response.data;
      setImportResult(
        String(result.inserted) + ' risultati nuovi · ' + String(result.duplicates) +
        ' già presenti · ' + String(result.skipped_unplayed_fixtures) + ' fixture non concluse ignorate'
      );
      setNotice('Sincronizzazione completata dalla fonte OpenFootball CC0-1.0. SHA-256: ' + result.sha256);
      await refreshSummary();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Sincronizzazione OpenFootball non riuscita.');
    } finally {
      setBusy(false);
    }
  };


  const handleTopFiveArchiveSync = async () => {
    setBusy(true);
    setError('');
    setNotice('');
    setImportResult('');
    setBacktest(null);
    setEngineResult(null);
    const currentYear = new Date().getFullYear();
    try {
      const response = await syncOpenFootballTopFiveArchive(2018, currentYear);
      const result = response.data;
      setImportResult(
        String(result.total_inserted) + ' risultati nuovi · ' +
        String(result.total_duplicates) + ' già presenti · ' +
        String(result.datasets_imported) + '/' + String(result.datasets_requested) +
        ' dataset disponibili'
      );
      setSeason('all');
      setNotice(
        'Archivio top 5 sincronizzato da OpenFootball CC0-1.0. ' +
        String(result.total_unplayed_fixtures_skipped) + ' fixture non concluse ignorate. ' +
        String((result.unavailable_datasets ?? []).length) + ' dataset mancanti/non disponibili.'
      );
      await refreshSummary();
    } catch (err: any) {
      setError(err?.response?.data?.detail ? JSON.stringify(err.response.data.detail) : err?.message ?? 'Importazione archivio top 5 non riuscita.');
    } finally {
      setBusy(false);
    }
  };

  const handlePrepareEngine = async () => {
    setBusy(true);
    setError('');
    setNotice('');
    setBacktest(null);
    setEngineResult(null);
    try {
      const response = await prepareSerieAResearchEngine();
      setEngineResult(response.data);
      setCompetition('SA');
      setSeason('all');
      setNotice('Motore di ricerca Serie A preparato: archivio, walk-forward e modello finale completati.');
      await refreshSummary();
    } catch (err: any) {
      setError(err?.response?.data?.detail ? JSON.stringify(err.response.data.detail) : err?.message ?? 'Preparazione automatica del motore non riuscita.');
    } finally {
      setBusy(false);
    }
  };

  const handlePrepareTopFive = async () => {
    setBusy(true); setError(''); setNotice(''); setTopFiveResult(null);
    try {
      const response = await prepareTopFiveResearchModels(250);
      setTopFiveResult(response.data);
      setNotice('Preparazione dei cinque modelli completata. Controlla separatamente i campionati pronti e quelli bloccati.');
    } catch (err: any) {
      setError(err?.response?.data?.detail ? JSON.stringify(err.response.data.detail) : err?.message ?? 'Preparazione top five non riuscita.');
    } finally { setBusy(false); }
  };
  const handleArchiveSync = async () => {
    if (competition !== 'SA') return;
    setBusy(true);
    setError('');
    setNotice('');
    setImportResult('');
    setBacktest(null);
    try {
      const response = await syncOpenFootballSerieAArchive();
      const result = response.data;
      setImportResult(
        String(result.total_inserted) + ' risultati nuovi · ' +
        String(result.total_duplicates) + ' già presenti · ' +
        String(result.seasons_imported) + ' stagioni importate'
      );
      setSeason('all');
      setNotice('Stagioni importate: ' + String(result.seasons_imported) + '/' + String(result.seasons_requested) + '. Fonte OpenFootball CC0-1.0; stagioni non disponibili: ' + String(result.unavailable_seasons.length) + '.');
      await refreshSummary();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Importazione archivio storico non riuscita.');
    } finally {
      setBusy(false);
    }
  };


  const selectedDatasets = summary.datasets.filter(
    (item) => item.competition === competition.toUpperCase()
  );
  const activeDataset = season.trim().toLowerCase() === 'all'
    ? (selectedDatasets.length > 0 ? {
        competition: competition.toUpperCase(),
        season: 'all',
        matches: selectedDatasets.reduce((total, item) => total + item.matches, 0),
        from: selectedDatasets.map((item) => item.from).sort()[0],
        to: selectedDatasets.map((item) => item.to).sort().slice(-1)[0],
      } : undefined)
    : selectedDatasets.find((item) => item.season === season);


  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <header className="space-y-2">
        <p className="text-xs font-semibold uppercase tracking-[0.2em] text-cyan-400">Data laboratory</p>
        <h1 className="text-3xl font-bold text-white">Storico risultati e validazione</h1>
        <p className="max-w-3xl text-sm leading-6 text-slate-400">
          Importa risultati verificabili, controlla la copertura e misura il modello su un periodo successivo
          a quello utilizzato per l'addestramento.
        </p>
      </header>

      <nav className="dossier-section-nav" aria-label="Sezioni dello storico"><a href="#research-coverage">Copertura</a><a href="#research-import">Importa dati</a><a href="#research-validation">Validazione</a><a href="#research-holdout">Holdout</a><a href="#research-datasets">Dataset</a></nav>
      <HistoricalCoverage />
      <SisalArchiveCoverage />
      <ModelCalibration />

      {error && <div role="alert" className="rounded-lg border border-red-800 bg-red-950/40 p-3 text-sm text-red-200">{error}</div>}
      {notice && <div role="status" className="rounded-lg border border-cyan-900 bg-cyan-950/30 p-3 text-sm text-cyan-200">{notice}</div>}

      <section className="grid gap-4 sm:grid-cols-2">
        <div className="rounded-xl border border-slate-700 bg-slate-900 p-5">
          <p className="text-sm text-slate-400">Risultati storici importati</p>
          <p className="mt-2 text-3xl font-semibold text-white">{summary.total_matches.toLocaleString('it-IT')}</p>
          <p className="mt-1 text-xs text-slate-500">{summary.datasets.length} combinazioni competizione/stagione</p>
        </div>
        <div className="rounded-xl border border-slate-700 bg-slate-900 p-5">
          <p className="text-sm text-slate-400">Dataset selezionato</p>
          <p className="mt-2 text-3xl font-semibold text-white">{activeDataset?.matches ?? 0}</p>
          <p className="mt-1 text-xs text-slate-500">
            {activeDataset ? activeDataset.from + ' → ' + activeDataset.to : 'Nessun risultato importato per questa selezione'}
          </p>
        </div>
      </section>

      <section id="research-coverage" className="space-y-4 rounded-xl border border-slate-700 bg-slate-900 p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div><p className="text-xs font-semibold uppercase tracking-wider text-cyan-300">Archivio quote · osservazioni reali</p><h2 className="mt-1 text-xl font-semibold text-white">Copertura e qualità dei dati</h2><p className="mt-1 max-w-3xl text-sm text-slate-400">Questa pagina raccoglie risultati storici e controlli statistici sui modelli. Non misura il rendimento di una strategia di puntata: il ROI reale delle giocate registrate si trova in “Le mie giocate”.</p></div>
          <button type="button" onClick={() => void refreshPerformance()} className="rounded-lg border border-slate-600 px-3 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-800">Aggiorna dati</button>
        </div>
        {performanceError && <p role="alert" className="text-sm text-amber-300">{performanceError}</p>}
        {!performance && !performanceError && <p className="text-sm text-slate-400">Caricamento delle osservazioni archiviate…</p>}
        {performance && <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
            <Metric label="Quote archiviate · 7g" value={performance.quotes_observed.toLocaleString('it-IT')} />
            <Metric label="Eventi" value={performance.events_observed.toLocaleString('it-IT')} />
            <Metric label="Operatori" value={performance.bookmakers_observed.toString()} />
            <Metric label="Quote fresche" value={performance.fresh_quotes.toLocaleString('it-IT')} />
            <Metric label="Quote obsolete" value={performance.stale_quotes.toLocaleString('it-IT')} />
            <Metric label="Mercati 1X2 completi" value={performance.complete_1x2_markets.toString()} />
          </div>
          <div className="overflow-x-auto rounded-lg border border-slate-800">
            <table className="w-full min-w-[850px] text-left text-xs">
              <thead className="bg-slate-800/70 text-slate-400"><tr><th className="p-3">Partita</th><th className="p-3">Mercati completi</th><th className="p-3">1 · Miglior prezzo</th><th className="p-3">X · Miglior prezzo</th><th className="p-3">2 · Miglior prezzo</th><th className="p-3">Margine medio</th></tr></thead>
              <tbody>{performance.markets.slice(0, 20).map(market => <tr key={market.event_id + market.league} className="border-t border-slate-800 text-slate-300">
                <td className="p-3"><span className="font-semibold text-white">{market.event}</span><span className="block text-slate-500">{market.league || 'Competizione n/d'}</span></td>
                <td className="p-3">{market.complete_bookmakers}</td>
                {['HOME','DRAW','AWAY'].map(selection => <td key={selection} className="p-3"><span className="font-semibold text-cyan-200">{market.selections?.[selection]?.best_odds?.toFixed(2) ?? '—'}</span><span className="block text-slate-500">{market.selections?.[selection]?.best_bookmaker || 'n/d'}</span></td>)}
                <td className="p-3">{(market.average_overround * 100).toFixed(1)}%</td>
              </tr>)}</tbody>
            </table>
            {!performance.markets.length && <p className="p-4 text-sm text-slate-400">Nessun mercato 1X2 completo archiviato nella finestra selezionata. Non vengono ricostruite quote mancanti.</p>}
          </div>
          <p className="text-xs leading-5 text-slate-500">{performance.methodology} Ultima osservazione: {performance.latest_observation_at ? new Date(performance.latest_observation_at).toLocaleString('it-IT') : 'non disponibile'}.</p>
          <p className="text-xs text-amber-200">Il sistema non calcola ancora ROI o profitto: non esiste un registro immutabile di selezioni pre-partita e risultati verificati. Le migliori quote sono prezzi storicamente osservati, non necessariamente disponibili adesso.</p>
        </>}
      </section>

      <section id="research-import" className="grid gap-6 lg:grid-cols-[1.1fr_0.9fr]">
        <form onSubmit={handleImport} className="space-y-4 rounded-xl border border-slate-700 bg-slate-900 p-5">
          <div>
            <h2 className="text-lg font-semibold text-white">1. Importa risultati</h2>
            <p className="mt-1 text-sm text-slate-400">CSV football-data (Date, HomeTeam, AwayTeam, FTHG, FTAG) oppure JSON OpenFootball.</p>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="space-y-1 text-sm text-slate-300">
              Competizione
              <select value={competition} onChange={(e) => setCompetition(e.target.value)} className="w-full rounded-lg border border-slate-600 bg-slate-800 p-2 text-white">
                <option value="SA">Serie A (SA)</option>
                <option value="PL">Premier League (PL)</option>
                <option value="BL1">Bundesliga (BL1)</option>
                <option value="PD">La Liga (PD)</option>
                <option value="FL1">Ligue 1 (FL1)</option>
                <option value="CL">Champions League (CL)</option>
              </select>
            </label>
            <label className="space-y-1 text-sm text-slate-300">
              Stagione
              <input value={season} onChange={(e) => setSeason(e.target.value)} required minLength={3} maxLength={20} className="w-full rounded-lg border border-slate-600 bg-slate-800 p-2 text-white" placeholder="2025-2026 oppure all" />
            </label>
          </div>
          <label className="block space-y-2 text-sm text-slate-300">
            File CSV
            <input type="file" accept=".csv,.json,text/csv,application/json" onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="block w-full text-sm text-slate-400 file:mr-3 file:rounded-lg file:border-0 file:bg-slate-700 file:px-3 file:py-2 file:text-white" />
          </label>
          <div className="flex flex-wrap gap-2"><button type="submit" disabled={busy || !file} className="rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 disabled:cursor-not-allowed disabled:opacity-40">
            {busy ? 'Elaborazione…' : 'Importa file CSV / JSON'}
          </button><button type="button" onClick={handleAutomaticSync} disabled={busy || competition !== 'SA' || season.trim().toLowerCase() === 'all'} className="rounded-lg border border-cyan-700 px-4 py-2 text-sm font-semibold text-cyan-200 disabled:cursor-not-allowed disabled:opacity-40">
            {busy ? 'Sincronizzazione…' : 'Sincronizza una stagione'}
          </button><button type="button" onClick={handleArchiveSync} disabled={busy || competition !== 'SA'} className="rounded-lg border border-emerald-700 px-4 py-2 text-sm font-semibold text-emerald-200 disabled:cursor-not-allowed disabled:opacity-40">
            {busy ? 'Importazione…' : 'Importa archivio 2018/19–2025/26'}
          </button><button type="button" onClick={handleTopFiveArchiveSync} disabled={busy} className="rounded-lg border border-emerald-500 px-4 py-2 text-sm font-semibold text-emerald-200 disabled:cursor-not-allowed disabled:opacity-40">
            {busy ? 'Importazione top 5…' : 'Importa archivio top 5 · 2018–oggi'}
          </button></div>
          {importResult && <p className="text-sm text-emerald-300">{importResult}</p>}
          <div className="flex flex-wrap gap-3 text-xs"><a className="text-cyan-300 underline" href="https://raw.githubusercontent.com/openfootball/football.json/master/2025-26/it.1.json" target="_blank" rel="noreferrer">Scarica Serie A 2025/26 JSON</a><a className="text-cyan-300 underline" href="https://raw.githubusercontent.com/openfootball/football.json/master/2024-25/it.1.json" target="_blank" rel="noreferrer">Scarica Serie A 2024/25 JSON</a><a className="text-cyan-300 underline" href="https://github.com/openfootball/football.json" target="_blank" rel="noreferrer">Archivio OpenFootball</a></div>
          <p className="text-xs leading-5 text-slate-500">
            Puoi importare un file CSV / JSON oppure sincronizzare direttamente la Serie A da OpenFootball football.json (pubblico dominio CC0-1.0). La sincronizzazione usa un URL fisso e registra lo SHA-256 della versione scaricata; importa soltanto risultati finali e ignora le fixture non concluse. football-data.co.uk dichiara restrizioni per prodotti commerciali e data training con bot/scraper/AI: verifica i termini prima di usare quei file. File massimo 10 MB; le righe non valide vengono segnalate, non corrette automaticamente.
          </p>
        </form>

        <div className="space-y-4 rounded-xl border border-emerald-800/70 bg-slate-900 p-5">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-emerald-300">Setup automatico</p>
            <h2 className="mt-1 text-lg font-semibold text-white">Prepara il motore Serie A</h2>
            <p className="mt-1 text-sm leading-6 text-slate-400">Un'unica operazione: importa l'archivio pubblico CC0 se manca, esegue quattro finestre walk-forward e addestra il modello finale. Non usa provider a pagamento e non attiva pronostici automatici.</p>
          </div>
          <button type="button" onClick={handlePrepareEngine} disabled={busy} className="rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 disabled:opacity-40">{busy ? 'Preparazione in corso…' : 'Avvia setup automatico'}</button>
          <button type="button" onClick={handlePrepareTopFive} disabled={busy} className="ml-2 rounded-lg border border-cyan-600 px-4 py-2 text-sm font-semibold text-cyan-200 disabled:opacity-40">{busy ? 'Elaborazione…' : 'Prepara modelli top 5'}</button>
          {topFiveResult && <div className="space-y-3 rounded-lg border border-cyan-900 bg-slate-950/70 p-3">
            <div className="flex flex-wrap items-center justify-between gap-2 text-sm"><strong className="text-white">Modelli pronti: {topFiveResult.competitions_ready}/5</strong><span className="text-xs text-slate-400">Soglia minima: {topFiveResult.minimum_matches_per_competition} risultati per campionato</span></div>
            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {(topFiveResult.results ?? []).map((item: any) => <div key={item.competition} className="rounded-md border border-slate-800 p-3 text-xs">
                <div className="flex items-center justify-between gap-2"><strong className="text-white">{item.competition}</strong><span className={item.status === 'RESEARCH_MODEL_READY' ? 'text-emerald-300' : 'text-amber-300'}>{item.status === 'RESEARCH_MODEL_READY' ? 'Modello pronto' : item.status === 'INSUFFICIENT_DATA' ? 'Dati insufficienti' : 'Non disponibile'}</span></div>
                <p className="mt-1 text-slate-400">{item.dataset?.matches ?? item.matches_available ?? 0} risultati · {item.dataset?.seasons ?? 0} stagioni</p>
                {item.validation && <p className="mt-1 text-slate-300">Test: {item.validation.matches_evaluated} · Log loss: {Number(item.validation.log_loss).toFixed(4)} · Brier: {Number(item.validation.brier_score).toFixed(4)}</p>}
                {item.reason && <p className="mt-1 text-amber-300">{item.reason}</p>}
              </div>)}
            </div><p className="text-xs leading-5 text-amber-300">{topFiveResult.policy}</p>
          </div>}
          {engineResult && <div className="space-y-2 rounded-lg border border-slate-700 bg-slate-950/70 p-3 text-sm">
            <div className="font-semibold text-emerald-300">Modello di ricerca pronto · {engineResult.dataset?.matches ?? 0} risultati · {engineResult.model?.teams ?? 0} squadre</div>
            <div className="grid grid-cols-2 gap-2 text-xs text-slate-300 sm:grid-cols-4">
              <div><span className="text-slate-500">Fold</span><strong className="block">{engineResult.validation?.folds_completed ?? 0}</strong></div>
              <div><span className="text-slate-500">Test valutati</span><strong className="block">{engineResult.validation?.matches_evaluated ?? 0}</strong></div>
              <div><span className="text-slate-500">Log loss</span><strong className="block">{Number(engineResult.validation?.log_loss ?? 0).toFixed(4)}</strong></div>
              <div><span className="text-slate-500">Brier skill</span><strong className="block">{(Number(engineResult.validation?.brier_skill_vs_uniform ?? 0) * 100).toFixed(1)}%</strong></div>
            </div>
            <p className="text-xs text-amber-300">{engineResult.capabilities?.reason}</p>
          </div>}
        </div>

        <div className="space-y-4 rounded-xl border border-slate-700 bg-slate-900 p-5">
          <div>
            <h2 className="text-lg font-semibold text-white">2. Valuta il modello</h2>
            <p className="mt-1 text-sm text-slate-400">Holdout cronologico: il periodo di test è successivo al training e non viene utilizzato per stimare i parametri.</p>
          </div>
          <div className="rounded-lg border border-amber-900/70 bg-amber-950/20 p-3 text-sm text-amber-200">
            Il test misura la qualità delle probabilità 1X2. Non calcola ROI, non simula puntate e non dimostra redditività futura.
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={handleBacktest} disabled={busy || !activeDataset || activeDataset.matches < 40} className="rounded-lg bg-violet-500 px-4 py-2 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-40">
              {busy ? 'Calcolo…' : 'Esegui backtest cronologico'}
            </button>
            <button type="button" onClick={handleCalibratedBacktest} disabled={busy || !activeDataset || activeDataset.matches < 150} className="rounded-lg border border-cyan-600 px-4 py-2 text-sm font-semibold text-cyan-200 disabled:cursor-not-allowed disabled:opacity-40">
              {busy ? 'Calibrazione…' : 'Valuta ensemble + calibrazione'}
            </button>
          </div>
          <p className="text-xs leading-5 text-slate-500">Il secondo test usa tre periodi disgiunti: 60% training, 20% validation per selezionare pesi e temperatura, 20% test finale intatto. Richiede almeno 150 risultati e più giornate distinte.</p>
          {activeDataset && activeDataset.matches < 150 && <p className="text-xs text-slate-500">Per l'ensemble calibrato servono almeno 150 risultati; il numero effettivo richiesto può essere maggiore se alcune squadre non sono presenti nel training.</p>}
        </div>
      </section>

      {calibratedBacktest && (
        <section id="research-validation" className="space-y-4 rounded-xl border border-cyan-800/70 bg-slate-900 p-5">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-cyan-300">Ensemble Poisson + Dixon-Coles · ricerca</p>
            <h2 className="mt-1 text-xl font-semibold text-white">Validazione a tre partizioni</h2>
            <p className="mt-1 text-xs text-slate-400">Training: {calibratedBacktest.partitions.training.matches} · Validation: {calibratedBacktest.partitions.validation.matches_evaluated} · Test intatto: {calibratedBacktest.partitions.test.matches_evaluated}</p>
          </div>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Metric label="Peso Dixon-Coles" value={(Number(calibratedBacktest.selected_parameters.dixon_coles_weight) * 100).toFixed(0) + '%'} />
            <Metric label="Peso Poisson" value={(Number(calibratedBacktest.selected_parameters.poisson_weight) * 100).toFixed(0) + '%'} />
            <Metric label="Temperatura" value={Number(calibratedBacktest.selected_parameters.temperature).toFixed(2)} />
            <Metric label="Log loss test" value={Number(calibratedBacktest.partitions.test.metrics.log_loss).toFixed(4)} />
          </div>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Metric label="Brier test" value={Number(calibratedBacktest.partitions.test.metrics.brier_score).toFixed(4)} />
            <Metric label="Brier skill" value={(Number(calibratedBacktest.partitions.test.metrics.brier_skill_vs_uniform) * 100).toFixed(1) + '%'} />
            <Metric label="Errore calibrazione" value={Number(calibratedBacktest.partitions.test.metrics.top_class_expected_calibration_error).toFixed(4)} />
            <Metric label="Accuracy test" value={(Number(calibratedBacktest.partitions.test.metrics.accuracy) * 100).toFixed(1) + '%'} />
          </div>
          <div className="rounded-lg bg-slate-800 p-3 text-xs leading-5 text-slate-300">
            <p>Training: {calibratedBacktest.partitions.training.from} → {calibratedBacktest.partitions.training.to}</p>
            <p>Validation: {calibratedBacktest.partitions.validation.from} → {calibratedBacktest.partitions.validation.to}</p>
            <p>Test: {calibratedBacktest.partitions.test.from} → {calibratedBacktest.partitions.test.to}</p>
            <p className="mt-2 text-amber-200">Il peso e la temperatura sono scelti esclusivamente sulla validation. La stima della generalizzazione è quella del test finale, non quella della validation.</p>
          </div>
          <div className="rounded-lg border border-slate-700 bg-slate-950/60 p-3 text-xs text-slate-300">
            <p className="font-semibold text-slate-200">Intervalli di confidenza 95% · test finale</p>
            <p className="mt-1">Accuracy (Wilson): {calibratedBacktest.partitions.test.metrics.confidence_intervals_95?.accuracy?.lower?.toFixed(3) ?? "—"}–{calibratedBacktest.partitions.test.metrics.confidence_intervals_95?.accuracy?.upper?.toFixed(3) ?? "—"}</p>
            <p>Brier: {calibratedBacktest.partitions.test.metrics.confidence_intervals_95?.brier_score?.lower?.toFixed(4) ?? "—"}–{calibratedBacktest.partitions.test.metrics.confidence_intervals_95?.brier_score?.upper?.toFixed(4) ?? "—"}</p>
            <p>Log loss: {calibratedBacktest.partitions.test.metrics.confidence_intervals_95?.log_loss?.lower?.toFixed(4) ?? "—"}–{calibratedBacktest.partitions.test.metrics.confidence_intervals_95?.log_loss?.upper?.toFixed(4) ?? "—"}</p>
            <p className="mt-2 text-slate-500">{calibratedBacktest.partitions.test.metrics.uncertainty_note}</p>
          </div>
          <p className="text-xs leading-5 text-amber-200">{calibratedBacktest.warning}</p>
        </section>
      )}

      {backtest && (
        <section id="research-holdout" className="space-y-4 rounded-xl border border-violet-800/70 bg-slate-900 p-5">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-violet-300">Backtest #{backtest.backtest_run_id}</p>
            <h2 className="mt-1 text-xl font-semibold text-white">Risultati holdout</h2>
            <p className="mt-1 text-sm text-slate-400">
              Training: {backtest.training_matches} · Test disponibili: {backtest.test_matches_available} · Valutati: {backtest.test_matches_evaluated} · Esclusi: {backtest.skipped_unseen_teams}
            </p>
            <p className="text-xs text-slate-500">Cutoff temporale: {backtest.cutoff_date}</p>
          </div>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Metric label="Accuracy 1X2" value={(backtest.metrics.accuracy * 100).toFixed(1) + '%'} />
            <Metric label="Log loss" value={backtest.metrics.log_loss.toFixed(4)} />
            <Metric label="Brier score" value={backtest.metrics.brier_score.toFixed(4)} />
            <Metric label="Brier skill vs casuale" value={(backtest.metrics.brier_skill_vs_uniform * 100).toFixed(1) + '%'} />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="rounded-lg bg-slate-800 p-3 text-sm">
              <p className="text-slate-400">Baseline uniforme log loss</p>
              <p className="mt-1 font-semibold text-white">{backtest.metrics.uniform_baseline_log_loss.toFixed(4)}</p>
            </div>
            <div className="rounded-lg bg-slate-800 p-3 text-sm">
              <p className="text-slate-400">Errore calibrazione top-class</p>
              <p className="mt-1 font-semibold text-white">{backtest.metrics.top_class_expected_calibration_error.toFixed(4)}</p>
            </div>
          </div>
          <div className="rounded-lg border border-slate-700 bg-slate-950/60 p-3 text-xs text-slate-300">
            <p className="font-semibold text-slate-200">Intervalli di confidenza 95% · holdout</p>
            <p className="mt-1">Accuracy (Wilson): {backtest.metrics.confidence_intervals_95?.accuracy?.lower?.toFixed(3) ?? "—"}–{backtest.metrics.confidence_intervals_95?.accuracy?.upper?.toFixed(3) ?? "—"}</p>
            <p>Brier: {backtest.metrics.confidence_intervals_95?.brier_score?.lower?.toFixed(4) ?? "—"}–{backtest.metrics.confidence_intervals_95?.brier_score?.upper?.toFixed(4) ?? "—"}</p>
            <p>Log loss: {backtest.metrics.confidence_intervals_95?.log_loss?.lower?.toFixed(4) ?? "—"}–{backtest.metrics.confidence_intervals_95?.log_loss?.upper?.toFixed(4) ?? "—"}</p>
            <p className="mt-2 text-slate-500">{backtest.metrics.uncertainty_note}</p>
          </div>
          <p className="text-xs leading-5 text-amber-200">{backtest.warning}</p>
        </section>
      )}

      <section id="research-datasets" className="rounded-xl border border-slate-700 bg-slate-900 p-5">
        <h2 className="text-lg font-semibold text-white">Dataset presenti</h2>
        {summary.datasets.length === 0 ? (
          <p className="mt-2 text-sm text-slate-400">Non ci sono ancora risultati storici. Importa il primo CSV per iniziare.</p>
        ) : (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full min-w-[520px] text-left text-sm">
              <thead className="text-xs uppercase text-slate-500"><tr><th className="py-2">Competizione</th><th>Stagione</th><th>Partite</th><th>Periodo</th></tr></thead>
              <tbody>{summary.datasets.map((dataset) => (
                <tr key={dataset.competition + '-' + dataset.season} className="border-t border-slate-800 text-slate-300">
                  <td className="py-3 font-semibold text-white">{dataset.competition}</td>
                  <td>{dataset.season}</td>
                  <td>{dataset.matches}</td>
                  <td>{dataset.from} – {dataset.to}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
};

const Metric = ({ label, value }: { label: string; value: string }) => (
  <div className="rounded-lg border border-slate-700 bg-slate-800 p-3">
    <p className="text-xs text-slate-400">{label}</p>
    <p className="mt-2 text-xl font-semibold text-white">{value}</p>
  </div>
);

export default Historical;
