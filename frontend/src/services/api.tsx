import axios from 'axios';

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api';
const api = axios.create({ baseURL: apiBaseUrl, timeout: 20000, withCredentials: true });
const authApi = axios.create({ baseURL: apiBaseUrl.replace(/\/api\/?$/, ''), timeout: 15000, withCredentials: true });

export const login = (password: string) => authApi.post('/auth/login', { password });
export const getSession = () => authApi.get('/auth/me');
export const logout = () => authApi.post('/auth/logout');
export const getHealth = () => authApi.get('/health');
export const getTodayMatches = () => api.get('/matches/today');
export const getMatchAnalysis = (id: number) => api.get(`/matches/${id}/analysis`);
export const getOdds = (matchId: number) => api.get(`/odds/${matchId}`);
export const getValueScanner = () => api.get('/analysis/value-scanner');
export const getSisalOddsBoard = (league?: string, markets = '1x2', limit = 5000) => api.get('/odds/board', { params: { league: league || undefined, markets, limit } });
export const getOddsHistory = (eventId: string, market?: string, selection?: string) => api.get(`/odds/history/${encodeURIComponent(eventId)}`, { params: { market, selection } });
export const getOddsMovement = (eventId: string, market?: string, selection?: string, bookmaker = 'sisal') => api.get(`/odds/movement/${encodeURIComponent(eventId)}`, { params: { market, selection, bookmaker } });
export const buildTicket = (mode: string) => api.post('/tickets/build', null, { params: { mode } });
export const getHistoricalSummary = () => api.get('/historical/summary');
export const importHistoricalCsv = (csv: string, competition: string, season: string) => api.post('/historical/import', csv, { params: { competition, season }, headers: { 'Content-Type': 'text/csv' }, timeout: 60000 });
export const runHistoricalBacktest = (competition: string, season: string, testFraction = 0.2) => api.post('/historical/backtest', null, { params: { competition, season, test_fraction: testFraction }, timeout: 120000 });
export const importOpenFootballJson = (json: string, competition: string, season: string) => api.post('/historical/import-openfootball', json, { params: { competition, season }, headers: { 'Content-Type': 'application/json' }, timeout: 60000 });
export const syncOpenFootballSerieA = (season: string) => api.post('/historical/import-openfootball-serie-a', null, { params: { season }, timeout: 60000 });
export const syncOpenFootballSerieAArchive = () => api.post('/historical/import-openfootball-serie-a-archive', null, { timeout: 120000 });

export const getOddsAnalytics = (hours = 24) => api.get('/odds/analytics/overview', { params: { hours } });
