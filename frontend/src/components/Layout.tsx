import React, { useRef } from 'react';
import { isDemoMode } from '../services/api';
import { Link, useLocation } from 'react-router-dom';

type LayoutProps = { children: React.ReactNode; onLogout: () => void };
const primaryNav = [
  { to: '/', label: 'Panoramica', icon: '⌂' },
  { to: '/matches', label: 'Partite', icon: '⚽' },
  { to: '/dossier', label: 'Analisi', icon: '▤' },
  { to: '/quotes', label: 'Quote', icon: '↗' },
];
const researchNav = [
  { to: '/intelligence', label: 'Intelligence Center', description: 'Matching, qualità dati, archivio e performance' },
  { to: '/historical', label: 'Storico e modelli', description: 'Risultati, backtest e calibrazione' },
  { to: '/bet-ledger', label: 'Le mie giocate', description: 'Registro e rendimento personale' },
  { to: '/tickets', label: 'Calcolatore', description: 'Calcolo matematico delle quote' },
  { to: '/value-scanner', label: 'Scanner sperimentale', description: 'Non genera segnali finché i modelli non sono validati' },
  { to: '/settings', label: 'Fonti e impostazioni', description: 'Provider, copertura e limiti API' },
];
const Layout = ({ children, onLogout }: LayoutProps) => {
  const location = useLocation();
  const researchActive = researchNav.some(item => location.pathname.startsWith(item.to));
  const researchMenu = useRef<HTMLDetailsElement>(null);
  return <div className="min-h-screen bg-[#080d18] text-slate-100">
    <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-[#080d18]/95 backdrop-blur-xl">
      <div className="mx-auto flex max-w-[1440px] items-center justify-between gap-4 px-4 py-3 sm:px-6">
        <Link to="/" className="flex min-w-0 items-center gap-3">
          <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-cyan-400 text-sm font-black text-slate-950">BI</span>
          <span className="min-w-0"><strong className="block truncate text-sm font-bold tracking-wide text-white">BETTING INTELLIGENCE</strong><small className="block text-[10px] tracking-wider text-slate-500">FOOTBALL · SISAL · TOP 5</small></span>
        </Link>
        <div className="flex items-center gap-2">
          <span className={isDemoMode ? "hidden rounded-full border border-violet-800 bg-violet-950/40 px-3 py-1 text-[11px] text-violet-200 sm:inline-flex" : "hidden rounded-full border border-emerald-900/80 bg-emerald-950/40 px-3 py-1 text-[11px] text-emerald-300 sm:inline-flex"}>{isDemoMode ? "Modalità demo" : "Area privata"}</span>
          <button onClick={onLogout} className="rounded-lg border border-slate-700 px-3 py-2 text-xs text-slate-300 transition hover:border-slate-500 hover:bg-slate-800">Esci</button>
        </div>
      </div>
      <nav className="mx-auto flex max-w-[1440px] items-center gap-1 overflow-x-auto px-3 pb-3 sm:px-5" aria-label="Navigazione principale">
        {primaryNav.map(item => {
          const active = item.to === '/' ? location.pathname === '/' : item.to === '/dossier' ? location.pathname.startsWith('/dossier') || location.pathname.startsWith('/match/') : location.pathname.startsWith(item.to);
          return <Link key={item.to} to={item.to} aria-current={active ? 'page' : undefined} className={`flex shrink-0 items-center gap-2 rounded-xl px-3 py-2.5 text-sm font-medium transition ${active ? 'bg-cyan-400 text-slate-950 shadow-lg shadow-cyan-950/30' : 'text-slate-400 hover:bg-slate-800/80 hover:text-white'}`}><span aria-hidden="true">{item.icon}</span>{item.label}</Link>;
        })}
        <details ref={researchMenu} className="relative ml-auto shrink-0">
          <summary className={`cursor-pointer list-none rounded-xl px-3.5 py-2.5 text-sm font-medium transition hover:bg-slate-800 hover:text-white ${researchActive ? 'bg-slate-800 text-white' : 'text-slate-400'}`}>Altro <span aria-hidden="true">⌄</span></summary>
          <div className="absolute right-0 top-full z-40 mt-2 w-72 rounded-2xl border border-slate-700 bg-[#111a2b] p-2 shadow-2xl">
            {researchNav.map(item => <Link key={item.to} to={item.to} onClick={() => { if (researchMenu.current) researchMenu.current.open = false; }} className={`block rounded-xl px-3 py-2.5 transition hover:bg-slate-800 ${location.pathname.startsWith(item.to) ? 'bg-cyan-400/10 text-cyan-200' : 'text-slate-200'}`}><span className="block text-sm font-medium">{item.label}</span><span className="mt-0.5 block text-[11px] text-slate-500">{item.description}</span></Link>)}
          </div>
        </details>
      </nav>
    </header>
    <main className="mx-auto min-h-[calc(100vh-150px)] max-w-[1440px] px-4 py-6 sm:px-6 lg:py-8">{children}</main>
    <footer className="mx-auto max-w-[1440px] px-6 pb-6 text-[11px] text-slate-600">Le quote sono osservazioni provenienti da un feed aggregato con filtro Sisal, non conferme di eseguibilità. Nessun segnale viene mostrato come valido senza dati e modelli verificati.</footer>
  </div>;
};
export default Layout;
