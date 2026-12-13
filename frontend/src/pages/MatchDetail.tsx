import React from 'react';
import { Navigate, useParams } from 'react-router-dom';

const MatchDetail = () => {
  const { id } = useParams();
  const matchId = Number(id);
  if (!Number.isSafeInteger(matchId) || matchId <= 0) return <Navigate to="/dossier" replace />;
  return <Navigate to={`/dossier?matchId=${encodeURIComponent(String(matchId))}`} replace />;
};

export default MatchDetail;
