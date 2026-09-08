import React, { useEffect, useState } from 'react';
import { getValueScanner } from '../services/api';

const ValueScanner = () => {
  const [opportunities, setOpportunities] = useState([]);
  useEffect(() => {
    getValueScanner().then(res => setOpportunities(res.data));
  }, []);
  return (
    <div>
      <h2 className="text-xl font-bold">Value Scanner</h2>
      <table className="w-full mt-4 border-collapse">
        <thead>
          <tr className="bg-gray-700">
            <th>Match</th>
            <th>Market</th>
            <th>Selection</th>
            <th>Odds</th>
            <th>Model P</th>
            <th>EV</th>
            <th>Score</th>
          </tr>
        </thead>
        <tbody>
          {opportunities.map((opp, idx) => (
            <tr key={idx} className="border-b border-gray-700">
              <td>{opp.match}</td>
              <td>{opp.market}</td>
              <td>{opp.selection}</td>
              <td>{opp.odds}</td>
              <td>{(opp.model_prob * 100).toFixed(1)}%</td>
              <td className={opp.ev > 0 ? 'text-green-400' : 'text-red-400'}>
                {(opp.ev * 100).toFixed(1)}%
              </td>
              <td>{opp.value_score}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
};

export default ValueScanner;
