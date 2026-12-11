import React from 'react';
import { BrowserRouter, Routes, Route } from 'react-router-dom';
import Layout from './components/Layout';
import Dashboard from './pages/Dashboard';
import Matches from './pages/Matches';
import ValueScanner from './pages/ValueScanner';
import MatchDetail from './pages/MatchDetail';
import TicketBuilder from './pages/TicketBuilder';
import Settings from './pages/Settings';
import Historical from './pages/Historical';

function App() {
  return (
    <BrowserRouter>
      <Layout>
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/matches" element={<Matches />} />
          <Route path="/value-scanner" element={<ValueScanner />} />
          <Route path="/match/:id" element={<MatchDetail />} />
          <Route path="/tickets" element={<TicketBuilder />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="/historical" element={<Historical />} />
        </Routes>
      </Layout>
    </BrowserRouter>
  );
}

export default App;