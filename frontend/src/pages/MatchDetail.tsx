import React from 'react';
import { useParams } from 'react-router-dom';
const MatchDetail = () => {
  const { id } = useParams();
  return (
    <div>
      <h2 className="text-xl font-bold">Dettaglio partita {id}</h2>
      <p>Analisi in arrivo...</p>
    </div>
  );
};
export default MatchDetail;
