import React from 'react';
import { isDemoMode } from '../services/api';
import { Link, useLocation } from 'react-router-dom';

type LayoutProps = { children: React.ReactNode; onLogout: () => void };
const primaryNav = [
  { to: '/', label: 'Panoramica', icon: '⌂' },
  { to: '/matches', label: 'Partite', icon: '⚽' },
  { to: '/dossier', label: 'Analisi', icon: '▤' },
  { to: '/quotes', label: 'Quote', icon: '↗' },
];
const secondaryNav = [
  { to: '/historical', label: 'Storico e modelli', description: 'Validazione e calibrazione' },
  { to: '/intelligence', label: 'Intelligence', description: 'Qualità e performance dati' },
  { to: '/bet-ledger', label: 'Registro giocate', description: 'Tracciamento personale' },
  { to: '/tickets', label: 'Calcolatore', description: 'Calcolo quote' },
  { to: '/value-scanner', label: 'Value Scanner', description: 'Sperimentale · non validato' },
  { to: '/settings', label: 'Impostazioni', description: 'Fonti e diagnostica' },
];
const allNav = [...primaryNav, ...secondaryNav];
const pageName = (path: string) => allNav.find(item => item.to !== '/' && path.startsWith(item.to))?.label ?? 'Panoramica';

const NavLink = ({ item, active }: { item: typeof primaryNav[number] | typeof secondaryNav[number]; active: boolean }) => (
  <Link to={item.to} aria-current={active ? 'page' : undefined}
    className={`group flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm transition ${active ? 'bg-cyan-300 text-slate-950 font-semibold' : 'text-slate-400 hover:bg-slate-800 hover:text-white'}`}>
    {'icon' in item && <span className="w-5 text-center text-base" aria-hidden="true">{item.icon}</span>}
    <span className="min-w-0 flex-1">
      <span className="block">{item.label}</span>
      {'description' in item && <span className={`mt-0.5 block text-[10px] ${active ? 'text-slate-700' : 'text-slate-500'}`}>{item.description}</span>}
    </span>
    {active && <span className="h-1.5 w-1.5 rounded-full bg-slate-950" />}
  </Link>
);

const Layout = ({ children, onLogout }: LayoutProps) => {
  const location = useLocation();
  const active = (path: string) => path === '/' ? location.pathname === '/' : path === '/dossier'
    ? location.pathname.startsWith('/dossier') || location.pathname.startsWith('/match/')
    : location.pathname.startsWith(path);

  return <div className="min-h-screen bg-[#080d18] text-slate-100">
    <aside className="fixed inset-y-0 left-0 z-40 hidden w-64 flex-col border-r border-slate-800/80 bg-[#0b1220] px-4 py-5 lg:flex">
      <Link to="/" className="flex items-center gap-3 px-2">
        <span className="grid h-10 w-10 place-items-center rounded-xl bg-cyan-300 text-sm font-black text-slate-950">BI</span>
        <span><strong className="block text-xs font-bold tracking-[.12em] text-white">BETTING INTELLIGENCE</strong><small className="mt-1 block text-[10px] tracking-wider text-slate-500">FOOTBALL · TOP 5</small></span>
      </Link>
      <div className="mt-9 px-3 text-[10px] font-bold uppercase tracking-[.18em] text-slate-600">Workspace</div>
      <nav className="mt-3 space-y-1" aria-label="Navigazione principale">
        {primaryNav.map(item => <NavLink key={item.to} item={item} active={active(item.to)} />)}
      </nav>
      <div className="mt-8 px-3 text-[10px] font-bold uppercase tracking-[.18em] text-slate-600">Strumenti</div>
      <nav className="mt-3 space-y-1" aria-label="Strumenti e impostazioni">
        {secondaryNav.map(item => <NavLink key={item.to} item={item} active={active(item.to)} />)}
      </nav>
      <div className="mt-auto rounded-xl border border-slate-800 bg-slate-900/60 p-3">
        <div className="flex items-center gap-2 text-xs font-medium text-slate-300"><span className={`h-2 w-2 rounded-full ${isDemoMode ? 'bg-violet-400' : 'bg-cyan-300'}`} />{isDemoMode ? 'Modalità demo' : 'Area privata'}</div>
        <p className="mt-1 text-[10px] leading-4 text-slate-500">Nessun pronostico viene promosso senza dati e modelli validati.</p>
      </div>
    </aside>

    <div className="min-h-screen lg:pl-64">
      <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-[#080d18]/95 backdrop-blur-xl">
        <div className="mx-auto flex max-w-[1440px] items-center justify-between gap-4 px-4 py-3 sm:px-6">
          <div className="min-w-0">
            <div className="text-[10px] font-semibold uppercase tracking-[.16em] text-slate-500 lg:hidden">Betting Intelligence</div>
            <h1 className="truncate text-sm font-semibold text-white">{pageName(location.pathname)}</h1>
          </div>
          <div className="flex items-center gap-3">
            <span className="hidden text-[11px] text-slate-500 sm:inline">{isDemoMode ? 'Demo' : 'Workspace privato'}</span>
            <button onClick={onLogout} className="rounded-lg border border-slate-700 px-3 py-2 text-xs font-medium text-slate-300 transition hover:border-slate-500 hover:bg-slate-800">Esci</button>
          </div>
        </div>
        <nav className="flex gap-1 overflow-x-auto px-3 pb-2 lg:hidden" aria-label="Navigazione mobile">
          {primaryNav.map(item => <Link key={item.to} to={item.to} aria-current={active(item.to) ? 'page' : undefined} className={`shrink-0 rounded-lg px-3 py-2 text-xs font-medium ${active(item.to) ? 'bg-cyan-300 text-slate-950' : 'text-slate-400 hover:bg-slate-800'}`}>{item.icon} {item.label}</Link>)}
          <details className="relative shrink-0">
            <summary className="list-none cursor-pointer rounded-lg px-3 py-2 text-xs font-medium text-slate-400 hover:bg-slate-800">Altro ⌄</summary>
            <div className="absolute right-0 top-full z-50 mt-2 w-64 rounded-xl border border-slate-700 bg-[#111a2b] p-2 shadow-2xl">
              {secondaryNav.map(item => <Link key={item.to} to={item.to} className="block rounded-lg px-3 py-2.5 text-sm text-slate-200 hover:bg-slate-800">{item.label}<span className="mt-0.5 block text-[10px] text-slate-500">{item.description}</span></Link>)}
            </div>
          </details>
        </nav>
      </header>
      <main className="mx-auto min-h-[calc(100vh-110px)] max-w-[1440px] px-4 py-6 sm:px-6 lg:px-8 lg:py-8">{children}</main>
      <footer className="mx-auto max-w-[1440px] px-6 pb-6 text-[10px] text-slate-600">Quote aggregate e dati storici sono osservazioni, non conferme di giocabilità. Nessun segnale è valido senza controlli di qualità e validazione.</footer>
    </div>
  </div>;
};
export default Layout;
