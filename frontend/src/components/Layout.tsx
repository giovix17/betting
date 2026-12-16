import React from 'react';
import { Link, useLocation } from 'react-router-dom';
import { isDemoMode } from '../services/api';

type LayoutProps = { children: React.ReactNode; onLogout: () => void };
type NavItem = { to: string; label: string; icon: string; description?: string };

const coreNav: NavItem[] = [
  { to: '/', label: 'Panoramica', icon: '⌂' },
  { to: '/matches', label: 'Partite', icon: '◉', description: 'Calendario e ricerca' },
  { to: '/dossier', label: 'Analisi', icon: '◫', description: 'Dossier prepartita' },
  { to: '/quotes', label: 'Mercati', icon: '↗', description: 'Prezzi osservati e storico' },
  { to: '/bet-ledger', label: 'Registro', icon: '▤', description: 'Le tue giocate' },
];
const researchNav: NavItem[] = [
  { to: '/historical', label: 'Modelli e validazione', icon: '⌁' },
  { to: '/intelligence', label: 'Qualità dei dati', icon: '◇' },
  { to: '/tickets', label: 'Calcolatore', icon: '＋' },
  { to: '/value-scanner', label: 'Value Scanner', icon: '◎' },
  { to: '/settings', label: 'Impostazioni', icon: '⚙' },
];
const pageTitle = (path: string) => {
  if (path.startsWith('/match/')) return 'Dossier partita';
  return [...coreNav, ...researchNav].find(item => item.to !== '/' && path.startsWith(item.to))?.label ?? 'Panoramica';
};
const isActive = (path: string, location: string) => path === '/'
  ? location === '/'
  : path === '/dossier'
    ? location.startsWith('/dossier') || location.startsWith('/match/')
    : location.startsWith(path);

function NavItemLink({ item, pathname, compact = false }: { item: NavItem; pathname: string; compact?: boolean }) {
  const active = isActive(item.to, pathname);
  return <Link to={item.to} aria-current={active ? 'page' : undefined}
    className={'workspace-nav-link ' + (active ? 'workspace-nav-link-active ' : '') + (compact ? 'workspace-nav-link-compact' : '')}>
    <span className="workspace-nav-icon" aria-hidden="true">{item.icon}</span>
    <span className="min-w-0 flex-1"><span className="block">{item.label}</span>{item.description && !compact && <span className="mt-0.5 block text-[11px] text-slate-500">{item.description}</span>}</span>
    {active && <span className="workspace-nav-indicator" />}
  </Link>;
}

export default function Layout({ children, onLogout }: LayoutProps) {
  const location = useLocation();
  return <div className="workspace-shell min-h-screen">
    <aside className="workspace-sidebar">
      <Link to="/" className="workspace-brand">
        <span className="workspace-brand-mark">BI</span>
        <span className="min-w-0"><strong>BETTING INTELLIGENCE</strong><small>FOOTBALL RESEARCH</small></span>
      </Link>
      <div className="workspace-section-label">Workspace</div>
      <nav className="space-y-1" aria-label="Navigazione principale">
        {coreNav.map(item => <NavItemLink key={item.to} item={item} pathname={location.pathname} />)}
      </nav>
      <details className="workspace-research-menu" open={researchNav.some(item => isActive(item.to, location.pathname))}>
        <summary>Approfondimenti e strumenti <span>⌄</span></summary>
        <nav className="space-y-1 pt-2" aria-label="Strumenti di ricerca">
          {researchNav.map(item => <NavItemLink key={item.to} item={item} pathname={location.pathname} compact />)}
        </nav>
      </details>
      <div className="workspace-sidebar-bottom">
        <span className={'workspace-status-dot ' + (isDemoMode ? 'workspace-status-demo' : '')} />
        <div className="min-w-0"><strong>{isDemoMode ? 'Ambiente demo' : 'Workspace privato'}</strong><p>Le evidenze prima delle conclusioni.</p></div>
      </div>
    </aside>
    <div className="workspace-main">
      <header className="workspace-topbar">
        <div className="min-w-0"><p className="workspace-topbar-kicker">FOOTBALL INTELLIGENCE / ITALIA</p><h1>{pageTitle(location.pathname)}</h1></div>
        <div className="flex items-center gap-3"><span className="workspace-environment">{isDemoMode ? 'DEMO' : 'PRIVATE'}</span><button onClick={onLogout} className="workspace-logout">Esci</button></div>
      </header>
      <nav className="workspace-mobile-nav" aria-label="Navigazione mobile">
        {coreNav.map(item => <NavItemLink key={item.to} item={item} pathname={location.pathname} compact />)}
        <details className="workspace-mobile-more"><summary>•••</summary><div>{researchNav.map(item => <NavItemLink key={item.to} item={item} pathname={location.pathname} compact />)}</div></details>
      </nav>
      <main className="workspace-content">{children}</main>
      <footer className="workspace-footer">Dati e quote sono osservazioni con provenienza e limiti espliciti. Nessun pronostico viene promosso senza validazione.</footer>
    </div>
  </div>;
}
