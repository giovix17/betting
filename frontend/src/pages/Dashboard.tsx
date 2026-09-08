import React, { useEffect, useState } from 'react';
import { getTodayMatches } from '../services/api';

const Dashboard = () => {
  const [matches, setMatches] = useState([]);
  useEffect(() => {
    getTodayMatches().then(res => setMatches(res.data));
  }, []);
  return (
    <div>
      <h1 className="text-2xl font-bold">Betting Intelligence</h1>
      <div className="grid grid-cols-3 gap-4 mt-4">
        <div className="p-4 bg-gray-800 rounded">Matches: {matches.length}</div>
        <div className="p-4 bg-gray-800 rounded">Value Bets: 12</div>
        <div className="p-4 bg-gray-800 rounded">Premium: 3</div>
      </div>
    </div>
  );
};

export default Dashboard;
