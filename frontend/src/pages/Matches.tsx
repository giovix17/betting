import React, { useEffect, useState } from 'react';
import { getTodayMatches, getSisalOddsBoard } from '../services/api';

type MatchItem = {
  id: number;
  competition?: string;
  season?: string;
  date?: string;
  kickoff?: string;
  home_team: string;
  away_team: string;
  status?: string;
};

type OddsItem = {
  event: string;
  league?: string;
  market: string;
  line?: number | null;
  selection: string;
  odds: number;
  last_update?: string;
  age_seconds?: number | null;
  is_stale?: boolean;
  bookmaker?: string;
  bookmaker_country?: string;
  is_exchange?: boolean;
  derived_from?: string | null;
  playable_it?: boolean;
};

const Matches = () => {
  const [matches, setMatches] = useState<MatchItem[]>([]);
  const [mode, setMode] = useState('—');
  const [notice, setNotice] = useState('');
  const [odds, setOdds] = useState<OddsItem[]>([]);
  const [oddsNotice, setOddsNotice] = useState('');
  const [loadingOdds, setLoadingOdds] = useState(false);

  useEffect(() => {
    getTodayMatches()
      .then(res => {
        setMatches(res.data.items ?? []);
        setMode(res.data.data_mode ?? 'LIVE');
        setNotice(res.data.warning ?? res.data.message ?? res.data.coverage_note ?? '');
      })
      .catch(error => setNotice(error?.response?.data?.detail ?? 'Impossibile recuperare le partite.'));
  }, []);

  const loadOdds = () => {
    setLoadingOdds(true);
    setOddsNotice('');
    getSisalOddsBoard()
      .then(res => {
        setOdds(res.data.items ?? []);
        setOddsNotice(res.data.license_notice ?? '');
      })
      .catch(error => setOddsNotice(error?.response?.data?.detail ?? 'Feed quote non raggiungibile.'))
      .finally(() => setLoadingOdds(false));
  };

  return (
    <div className="space-y-6">
      <section className="space-y-3">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 className="text-xl font-bold">Match Center</h2>
            <p className="mt-1 text-sm text-gray-400">Calendario e risultati dalle fonti configurate.</p>
          </div>
          <span className="rounded border border-gray-700 px-3 py-1 text-xs text-gray-300">Data mode: {mode}</span>
        </div>
        {notice && <div className="rounded border border-amber-800 bg-amber-950/20 p-3 text-sm text-amber-200">{notice}</div>}
        <div className="overflow-x-auto rounded border border-gray-700">
          <table className="w-full text-left text-sm">
            <thead className="bg-gray-800 text-gray-300">
              <tr><th className="p-3">Competizione</th><th className="p-3">Partita</th><th className="p-3">Kick-off UTC</th><th className="p-3">Stato</th></tr>
            </thead>
            <tbody>
              {matches.map(match => (
                <tr key={match.id} className="border-t border-gray-700">
                  <td className="p-3">{match.competition ?? '—'}</td>
                  <td className="p-3 font-medium">{match.home_team} – {match.away_team}</td>
                  <td className="p-3">{match.kickoff ? new Date(match.kickoff).toLocaleString('it-IT', { timeZone: 'UTC' }) : '—'}</td>
                  <td className="p-3">{match.status ?? '—'}</td>
                </tr>
              ))}
              {matches.length === 0 && <tr><td className="p-4 text-center text-gray-400" colSpan={4}>Nessuna partita disponibile con le fonti attualmente configurate.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>

      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold">Quote Sisal IT · Feed ODSS</h2>
            <p className="text-sm text-gray-400">Quote aggregate: bookmaker dichiarato, fonte originaria e timestamp sono mostrati separatamente.</p>
          </div>
          <button onClick={loadOdds} disabled={loadingOdds} className="rounded bg-amber-500 px-4 py-2 text-sm font-semibold text-black disabled:opacity-50">
            {loadingOdds ? 'Caricamento…' : 'Aggiorna quote'}
          </button>
        </div>
        {oddsNotice && <div className="rounded border border-gray-700 p-3 text-xs text-gray-300">{oddsNotice}</div>}
        <div className="overflow-x-auto rounded border border-gray-700">
          <table className="w-full text-left text-sm">
            <thead className="bg-gray-800 text-gray-300">
              <tr><th className="p-3">Evento</th><th className="p-3">Mercato</th><th className="p-3">Esito</th><th className="p-3">Quota</th><th className="p-3">Bookmaker / origine</th><th className="p-3">Aggiornamento</th><th className="p-3">Qualità</th></tr>
            </thead>
            <tbody>
              {odds.map((odd, idx) => (
                <tr key={idx} className="border-t border-gray-700">
                  <td className="p-3">{odd.event}</td>
                  <td className="p-3">{odd.market}{odd.line !== null && odd.line !== undefined ? ` ${odd.line}` : ''}</td>
                  <td className="p-3">{odd.selection}</td>
                  <td className="p-3 font-semibold">{odd.odds.toFixed(2)}</td>
                  <td className="p-3 text-xs">
                    <div>{odd.bookmaker?.toUpperCase() ?? '—'}{odd.bookmaker_country ? ` · ${odd.bookmaker_country}` : ''}</div>
                    {odd.derived_from && <div className="text-amber-300">Origine dichiarata: {odd.derived_from}</div>}
                    {odd.is_exchange && <div className="text-amber-300">Exchange</div>}
                    {odd.playable_it === false && <div className="text-red-300">Non verificata come giocabile in Italia</div>}
                  </td>
                  <td className="p-3 text-xs">{odd.last_update ? new Date(odd.last_update).toLocaleString() : '—'}</td>
                  <td className="p-3">{odd.is_stale ? <span className="text-red-300">Stale / non verificata</span> : <span className="text-emerald-300">Aggiornata</span>}</td>
                </tr>
              ))}
              {odds.length === 0 && <tr><td className="p-4 text-center text-gray-400" colSpan={7}>Carica il feed per visualizzare le quote disponibili.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
};

export default Matches;
