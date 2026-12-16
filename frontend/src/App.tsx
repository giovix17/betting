import React, { FormEvent, useEffect, useState } from 'react';
import { HashRouter, Routes, Route, Navigate } from 'react-router-dom';
import Layout from './components/Layout';
import Dashboard from './pages/Dashboard';
import Matches from './pages/Matches';
import Dossier from './pages/Dossier';
import ValueScanner from './pages/ValueScanner';
import MatchDetail from './pages/MatchDetail';
import TicketBuilder from './pages/TicketBuilder';
import BetLedger from './pages/BetLedger';
import Settings from './pages/Settings';
import Historical from './pages/Historical';
import QuoteCenter from './pages/QuoteCenter';
import IntelligenceCenter from './pages/IntelligenceCenter';
import { getSession, login, logout } from './services/api';

function LoginScreen({ onLogin }: { onLogin: (password: string) => Promise<void> }) {
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(''); setSubmitting(true);
    try { await onLogin(password); }
    catch (err: any) {
      const status = err?.response?.status;
      setError(status === 401 ? 'Password non corretta.' : status === 429 ? 'Troppi tentativi di accesso. Attendi qualche minuto prima di riprovare.' : status === 503 ? 'Autenticazione non ancora configurata sul server.' : status === 403 ? 'Origine della richiesta non autorizzata. Verifica il dominio configurato.' : 'Server non raggiungibile. Riprova tra poco.');
    } finally { setSubmitting(false); }
  }
  return <main className="min-h-screen flex items-center justify-center bg-[#0d1117] px-4 text-gray-100"><form onSubmit={handleSubmit} className="w-full max-w-sm rounded-2xl border border-gray-800 bg-[#151b23] p-8 shadow-2xl">
    <div className="mb-6"><p className="text-xs font-semibold uppercase tracking-[0.2em] text-blue-400">Private workspace</p><h1 className="mt-3 text-2xl font-bold">Betting Intelligence</h1><p className="mt-2 text-sm text-gray-400">Inserisci la password per accedere alla piattaforma.</p></div>
    <label htmlFor="password" className="mb-2 block text-sm font-medium text-gray-300">Password di accesso</label><input id="password" type="password" autoComplete="current-password" value={password} onChange={event => setPassword(event.target.value)} required className="w-full rounded-lg border border-gray-700 bg-[#0d1117] px-4 py-3 text-white outline-none transition focus:border-blue-500" placeholder="Password" />
    {error && <p role="alert" className="mt-3 text-sm text-red-400">{error}</p>}<button type="submit" disabled={submitting || !password} className="mt-5 w-full rounded-lg bg-blue-600 px-4 py-3 font-semibold text-white transition hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50">{submitting ? 'Accesso in corso…' : 'Accedi'}</button>
    <p className="mt-5 text-center text-xs text-gray-500">Accesso personale protetto da sessione sicura.</p>
  </form></main>;
}
function App() {
  const [authenticated, setAuthenticated] = useState(false);
  const [checking, setChecking] = useState(true);
  useEffect(() => {
    const handleExpiredSession = () => setAuthenticated(false);
    window.addEventListener('betting:session-expired', handleExpiredSession);
    getSession().then(() => setAuthenticated(true)).catch(() => setAuthenticated(false)).finally(() => setChecking(false));
    return () => window.removeEventListener('betting:session-expired', handleExpiredSession);
  }, []);
  async function handleLogin(password: string) { await login(password); setAuthenticated(true); }
  async function handleLogout() { try { await logout(); } finally { setAuthenticated(false); } }
  if (checking) return <main className="min-h-screen flex items-center justify-center bg-[#0d1117] text-sm text-gray-400">Verifica della sessione…</main>;
  if (!authenticated) return <LoginScreen onLogin={handleLogin} />;
  return <HashRouter><Layout onLogout={handleLogout}><Routes>
    <Route path="/" element={<Dashboard />} />
    <Route path="/matches" element={<Matches />} />
    <Route path="/dossier" element={<Dossier />} />
    <Route path="/quotes" element={<QuoteCenter />} />
    <Route path="/market-lab" element={<Navigate to="/quotes?view=archive" replace />} />
    <Route path="/best-bets" element={<Navigate to="/quotes?view=board" replace />} />
    <Route path="/value-scanner" element={<ValueScanner />} />
    <Route path="/match/:id" element={<MatchDetail />} />
    <Route path="/tickets" element={<TicketBuilder />} />
    <Route path="/bet-ledger" element={<BetLedger />} />
    <Route path="/settings" element={<Settings />} />
    <Route path="/historical" element={<Historical />} />
    <Route path="/intelligence" element={<IntelligenceCenter />} />
    <Route path="*" element={<Navigate to="/" replace />} />
  </Routes></Layout></HashRouter>;
}
export default App;
