import React from 'react';
import { Link, useLocation } from 'react-router-dom';
import { Home, CalendarDays, FileSearch, ChartLine, ClipboardList, Database, SlidersHorizontal, Calculator, ShieldCheck, ChevronDown, LogOut, type LucideIcon } from 'lucide-react';
import { isDemoMode } from '../services/api';

type LayoutProps = { children: React.ReactNode; onLogout: () => void };
type NavItem = { to: string; label: string; icon: LucideIcon; description?: string };

const coreNav: NavItem[] = [
  { to: '/', label: 'Panoramica', icon: Home },
  { to: '/matches', label: 'Partite', icon: CalendarDays, description: 'Calendario e ricerca' },
  { to: '/dossier', label: 'Dossier', icon: FileSearch, description: 'Analisi prepartita' },
  { to: '/quotes', label: 'Mercati', icon: ChartLine, description: 'Quote e movimenti' },
  { to: '/bet-ledger', label: 'Registro', icon: ClipboardList, description: 'Storico e risultati' },
];
const researchNav: NavItem[] = [
  { to: '/historical', label: 'Modelli e storico', icon: Database },
  { to: '/intelligence', label: 'Qualità e validazione', icon: ShieldCheck },
  { to: '/tickets', label: 'Calcolatore', icon: Calculator },
  { to: '/value-scanner', label: 'Scanner', icon: ChartLine },
  { to: '/settings', label: 'Impostazioni', icon: SlidersHorizontal },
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

function NavLink({ item, pathname, compact = false }: { item: NavItem; pathname: string; compact?: boolean }) {
  const active = isActive(item.to, pathname);
  const Icon = item.icon;
  return <Link to={item.to} aria-current={active ? 'page' : undefined}
    className={'workspace-nav-link ' + (active ? 'workspace-nav-link-active ' : '') + (compact ? 'workspace-nav-link-compact' : '')}>
    <Icon className="workspace-nav-icon" size={17} strokeWidth={1.8} aria-hidden="true" />
    <span className="min-w-0 flex-1"><span className="block">{item.label}</span>{item.description && !compact && <span className="workspace-nav-description">{item.description}</span>}</span>
    {active && <span className="workspace-nav-indicator" />}
  </Link>;
}

export default function Layout({ children, onLogout }: LayoutProps) {
  const location = useLocation();
  const researchActive = researchNav.some(item => isActive(item.to, location.pathname));
  return <div className="workspace-shell min-h-screen">
    <aside className="workspace-sidebar">
      <Link to="/" className="workspace-brand">
        <span className="workspace-brand-mark">B</span>
        <span className="min-w-0"><strong>BETTING INTELLIGENCE</strong><small>FOOTBALL RESEARCH</small></span>
      </Link>
      <div className="workspace-section-label">Workspace</div>
      <nav className="workspace-primary-nav" aria-label="Navigazione principale">
        {coreNav.map(item => <NavLink key={item.to} item={item} pathname={location.pathname} />)}
      </nav>
      <details className="workspace-research-menu" open={researchActive}>
        <summary><span>Strumenti</span><ChevronDown size={14} /></summary>
        <nav className="space-y-1 pt-2" aria-label="Strumenti di ricerca">
          {researchNav.map(item => <NavLink key={item.to} item={item} pathname={location.pathname} compact />)}
        </nav>
      </details>
      <div className="workspace-sidebar-bottom">
        <span className={'workspace-status-dot ' + (isDemoMode ? 'workspace-status-demo' : '')} />
        <div className="min-w-0"><strong>{isDemoMode ? 'Ambiente demo' : 'Workspace privato'}</strong><p>Prima le evidenze. Poi le conclusioni.</p></div>
      </div>
    </aside>
    <div className="workspace-main">
      <header className="workspace-topbar">
        <div className="min-w-0"><p className="workspace-topbar-kicker">FOOTBALL INTELLIGENCE</p><h1>{pageTitle(location.pathname)}</h1></div>
        <div className="workspace-topbar-actions"><span className="workspace-environment">{isDemoMode ? 'DEMO' : 'PRIVATO'}</span><button onClick={onLogout} className="workspace-logout"><LogOut size={15} /> <span>Esci</span></button></div>
      </header>
      <nav className="workspace-mobile-nav" aria-label="Navigazione mobile">
        {coreNav.map(item => <NavLink key={item.to} item={item} pathname={location.pathname} compact />)}
        <details className="workspace-mobile-more"><summary aria-label="Altri strumenti"><span>•••</span></summary><div>{researchNav.map(item => <NavLink key={item.to} item={item} pathname={location.pathname} compact />)}</div></details>
      </nav>
      <main className="workspace-content">{children}</main>
      <footer className="workspace-footer">Dati, quote e modelli sono mostrati con fonte e limiti espliciti. Nessuna previsione viene promossa senza validazione.</footer>
    </div>
  </div>;
}
