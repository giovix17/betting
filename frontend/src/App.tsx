import React, { useState, useEffect } from 'react';
import { Cpu, RefreshCw, ChevronRight, PlusCircle, DollarSign, X, DownloadCloud } from 'lucide-react';

export default function App() {
  const [matches, setMatches] = useState<any[]>([]);
  const [selectedMatchId, setSelectedMatchId] = useState<string | null>(null);
  const [matchDetail, setMatchDetail] = useState<any>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [syncing, setSyncing] = useState<boolean>(false);

  const [showMatchModal, setShowMatchModal] = useState<boolean>(false);
  const [showOddsModal, setShowOddsModal] = useState<boolean>(false);

  const [newMatch, setNewMatch] = useState({
    id: '',
    competition: 'Serie A',
    home_team: '',
    away_team: '',
    home_xg: 1.5,
    away_xg: 1.2,
    home_corner: 5.0,
    away_corner: 4.0,
    data_confidence: 90.0
  });

  const [newOdd, setNewOdd] = useState({
    market: '1X2',
    selection: '1',
    line: '',
    odds: ''
  });

  const fetchMatches = async () => {
    setLoading(true);
    try {
      const res = await fetch('http://127.0.0.1:8000/api/matches/today');
      const data = await res.json();
      setMatches(data);
      if (data.length > 0 && !selectedMatchId) {
        setSelectedMatchId(data[0].id);
      }
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  };

  const syncLiveMatches = async () => {
    setSyncing(true);
    try {
      await fetch('http://127.0.0.1:8000/api/matches/sync-live', { method: 'POST' });
      await fetchMatches();
    } catch (e) {
      console.error(e);
    } finally {
      setSyncing(false);
    }
  };

  const fetchDetail = async (id: string) => {
    try {
      const res = await fetch(`http://127.0.0.1:8000/api/matches/${id}`);
      setMatchDetail(await res.json());
    } catch (e) {
      console.error(e);
    }
  };

  useEffect(() => {
    fetchMatches();
  }, []);

  useEffect(() => {
    if (selectedMatchId) {
      fetchDetail(selectedMatchId);
    }
  }, [selectedMatchId]);

  const handleCreateMatch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newMatch.home_team || !newMatch.away_team) return;

    const matchId = newMatch.id || `match_${Date.now()}`;
    const payload = { ...newMatch, id: matchId };

    try {
      const res = await fetch('http://127.0.0.1:8000/api/matches/add', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      if (res.ok) {
        setShowMatchModal(false);
        setNewMatch({
          id: '',
          competition: 'Serie A',
          home_team: '',
          away_team: '',
          home_xg: 1.5,
          away_xg: 1.2,
          home_corner: 5.0,
          away_corner: 4.0,
          data_confidence: 90.0
        });
        await fetchMatches();
        setSelectedMatchId(matchId);
      }
    } catch (err) {
      console.error('Errore creazione match:', err);
    }
  };

  const handleAddOdd = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedMatchId || !newOdd.odds) return;

    const payload = {
      match_id: selectedMatchId,
      market: newOdd.market,
      selection: newOdd.selection,
      line: newOdd.line ? parseFloat(newOdd.line) : null,
      odds: parseFloat(newOdd.odds)
    };

    try {
      const res = await fetch('http://127.0.0.1:8000/api/odds/manual', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      if (res.ok) {
        setShowOddsModal(false);
        setNewOdd({ market: '1X2', selection: '1', line: '', odds: '' });
        await fetchDetail(selectedMatchId);
      }
    } catch (err) {
      console.error('Errore inserimento quota:', err);
    }
  };

  return (
    <div className="min-h-screen bg-[#0d1117] text-gray-100 font-mono flex flex-col">
      <header className="border-b border-gray-800 p-4 flex justify-between items-center bg-[#161b22]">
        <div className="flex items-center gap-3">
          <Cpu className="text-emerald-400 w-6 h-6" />
          <h1 className="text-base font-bold uppercase tracking-wider text-white">
            Sports Betting Value Intelligence Platform
          </h1>
        </div>
        <div className="flex items-center gap-3">
          <button
            onClick={syncLiveMatches}
            disabled={syncing}
            className="flex items-center gap-1.5 bg-blue-600 hover:bg-blue-500 text-white font-semibold px-3 py-1 text-xs rounded"
          >
            <DownloadCloud className={`w-4 h-4 ${syncing ? 'animate-bounce' : ''}`} />
            {syncing ? 'Scaricamento...' : 'Importa Palinsesto Oggi'}
          </button>
          <button
            onClick={() => setShowMatchModal(true)}
            className="flex items-center gap-1.5 bg-emerald-600 hover:bg-emerald-500 text-black font-semibold px-3 py-1 text-xs rounded"
          >
            <PlusCircle className="w-4 h-4" />
            Aggiungi Partita
          </button>
          <button
            onClick={fetchMatches}
            className="flex items-center gap-2 bg-gray-800 hover:bg-gray-700 px-3 py-1 text-xs rounded border border-gray-700 text-gray-300"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            Aggiorna
          </button>
        </div>
      </header>

      <div className="flex flex-1 overflow-hidden">
        <aside className="w-80 border-r border-gray-800 p-4 overflow-y-auto bg-[#0d1117]">
          <div className="flex justify-between items-center mb-3">
            <h2 className="text-xs uppercase font-bold text-gray-400 tracking-wider">
              Partite In Palinsesto ({matches.length})
            </h2>
          </div>
          <div className="space-y-2">
            {matches.map((m) => (
              <button
                key={m.id}
                onClick={() => setSelectedMatchId(m.id)}
                className={`w-full text-left p-3 rounded border text-xs transition-all ${
                  selectedMatchId === m.id
                    ? 'bg-[#1f242c] border-emerald-500 text-white shadow'
                    : 'bg-[#161b22] border-gray-800 text-gray-400 hover:border-gray-700'
                }`}
              >
                <div className="flex justify-between items-center">
                  <span className="text-[10px] text-gray-500 uppercase">{m.competition}</span>
                  <span className="text-[10px] bg-emerald-950 text-emerald-400 border border-emerald-900 px-1.5 py-0.2 rounded">
                    {m.lineups_status}
                  </span>
                </div>
                <div className="font-bold text-sm mt-1 text-gray-200">
                  {m.home_team} vs {m.away_team}
                </div>
                <div className="text-[11px] text-gray-500 mt-1 flex justify-between">
                  <span>Data Conf: {m.data_confidence}%</span>
                  <ChevronRight className="w-3.5 h-3.5" />
                </div>
              </button>
            ))}
          </div>
        </aside>

        <main className="flex-1 p-6 overflow-y-auto bg-[#0d1117]">
          {matchDetail ? (
            <div>
              <div className="bg-[#161b22] border border-gray-800 rounded p-4 mb-6 flex justify-between items-center">
                <div>
                  <span className="text-xs text-gray-500 uppercase">{matchDetail.match.competition}</span>
                  <h2 className="text-2xl font-bold text-white mt-0.5">
                    {matchDetail.match.home_team} vs {matchDetail.match.away_team}
                  </h2>
                  <p className="text-xs text-emerald-400 mt-1">
                    50,000 Simulazioni Monte Carlo • Formazione: {matchDetail.match.lineups_status}
                  </p>
                </div>
                <div className="flex items-center gap-4">
                  <div className="text-right text-xs">
                    <div className="text-gray-400">Parametri Input</div>
                    <div className="text-gray-200 mt-1">
                      xG: <span className="text-emerald-400">{matchDetail.match.home_stats.xG}</span> - <span className="text-emerald-400">{matchDetail.match.away_stats.xG}</span>
                    </div>
                  </div>
                  <button
                    onClick={() => setShowOddsModal(true)}
                    className="flex items-center gap-1.5 bg-amber-500 hover:bg-amber-400 text-black font-semibold px-3 py-1.5 text-xs rounded"
                  >
                    <DollarSign className="w-4 h-4" />
                    + Inserisci Quota Sisal
                  </button>
                </div>
              </div>

              <div className="bg-[#161b22] border border-gray-800 rounded">
                <div className="p-3 border-b border-gray-800 text-xs font-bold uppercase tracking-wider text-gray-300">
                  Mercati Sisal Analizzati vs Probabilità Modello
                </div>
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-gray-800 text-gray-500 bg-[#0d1117]">
                      <th className="p-3">Mercato</th>
                      <th className="p-3">Selezione</th>
                      <th className="p-3">Quota Sisal</th>
                      <th className="p-3">Model Prob</th>
                      <th className="p-3">Fair Odds</th>
                      <th className="p-3">Edge</th>
                      <th className="p-3">EV</th>
                      <th className="p-3">Robustezza</th>
                      <th className="p-3">Score</th>
                      <th className="p-3">Verdetto</th>
                    </tr>
                  </thead>
                  <tbody>
                    {matchDetail.markets.map((m: any, idx: number) => (
                      <tr key={idx} className="border-b border-gray-800/60 hover:bg-[#1f242c]">
                        <td className="p-3 text-gray-300">{m.market}</td>
                        <td className="p-3 font-bold text-white">
                          {m.selection} {m.line ? `(${m.line})` : ''}
                        </td>
                        <td className="p-3 text-amber-400 font-bold">{m.bookmaker_odds.toFixed(2)}</td>
                        <td className="p-3">{(m.model_probability * 100).toFixed(1)}%</td>
                        <td className="p-3 text-gray-400">{m.fair_odds.toFixed(2)}</td>
                        <td className="p-3 text-cyan-400">{m.edge > 0 ? `+${(m.edge * 100).toFixed(1)}%` : '0%'}</td>
                        <td className={`p-3 font-bold ${m.ev > 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                          {m.ev > 0 ? `+${(m.ev * 100).toFixed(1)}%` : `${(m.ev * 100).toFixed(1)}%`}
                        </td>
                        <td className="p-3">
                          <span className={`px-2 py-0.5 rounded text-[10px] ${
                            m.robustness === 'ROBUST' ? 'bg-emerald-950 text-emerald-400 border border-emerald-800' : 'bg-yellow-950 text-yellow-400 border border-yellow-800'
                          }`}>
                            {m.robustness}
                          </span>
                        </td>
                        <td className="p-3 font-bold text-white">{m.value_score}</td>
                        <td className="p-3">
                          <span className={`px-2 py-0.5 rounded font-bold text-[10px] ${
                            m.verdict === 'BET' ? 'bg-emerald-500 text-black' :
                            m.verdict === 'SMALL BET' ? 'bg-yellow-500 text-black' : 'bg-gray-800 text-gray-400'
                          }`}>
                            {m.verdict}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ) : (
            <div className="text-gray-500 text-sm">Nessuna partita selezionata.</div>
          )}
        </main>
      </div>

      {showMatchModal && (
        <div className="fixed inset-0 bg-black/80 flex items-center justify-center p-4 z-50">
          <div className="bg-[#161b22] border border-gray-700 rounded w-full max-w-md p-5">
            <div className="flex justify-between items-center mb-4">
              <h3 className="text-sm font-bold uppercase text-white">Crea Nuova Partita</h3>
              <button onClick={() => setShowMatchModal(false)} className="text-gray-400 hover:text-white">
                <X className="w-4 h-4" />
              </button>
            </div>
            <form onSubmit={handleCreateMatch} className="space-y-3 text-xs">
              <div>
                <label className="text-gray-400 block mb-1">Competizione</label>
                <input
                  type="text"
                  required
                  value={newMatch.competition}
                  onChange={(e) => setNewMatch({ ...newMatch, competition: e.target.value })}
                  className="w-full bg-[#0d1117] border border-gray-700 rounded p-2 text-white"
                />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="text-gray-400 block mb-1">Squadra Casa</label>
                  <input
                    type="text"
                    required
                    value={newMatch.home_team}
                    onChange={(e) => setNewMatch({ ...newMatch, home_team: e.target.value })}
                    className="w-full bg-[#0d1117] border border-gray-700 rounded p-2 text-white"
                  />
                </div>
                <div>
                  <label className="text-gray-400 block mb-1">Squadra Ospite</label>
                  <input
                    type="text"
                    required
                    value={newMatch.away_team}
                    onChange={(e) => setNewMatch({ ...newMatch, away_team: e.target.value })}
                    className="w-full bg-[#0d1117] border border-gray-700 rounded p-2 text-white"
                  />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="text-gray-400 block mb-1">xG Atteso Casa</label>
                  <input
                    type="number"
                    step="0.05"
                    required
                    value={newMatch.home_xg}
                    onChange={(e) => setNewMatch({ ...newMatch, home_xg: parseFloat(e.target.value) })}
                    className="w-full bg-[#0d1117] border border-gray-700 rounded p-2 text-white"
                  />
                </div>
                <div>
                  <label className="text-gray-400 block mb-1">xG Atteso Trasferta</label>
                  <input
                    type="number"
                    step="0.05"
                    required
                    value={newMatch.away_xg}
                    onChange={(e) => setNewMatch({ ...newMatch, away_xg: parseFloat(e.target.value) })}
                    className="w-full bg-[#0d1117] border border-gray-700 rounded p-2 text-white"
                  />
                </div>
              </div>
              <div className="flex justify-end gap-2 pt-3">
                <button
                  type="button"
                  onClick={() => setShowMatchModal(false)}
                  className="px-3 py-1.5 rounded bg-gray-800 text-gray-300"
                >
                  Annulla
                </button>
                <button
                  type="submit"
                  className="px-3 py-1.5 rounded bg-emerald-600 text-black font-semibold hover:bg-emerald-500"
                >
                  Salva Partita
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {showOddsModal && (
        <div className="fixed inset-0 bg-black/80 flex items-center justify-center p-4 z-50">
          <div className="bg-[#161b22] border border-gray-700 rounded w-full max-w-sm p-5">
            <div className="flex justify-between items-center mb-4">
              <h3 className="text-sm font-bold uppercase text-white">Aggiungi Quota Sisal</h3>
              <button onClick={() => setShowOddsModal(false)} className="text-gray-400 hover:text-white">
                <X className="w-4 h-4" />
              </button>
            </div>
            <form onSubmit={handleAddOdd} className="space-y-3 text-xs">
              <div>
                <label className="text-gray-400 block mb-1">Mercato</label>
                <select
                  value={newOdd.market}
                  onChange={(e) => {
                    const m = e.target.value;
                    setNewOdd({
                      ...newOdd,
                      market: m,
                      selection: m === '1X2' ? '1' : m === 'BTTS' ? 'YES' : 'OVER',
                      line: m === 'TOTAL_GOALS' ? '2.5' : ''
                    });
                  }}
                  className="w-full bg-[#0d1117] border border-gray-700 rounded p-2 text-white"
                >
                  <option value="1X2">1X2</option>
                  <option value="TOTAL_GOALS">Under / Over</option>
                  <option value="BTTS">Goal / No Goal</option>
                </select>
              </div>

              {newOdd.market === '1X2' && (
                <div>
                  <label className="text-gray-400 block mb-1">Esito</label>
                  <select
                    value={newOdd.selection}
                    onChange={(e) => setNewOdd({ ...newOdd, selection: e.target.value })}
                    className="w-full bg-[#0d1117] border border-gray-700 rounded p-2 text-white"
                  >
                    <option value="1">1 (Casa)</option>
                    <option value="X">X (Pareggio)</option>
                    <option value="2">2 (Trasferta)</option>
                  </select>
                </div>
              )}

              {newOdd.market === 'TOTAL_GOALS' && (
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="text-gray-400 block mb-1">Tipo</label>
                    <select
                      value={newOdd.selection}
                      onChange={(e) => setNewOdd({ ...newOdd, selection: e.target.value })}
                      className="w-full bg-[#0d1117] border border-gray-700 rounded p-2 text-white"
                    >
                      <option value="OVER">OVER</option>
                      <option value="UNDER">UNDER</option>
                    </select>
                  </div>
                  <div>
                    <label className="text-gray-400 block mb-1">Linea Goal</label>
                    <input
                      type="number"
                      step="1"
                      value={newOdd.line}
                      onChange={(e) => setNewOdd({ ...newOdd, line: e.target.value })}
                      className="w-full bg-[#0d1117] border border-gray-700 rounded p-2 text-white"
                    />
                  </div>
                </div>
              )}

              {newOdd.market === 'BTTS' && (
                <div>
                  <label className="text-gray-400 block mb-1">Entrambe Segnano</label>
                  <select
                    value={newOdd.selection}
                    onChange={(e) => setNewOdd({ ...newOdd, selection: e.target.value })}
                    className="w-full bg-[#0d1117] border border-gray-700 rounded p-2 text-white"
                  >
                    <option value="YES">Goal (Sì)</option>
                    <option value="NO">No Goal (No)</option>
                  </select>
                </div>
              )}

              <div>
                <label className="text-gray-400 block mb-1">Quota Sisal</label>
                <input
                  type="number"
                  step="0.01"
                  required
                  placeholder="Es. 2.15"
                  value={newOdd.odds}
                  onChange={(e) => setNewOdd({ ...newOdd, odds: e.target.value })}
                  className="w-full bg-[#0d1117] border border-gray-700 rounded p-2 text-white font-bold"
                />
              </div>

              <div className="flex justify-end gap-2 pt-3">
                <button
                  type="button"
                  onClick={() => setShowOddsModal(false)}
                  className="px-3 py-1.5 rounded bg-gray-800 text-gray-300"
                >
                  Annulla
                </button>
                <button
                  type="submit"
                  className="px-3 py-1.5 rounded bg-amber-500 text-black font-semibold hover:bg-amber-400"
                >
                  Salva Quota
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
