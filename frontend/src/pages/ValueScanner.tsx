import React, { useEffect, useState } from 'react';
import { getValueScanner } from '../services/api';

type Opportunity = {
  match: string;
  market: string;
  selection: string;
  odds: number;
  model_prob: number;
  ev: number;
  value_score: number;
};

type ScannerResponse = {
  items?: Opportunity[];
  status?: string;
  message?: string;
};

const ValueScanner = () => {
  const [data, setData] = useState<ScannerResponse>({});
  const [error, setError] = useState('');

  useEffect(() => {
    getValueScanner()
      .then(res => setData(res.data))
      .catch(() => setError('Impossibile recuperare lo stato dello scanner.'));
  }, []);

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-bold">Value Scanner</h2>
        <p className="mt-1 text-sm text-gray-400">Le opportunità vengono mostrate solo quando dati e probabilità sono verificabili.</p>
      </div>
      {error && <div role="alert" className="rounded border border-red-800 p-3 text-sm text-red-300">{error}</div>}
      {data.message && (
        <div className="rounded border border-amber-800 bg-amber-950/20 p-4">
          <div className="font-semibold text-amber-200">{data.status ?? 'Scanner non disponibile'}</div>
          <p className="mt-1 text-sm text-amber-100">{data.message}</p>
        </div>
      )}
      <div className="overflow-x-auto rounded border border-gray-700">
        <table className="w-full border-collapse text-left text-sm">
          <thead className="bg-gray-800 text-gray-300">
            <tr>
              <th className="p-3">Match</th><th className="p-3">Mercato</th><th className="p-3">Selezione</th>
              <th className="p-3">Quota</th><th className="p-3">Probabilità</th><th className="p-3">EV</th><th className="p-3">Score</th>
            </tr>
          </thead>
          <tbody>
            {(data.items ?? []).map((opp, idx) => (
              <tr key={idx} className="border-t border-gray-700">
                <td className="p-3">{opp.match}</td><td className="p-3">{opp.market}</td><td className="p-3">{opp.selection}</td>
                <td className="p-3">{opp.odds.toFixed(2)}</td><td className="p-3">{(opp.model_prob * 100).toFixed(1)}%</td>
                <td className="p-3">{(opp.ev * 100).toFixed(1)}%</td><td className="p-3">{opp.value_score}</td>
              </tr>
            ))}
            {(!data.items || data.items.length === 0) && (
              <tr><td className="p-4 text-center text-gray-400" colSpan={7}>Nessuna opportunità verificata disponibile. NO BET.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
};

export default ValueScanner;
