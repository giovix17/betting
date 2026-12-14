import React, { useEffect, useState } from 'react';
import { getSisalArchiveCoverage } from '../services/api';

type LeagueArchive = {
  league: string;
  quotes_observed: number;
  events_observed: number;
  markets_observed: number;
  selections_observed: number;
  series_with_multiple_observations: number;
  first_observation_at: string | null;
  last_observation_at: string | null;
  status: string;
};

type ArchiveCoverageResponse = {
  quotes_observed: number;
  events_observed: number;
  series_with_multiple_observations: number;
  leagues: LeagueArchive[];
  methodology: string;
};

const dateLabel = (value: string | null) => value
  ? new Date(value.endsWith('Z') ? value : value + 'Z').toLocaleString('it-IT')
  : '—';

const SisalArchiveCoverage = () => {
  const [data, setData] = useState<ArchiveCoverageResponse | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  const refresh = async () => {
    setLoading(true);
    setError('');
    try {
      const response = await getSisalArchiveCoverage();
      setData(response.data as ArchiveCoverageResponse);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Archivio quote non disponibile.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { refresh(); }, []);

  return (
    <section className="space-y-4 rounded-xl border border-amber-900/70 bg-slate-900 p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-amber-300">Odds intelligence · Sisal</p>
          <h2 className="mt-1 text-lg font-semibold text-white">Profondità dell’archivio quote</h2>
          <p className="mt-1 text-sm text-slate-400">Misura quanta cronologia è stata realmente osservata, senza chiamare il provider.</p>
        </div>
        <button type="button" onClick={refresh} disabled={loading} className="rounded-lg border border-amber-800 px-3 py-2 text-sm text-amber-200 disabled:opacity-50">
          {loading ? 'Lettura…' : 'Aggiorna'}
        </button>
      </div>
      {error && <p role="alert" className="text-sm text-amber-300">{error}</p>}
      {data && <>
        <div className="grid gap-3 sm:grid-cols-3">
          <div className="rounded-lg bg-slate-800 p-3"><p className="text-xs text-slate-400">Quote osservate</p><p className="mt-1 text-2xl font-semibold text-white">{data.quotes_observed.toLocaleString('it-IT')}</p></div>
          <div className="rounded-lg bg-slate-800 p-3"><p className="text-xs text-slate-400">Eventi osservati</p><p className="mt-1 text-2xl font-semibold text-white">{data.events_observed.toLocaleString('it-IT')}</p></div>
          <div className="rounded-lg bg-slate-800 p-3"><p className="text-xs text-slate-400">Serie con più osservazioni</p><p className="mt-1 text-2xl font-semibold text-white">{data.series_with_multiple_observations.toLocaleString('it-IT')}</p></div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[620px] text-left text-xs">
            <thead className="border-b border-slate-700 text-slate-500"><tr><th className="py-2 pr-3">Campionato</th><th className="py-2 pr-3">Quote</th><th className="py-2 pr-3">Eventi</th><th className="py-2 pr-3">Serie ripetute</th><th className="py-2 pr-3">Prima osservazione</th><th className="py-2">Ultima osservazione</th></tr></thead>
            <tbody>{data.leagues.map((league) => <tr key={league.league} className="border-b border-slate-800">
              <td className="py-3 pr-3 font-medium text-white">{league.league}</td>
              <td className="py-3 pr-3 text-slate-300">{league.quotes_observed}</td>
              <td className="py-3 pr-3 text-slate-300">{league.events_observed}</td>
              <td className="py-3 pr-3 text-slate-300">{league.series_with_multiple_observations}</td>
              <td className="py-3 pr-3 text-slate-400">{dateLabel(league.first_observation_at)}</td>
              <td className="py-3 text-slate-400">{dateLabel(league.last_observation_at)}</td>
            </tr>)}</tbody>
          </table>
        </div>
        <p className="text-xs leading-5 text-slate-500">{data.methodology}</p>
      </>}
      {loading && !data && <p className="text-sm text-slate-400">Lettura snapshot salvati…</p>}
    </section>
  );
};

export default SisalArchiveCoverage;
