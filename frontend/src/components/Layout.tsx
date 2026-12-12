import React from 'react';
import { Link } from 'react-router-dom';

type LayoutProps = {
  children: React.ReactNode;
  onLogout: () => void;
};

const Layout = ({ children, onLogout }: LayoutProps) => {
  return (
    <div className="min-h-screen bg-gray-900 text-white">
      <nav className="bg-gray-800 p-4">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <ul className="flex flex-wrap gap-4">
            <li><Link to="/">Dashboard</Link></li>
            <li><Link to="/matches">Matches</Link></li>
            <li><Link to="/historical">Storico &amp; Backtest</Link></li>
            <li><Link to="/value-scanner">Value Scanner</Link></li>
            <li><Link to="/tickets">Tickets</Link></li>
            <li><Link to="/settings">Settings</Link></li>
          </ul>
          <button onClick={onLogout} className="rounded-md border border-gray-600 px-3 py-1.5 text-sm text-gray-200 transition hover:bg-gray-700">
            Esci
          </button>
        </div>
      </nav>
      <main className="p-4">{children}</main>
    </div>
  );
};

export default Layout;
