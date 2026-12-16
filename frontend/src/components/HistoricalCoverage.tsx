import React, { useEffect, useState } from 'react';
import { getHistoricalCoverage, getHistoricalCoverageAudit } from '../services/api';

type SeasonCoverage = {
  season: string;
  matches: number;
  from: string;
  to: string;
  distinct_sources: number;
  status: string;
};

type LeagueCoverage = {
  competition: string;
  name: string;
  matches: number;
  seasons_available: number;
  first_match: string | null;
  last_match: string | null;
  seasons: SeasonCoverage[];
  status: string;
};

type CoverageResponse = {
  leagues: LeagueCoverage[];
  total_matches: number;
  seasons_available: number;
  source_policy: string;
};

const HistoricalCoverage = () => {
  const [coverage, setCoverage] = useState<CoverageResponse | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [audit, setAudit] = useState<any>(null);
  const [auditLoading, setAuditLoading] = useState(false);
  const [auditError, setAuditError] = useState('');

  const refresh = async () => {
    setLoading(true);
    setError('');
    try {
      const response = await getHistoricalCoverage();
      setCoverage(response.data as CoverageResponse);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Copertura storica non disponibile.');
    } finally {
      setLoading(false);
    }
  };

  const refreshAudit = async () => {
    setAuditLoading(true);
    setAuditError('');
    try {
      const response = await getHistoricalCoverageAudit();
      setAudit(response.data);
    } catch (err) {
      setAuditError(err instanceof Error ? err.message : 'Audit storico non disponibile.');
    } finally {
      setAuditLoading(false);
    }
  };

  useEffect(() => { refresh(); refreshAudit(); }, []);

  return (
    <section className="space-y-4 rounded-xl border border-cyan-900/70 bg-slate-900 p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-cyan-300">Data coverage · top 5</p>
          <h2 className="mt-1 text-lg font-semibold text-white">Copertura storica verificata</h2>
          <p className="mt-1 text-sm text-slate-400">Solo risultati finali realmente presenti nel database. Nessuna stagione viene considerata completa per supposizione.</p>
        </div>
        <button type="button" onClick={refresh} disabled={loading} className="rounded-lg border border-cyan-700 px-3 py-2 text-sm text-cyan-200 disabled:opacity-50">
          {loading ? 'Aggiornamento…' : 'Aggiorna copertura'}
        </button>
      </div>

      {error && <p className="rounded-lg border border-rose-900 bg-rose-950/30 p-3 text-sm text-rose-300">{error}</p>}
      {coverage && <>
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="rounded-lg bg-slate-800 p-3">
            <p className="text-xs text-slate-400">Risultati storici nei top 5</p>
            <p className="mt-1 text-2xl font-semibold tabular-nums text-white">{coverage.total_matches.toLocaleString('it-IT')}</p>
          </div>
          <div className="rounded-lg bg-slate-800 p-3">
            <p className="text-xs text-slate-400">Stagioni con almeno un risultato</p>
            <p className="mt-1 text-2xl font-semibold tabular-nums text-white">{coverage.seasons_available}</p>
          </div>
        </div>
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {coverage.leagues.map((league) => (
            <article key={league.competition} className="rounded-lg border border-slate-700 bg-slate-950/60 p-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h3 className="font-semibold text-white">{league.name}</h3>
                  <p className="text-xs text-slate-500">{league.competition}</p>
                </div>
                <span className={league.status === 'available' ? 'rounded-full bg-emerald-950 px-2 py-1 text-xs text-emerald-300' : 'rounded-full bg-amber-950 px-2 py-1 text-xs text-amber-300'}>
                  {league.status === 'available' ? 'Dati presenti' : 'Nessun dato'}
                </span>
              </div>
              <div className="mt-3 flex items-end justify-between">
                <div><p className="text-xs text-slate-500">Risultati</p><p className="text-xl font-semibold text-white">{league.matches.toLocaleString('it-IT')}</p></div>
                <div className="text-right"><p className="text-xs text-slate-500">Stagioni</p><p className="font-semibold text-slate-200">{league.seasons_available}</p></div>
              </div>
              {league.seasons.length > 0 ? (
                <div className="mt-3 max-h-52 space-y-2 overflow-y-auto border-t border-slate-800 pt-3">
                  {league.seasons.map((season) => (
                    <div key={season.season} className="flex items-center justify-between gap-3 text-xs">
                      <span className="text-slate-300">{season.season}</span>
                      <span className="text-slate-400">{season.matches} gare</span>
                      <span className="text-slate-500">{season.from.slice(0, 4)}–{season.to.slice(0, 4)}</span>
                    </div>
                  ))}
                </div>
              ) : <p className="mt-3 border-t border-slate-800 pt-3 text-xs text-amber-300">Archivio non ancora importato.</p>}
            </article>
          ))}
        </div>
      {auditError && !audit && <p className="rounded-lg border border-rose-900 bg-rose-950/30 p-3 text-xs text-rose-300">{auditError}</p>}
      {audit && <div className="rounded-lg border border-slate-700 bg-slate-950/60 p-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div><h3 className="font-semibold text-white">Audit qualità archivio</h3><p className="mt-1 text-xs text-slate-500">{audit.records_audited.toLocaleString('it-IT')} record controllati · solo diagnostica, nessuna correzione automatica</p></div>
          <button type="button" onClick={refreshAudit} disabled={auditLoading} className="rounded-lg border border-slate-700 px-3 py-2 text-xs text-slate-300 disabled:opacity-50">{auditLoading ? 'Controllo…' : 'Ripeti audit'}</button>
        </div>
        {auditError && <p className="mt-3 text-xs text-rose-300">{auditError}</p>}
        <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {[
            ['Possibili duplicati', audit.checks?.duplicate_fixture_identity?.count],
            ['Risultati discordanti', audit.checks?.conflicting_scorelines_for_same_fixture?.count],
            ['Possibili casa/trasferta invertite', audit.checks?.possible_home_away_reversals?.count],
            ['Varianti nomi squadra', audit.checks?.team_name_variants_after_basic_normalization?.count],
            ['Possibili alias da verificare', audit.checks?.possible_team_aliases?.count],
            ['Date fuori stagione nominale', audit.checks?.season_label_date_outliers?.count],
            ['Risultati oltre 10 gol', audit.checks?.extreme_score_over_10_goals?.count],
            ['Squadre uguali/non risolte', audit.checks?.same_or_unresolvable_home_away_team?.count],
            ['Punteggi non validi', audit.checks?.invalid_goal_values?.count],
            ['Intervalli oltre 21 giorni', audit.checks?.observed_date_gaps_over_21_days?.count],
          ].map(([label, count]) => <div key={String(label)} className="rounded-md border border-slate-800 p-3"><p className="text-xs text-slate-500">{label}</p><p className="mt-1 text-lg font-semibold tabular-nums text-slate-100">{Number(count ?? 0).toLocaleString('it-IT')}</p></div>)}
        </div>
        <p className="mt-3 text-xs text-slate-400">Esiti osservati: {audit.checks?.outcome_distribution?.home_wins ?? 0} vittorie casa · {audit.checks?.outcome_distribution?.draws ?? 0} pareggi · {audit.checks?.outcome_distribution?.away_wins ?? 0} vittorie trasferta · media {audit.checks?.outcome_distribution?.average_total_goals ?? '—'} gol/partita.</p>
        <p className="mt-3 text-xs leading-5 text-slate-500">{audit.policy}</p>
      </div>}
      {!audit && auditLoading && <p className="text-xs text-slate-500">Controllo qualità archivio…</p>}
        <p className="text-xs leading-5 text-slate-500">{coverage.source_policy}</p>
      </>}
      {loading && !coverage && <p className="text-sm text-slate-400">Lettura della copertura dal database…</p>}
    </section>
  );
};

export default HistoricalCoverage;
