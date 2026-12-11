import React from 'react';
import { Link } from 'react-router-dom';

type LayoutProps = {
  children: React.ReactNode;
};

const Layout = ({ children }: LayoutProps) => {
  return (
    <div className="min-h-screen bg-gray-900 text-white">
      <nav className="bg-gray-800 p-4">
        <ul className="flex space-x-4">
          <li><Link to="/">Dashboard</Link></li>
          <li><Link to="/matches">Matches</Link></li>
          <li><Link to="/historical">Storico &amp; Backtest</Link></li>
          <li><Link to="/value-scanner">Value Scanner</Link></li>
          <li><Link to="/tickets">Tickets</Link></li>
          <li><Link to="/settings">Settings</Link></li>
        </ul>
      </nav>
      <main className="p-4">{children}</main>
    </div>
  );
};

export default Layout;
