import React, { useEffect, useState } from 'react';
import { getTodayMatches, getValueScanner } from '../services/api';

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

const Dashboard = () => {
  const [matchData, setMatchData] = useState<MatchResponse>({});
  const [scannerData, setScannerData] = useState<ScannerResponse>({});
  const [error, setError] = useState('');

  useEffect(() => {
    Promise.all([getTodayMatches(), getValueScanner()])
      .then(([matches, scanner]) => {
        setMatchData(matches.data);
        setScannerData(scanner.data);
      })
      .catch(() => setError('Backend non raggiungibile. Verifica che il servizio API sia avviato.'));
  }, []);

  const matchCount = matchData.items?.length ?? 0;
  const opportunityCount = scannerData.items?.length ?? 0;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold">Betting Intelligence</h1>
        <p className="mt-1 text-sm text-gray-400">Stato operativo e qualità dei dati</p>
      </div>
      {error && <div role="alert" className="rounded border border-red-800 bg-red-950/40 p-3 text-sm text-red-300">{error}</div>}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <div className="rounded border border-gray-700 bg-gray-800 p-4">
          <div className="text-sm text-gray-400">Partite disponibili</div>
          <div className="mt-2 text-2xl font-semibold">{matchCount}</div>
        </div>
        <div className="rounded border border-gray-700 bg-gray-800 p-4">
          <div className="text-sm text-gray-400">Opportunità verificate</div>
          <div className="mt-2 text-2xl font-semibold">{opportunityCount}</div>
        </div>
        <div className="rounded border border-gray-700 bg-gray-800 p-4">
          <div className="text-sm text-gray-400">Modalità dati</div>
          <div className="mt-2 text-2xl font-semibold">{matchData.data_mode ?? '—'}</div>
        </div>
      </div>
      {(matchData.warning || matchData.message || scannerData.message) && (
        <section className="space-y-2 rounded border border-amber-800 bg-amber-950/20 p-4 text-sm text-amber-200">
          <h2 className="font-semibold">Stato delle fonti</h2>
          {matchData.warning && <p>{matchData.warning}</p>}
          {matchData.message && <p>{matchData.message}</p>}
          {scannerData.message && <p>{scannerData.message}</p>}
        </section>
      )}
    </div>
  );
};

export default Dashboard;
