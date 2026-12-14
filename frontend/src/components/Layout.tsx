import React from 'react';
import { isDemoMode } from '../services/api';
import { Link, useLocation } from 'react-router-dom';

type LayoutProps = { children: React.ReactNode; onLogout: () => void };
const primaryNav = [
  { to: '/', label: 'Home', icon: '⌂' },
  { to: '/best-bets', label: 'Opportunità', icon: '✦' },
  { to: '/matches', label: 'Partite', icon: '⚽' },
  { to: '/market-lab', label: 'Quote', icon: '◈' },
  { to: '/historical', label: 'Performance', icon: '◷' },
];
const advancedNav = [
  { to: '/dossier', label: 'Dossier prepartita' },
  { to: '/value-scanner', label: 'Value Scanner' },
  { to: '/tickets', label: 'Calcolatore' },\n  { to: '/bet-ledger', label: 'Registro scommesse & CLV' },
  { to: '/settings', label: 'Fonti e impostazioni' },
];

const Layout = ({ children, onLogout }: LayoutProps) => {
  const location = useLocation();
  return <div className="min-h-screen bg-[#0b1020] text-slate-100">
    <header className="sticky top-0 z-30 border-b border-slate-800/90 bg-[#0b1020]/95 backdrop-blur">
      <div className="mx-auto flex max-w-[1600px] flex-wrap items-center justify-between gap-3 px-4 py-3 lg:px-7">
        <Link to="/" className="flex items-center gap-3"><span className="grid h-9 w-9 place-items-center rounded-xl bg-blue-500/15 text-lg text-blue-300">BI</span><span><strong className="block text-sm tracking-wide">BETTING INTELLIGENCE</strong><small className="text-[10px] uppercase tracking-[.18em] text-slate-500">Football research</small></span></Link>
        <div className="flex items-center gap-2"><span className={isDemoMode ? "hidden rounded-full border border-violet-800 bg-violet-950/40 px-3 py-1 text-xs text-violet-200 sm:inline-flex" : "hidden rounded-full border border-emerald-900/80 bg-emerald-950/40 px-3 py-1 text-xs text-emerald-300 sm:inline-flex"}>{isDemoMode ? "Preview demo · dati sintetici" : "Sessione privata"}</span><button onClick={onLogout} className="rounded-lg border border-slate-700 px-3 py-2 text-xs text-slate-300 transition hover:border-slate-500 hover:bg-slate-800">Esci</button></div>
      </div>
      <nav className="mx-auto flex max-w-[1600px] items-center gap-1 overflow-x-auto px-3 pb-2 lg:px-6" aria-label="Navigazione principale">
        {primaryNav.map(item => {
          const active = item.to === '/' ? location.pathname === '/' : location.pathname.startsWith(item.to);
          return <Link key={item.to} to={item.to} aria-current={active ? 'page' : undefined} className={`flex shrink-0 items-center gap-2 rounded-lg px-3 py-2 text-sm transition ${active ? 'bg-blue-500/15 text-blue-200 ring-1 ring-blue-400/20' : 'text-slate-400 hover:bg-slate-800 hover:text-white'}`}><span aria-hidden="true">{item.icon}</span>{item.label}</Link>;
        })}
        <details className="relative shrink-0">
          <summary className={`cursor-pointer list-none rounded-lg px-3 py-2 text-sm transition hover:bg-slate-800 hover:text-white ${advancedNav.some(item => location.pathname.startsWith(item.to)) ? 'bg-slate-800 text-white' : 'text-slate-400'}`}>Strumenti <span aria-hidden="true">⌄</span></summary>
          <div className="absolute right-0 top-full z-40 mt-2 min-w-52 rounded-xl border border-slate-700 bg-[#111827] p-2 shadow-2xl">
            {advancedNav.map(item => <Link key={item.to} to={item.to} className={`block rounded-lg px-3 py-2 text-sm transition hover:bg-slate-800 hover:text-white ${location.pathname.startsWith(item.to) ? 'bg-blue-500/15 text-blue-200' : 'text-slate-300'}`}>{item.label}</Link>)}
          </div>
        </details>
      </nav>
    </header>
    <main className="mx-auto max-w-[1600px] p-4 sm:p-5 lg:p-7">{children}</main>
    <footer className="mx-auto max-w-[1600px] px-5 pb-6 text-xs text-slate-600">Dati soggetti a copertura, ritardi e licenze delle fonti. Strumento di analisi, non garanzia di risultato.</footer>
  </div>;
};
export default Layout;
