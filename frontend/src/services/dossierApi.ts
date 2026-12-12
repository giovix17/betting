import axios from 'axios';

const configured = (import.meta.env.VITE_API_BASE_URL || 'https://betting-api-eroj.onrender.com').trim().replace(/\/+$/, '');
const origin = configured.replace(/\/api$/i, '');
const api = axios.create({ baseURL: `${origin}/api`, timeout: 45000, withCredentials: true });

export const getPreMatchDossier = (matchId: number) => api.get(`/dossier/${matchId}`);
