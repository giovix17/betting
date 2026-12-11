import axios from 'axios';

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api',
  timeout: 15000,
});

export const getTodayMatches = () => api.get('/matches/today');
export const getMatchAnalysis = (id: number) => api.get(`/matches/${id}/analysis`);
export const getOdds = (matchId: number) => api.get(`/odds/${matchId}`);
export const getValueScanner = () => api.get('/analysis/value-scanner');
export const getSisalOddsBoard = (league?: string) => api.get('/odds/board', { params: { league } });
export const buildTicket = (mode: string) => api.post('/tickets/build', null, { params: { mode } });
