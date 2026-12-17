import axios, { AxiosInstance } from 'axios';


export const isDemoMode = typeof window !== 'undefined' && new URLSearchParams(window.location.search).get('demo') === '1';

const demoNow = new Date();
const demoStamp = (minutesAgo: number) => new Date(demoNow.getTime() - minutesAgo * 60_000).toISOString();
const demoMatches = [
  { id: 90001, competition: 'DEMO LEAGUE', kickoff: demoStamp(-180), home_team: 'Demo FC', away_team: 'Sample United', status: 'SCHEDULED' },
  { id: 90002, competition: 'DEMO LEAGUE', kickoff: demoStamp(-300), home_team: 'North City', away_team: 'South Athletic', status: 'SCHEDULED' },
];
const demoOdds = [
  { event_id: 'demo-evt-1', event: 'Demo FC vs Sample United', league: 'DEMO LEAGUE', market: '1x2', selection: 'HOME', odds: 1.95, bookmaker: 'sisal', bookmaker_country: 'IT', derived_from: 'synthetic-demo', playable_it: false, age_seconds: 35, is_stale: false, last_update: demoStamp(1) },
  { event_id: 'demo-evt-1', event: 'Demo FC vs Sample United', league: 'DEMO LEAGUE', market: '1x2', selection: 'DRAW', odds: 3.40, bookmaker: 'sisal', bookmaker_country: 'IT', derived_from: 'synthetic-demo', playable_it: false, age_seconds: 35, is_stale: false, last_update: demoStamp(1) },
  { event_id: 'demo-evt-1', event: 'Demo FC vs Sample United', league: 'DEMO LEAGUE', market: '1x2', selection: 'AWAY', odds: 4.20, bookmaker: 'sisal', bookmaker_country: 'IT', derived_from: 'synthetic-demo', playable_it: false, age_seconds: 35, is_stale: false, last_update: demoStamp(1) },
  { event_id: 'demo-evt-1', event: 'Demo FC vs Sample United', league: 'DEMO LEAGUE', market: '1x2', selection: 'HOME', odds: 2.00, bookmaker: 'bet365', bookmaker_country: 'GB', derived_from: 'synthetic-demo', playable_it: false, age_seconds: 50, is_stale: false, last_update: demoStamp(2) },
  { event_id: 'demo-evt-1', event: 'Demo FC vs Sample United', league: '1x2', selection: 'DRAW', odds: 3.35, bookmaker: 'bet365', bookmaker_country: 'GB', derived_from: 'synthetic-demo', playable_it: false, age_seconds: 50, is_stale: false, last_update: demoStamp(2) },
  { event_id: 'demo-evt-1', event: 'Demo FC vs Sample United', league: 'DEMO LEAGUE', market: '1x2', selection: 'AWAY', odds: 4.00, bookmaker: 'bet365', bookmaker_country: 'GB', derived_from: 'synthetic-demo', playable_it: false, age_seconds: 50, is_stale: false, last_update: demoStamp(2) },
  { event_id: 'demo-evt-2', event: 'North City vs South Athletic', league: 'DEMO LEAGUE', market: '1x2', selection: 'HOME', odds: 2.45, bookmaker: 'sisal', bookmaker_country: 'IT', derived_from: 'synthetic-demo', playable_it: false, age_seconds: 70, is_stale: false, last_update: demoStamp(2) },
  { event_id: 'demo-evt-2', event: 'North City vs South Athletic', league: 'DEMO LEAGUE', market: '1x2', selection: 'DRAW', odds: 3.10, bookmaker: 'sisal', bookmaker_country: 'IT', derived_from: 'synthetic-demo', playable_it: false, age_seconds: 70, is_stale: false, last_update: demoStamp(2) },
  { event_id: 'demo-evt-2', event: 'North City vs South Athletic', league: 'DEMO LEAGUE', market: '1x2', selection: 'AWAY', odds: 2.95, bookmaker: 'sisal', bookmaker_country: 'IT', derived_from: 'synthetic-demo', playable_it: false, age_seconds: 70, is_stale: false, last_update: demoStamp(2) },
  { event_id: 'demo-evt-2', event: 'North City vs South Athletic', league: '1x2', selection: 'HOME', odds: 2.50, bookmaker: 'bet365', bookmaker_country: 'GB', derived_from: 'synthetic-demo', playable_it: false, age_seconds: 85, is_stale: false, last_update: demoStamp(3) },
  { event_id: 'demo-evt-2', event: 'North City vs South Athletic', league: '1x2', selection: 'DRAW', odds: 3.00, bookmaker: 'bet365', bookmaker_country: 'GB', derived_from: 'synthetic-demo', playable_it: false, age_seconds: 85, is_stale: false, last_update: demoStamp(3) },
  { event_id: 'demo-evt-2', event: 'North City vs South Athletic', league: '1x2', selection: 'AWAY', odds: 2.90, bookmaker: 'bet365', bookmaker_country: 'GB', derived_from: 'synthetic-demo', playable_it: false, age_seconds: 85, is_stale: false, last_update: demoStamp(3) },
];
const demoMarkets = [
  { event_id: 'demo-evt-1', event: 'Demo FC vs Sample United', league: 'DEMO LEAGUE', market: '1x2', line: null, complete_bookmakers: 2, average_overround: 0.0468, minimum_overround: 0.0450, maximum_overround: 0.0485, selections: {
    HOME: { best_odds: 2.00, best_bookmaker: 'bet365', mean_fair_probability: 0.4838, minimum_odds: 1.95, maximum_odds: 2.00, bookmakers_compared: 2 },
    DRAW: { best_odds: 3.40, best_bookmaker: 'sisal', mean_fair_probability: 0.2831, minimum_odds: 3.35, maximum_odds: 3.40, bookmakers_compared: 2 },
    AWAY: { best_odds: 4.20, best_bookmaker: 'sisal', mean_fair_probability: 0.2331, minimum_odds: 4.00, maximum_odds: 4.20, bookmakers_compared: 2 },
  } },
  { event_id: 'demo-evt-2', event: 'North City vs South Athletic', league: 'DEMO LEAGUE', market: '1x2', line: null, complete_bookmakers: 2, average_overround: 0.0512, minimum_overround: 0.0495, maximum_overround: 0.0529, selections: {
    HOME: { best_odds: 2.50, best_bookmaker: 'bet365', mean_fair_probability: 0.3850, minimum_odds: 2.45, maximum_odds: 2.50, bookmakers_compared: 2 },
    DRAW: { best_odds: 3.10, best_bookmaker: 'sisal', mean_fair_probability: 0.3045, minimum_odds: 3.00, maximum_odds: 3.10, bookmakers_compared: 2 },
    AWAY: { best_odds: 2.95, best_bookmaker: 'sisal', mean_fair_probability: 0.3105, minimum_odds: 2.90, maximum_odds: 2.95, bookmakers_compared: 2 },
  } },
];
const demoResponse = (data: any) => Promise.resolve({ data } as any);
const demoUnavailable = () => Promise.reject({ response: { status: 403, data: { detail: 'Operazione disabilitata nella preview dimostrativa: nessun dato viene scritto.' } } });

// A production-safe fallback is essential for static builds where VITE_API_BASE_URL
// was not injected at build time. Never point a deployed browser at its own localhost.
const productionApiOrigin = 'https://betting-api-eroj.onrender.com';
const configuredApiUrl = (import.meta.env.VITE_API_BASE_URL || (import.meta.env.PROD ? productionApiOrigin : 'http://localhost:8000')).trim().replace(/\/+$/, '');
const apiOrigin = configuredApiUrl.replace(/\/api$/i, '');
const apiBaseUrl = `${apiOrigin}/api`;
const SESSION_TOKEN_KEY = 'betting_session_token';
const readSessionToken = () => {
  if (typeof window === 'undefined') return null;
  try { return window.sessionStorage.getItem(SESSION_TOKEN_KEY); } catch { return null; }
};
const writeSessionToken = (token?: string | null) => {
  if (typeof window === 'undefined') return;
  try {
    if (token) window.sessionStorage.setItem(SESSION_TOKEN_KEY, token);
    else window.sessionStorage.removeItem(SESSION_TOKEN_KEY);
  } catch { /* Private browsing may disable storage; the HttpOnly cookie remains a fallback. */ }
};
const attachSession = (client: AxiosInstance) => {
  client.interceptors.request.use(config => {
    const token = readSessionToken();
    if (token) config.headers.set('Authorization', `Bearer ${token}`);
    return config;
  });
};
const api = axios.create({ baseURL: apiBaseUrl, timeout: 60000, withCredentials: true });
const authApi = axios.create({ baseURL: apiOrigin, timeout: 60000, withCredentials: true });
attachSession(api);
attachSession(authApi);

// A protected API request returning 401 means the signed session is no longer valid.
// Clear the cached bearer token and notify the app shell so it can return to login.
api.interceptors.response.use(
  response => response,
  error => {
    if (!isDemoMode && error?.response?.status === 401 && typeof window !== 'undefined') {
      writeSessionToken(null);
      window.dispatchEvent(new Event('betting:session-expired'));
    }
    return Promise.reject(error);
  },
);

// /health is public and does not need a session cookie. Keeping this probe
// credential-free avoids unnecessary credentialed-CORS coupling.
const healthApi = axios.create({ baseURL: apiOrigin, timeout: 60000, withCredentials: false });

export const login = async (password: string) => {
  if (isDemoMode) return demoResponse({ authenticated: true });
  const result = await authApi.post('/auth/login', { password });
  writeSessionToken(result.data?.access_token ?? null);
  return result;
};
export const getSession = () => isDemoMode ? demoResponse({ authenticated: true }) : authApi.get('/auth/me');
export const logout = async () => {
  if (isDemoMode) return demoResponse({ authenticated: false });
  try { return await authApi.post('/auth/logout'); }
  finally { writeSessionToken(null); }
};
export const getHealth = () => isDemoMode ? demoResponse({ status: 'ok', authentication_configured: true, data_mode: 'DEMO', live_match_provider: false, live_odds_provider: false, value_scanner_enabled: false, dixon_coles_fitted: false }) : healthApi.get('/health');
export const getDataStatus = () => isDemoMode ? demoResponse({ data_mode: 'DEMO', providers: {}, stored_data: { matches: 0, historical_matches: 0, odds_snapshots_total: 0, odds_snapshots_last_24h: 0, odds_snapshots_marked_stale: 0, odds_sources: [] }, capabilities: { provider_reachability_verified: false, value_scanner_enabled: false, bet_builder_enabled: false, model_predictions_validated: false, note: 'La preview usa dati sintetici e non interroga provider live.' }, warnings: ['Modalità preview: i dati sintetici non rappresentano partite o quote reali.'] }) : api.get('/operations/data-status');
export const probeLiveData = (scope: 'all' | 'fixtures' | 'odds' = 'all') => isDemoMode ? demoUnavailable() : api.post('/operations/probe', null, { params: { scope }, timeout: 90000 });
export const getTodayMatches = () => isDemoMode ? demoResponse({ items: demoMatches, data_mode: 'DEMO', warning: 'PREVIEW: calendario e squadre sintetici, non sono eventi reali.' }) : api.get('/matches/today');
export const getCalendar = (days = 7) => isDemoMode ? demoResponse({ items: demoMatches, data_mode: 'DEMO', date_from: demoNow.toISOString().slice(0, 10), date_to: new Date(demoNow.getTime() + (days - 1) * 86400000).toISOString().slice(0, 10), warning: 'PREVIEW: calendario sintetico, non sono eventi reali.' }) : api.get('/matches/calendar', { params: { days } });
export const getStoredCalendar = (days = 7) => isDemoMode ? demoResponse({ items: demoMatches, data_mode: 'DEMO', source: 'synthetic-demo', warning: 'PREVIEW: calendario sintetico, non sono eventi reali.' }) : api.get('/matches/stored-calendar', { params: { days } });
export const getStandings = (competitionCode: string) => isDemoMode ? demoResponse({ competition: 'DEMO LEAGUE', competition_code: competitionCode, table: [], source: 'synthetic-demo' }) : api.get(`/matches/standings/${encodeURIComponent(competitionCode)}`);
export const getMatchAnalysis = (id: number) => isDemoMode ? demoUnavailable() : api.get(`/matches/${id}/analysis`);
export const getOdds = (matchId: number) => isDemoMode ? demoResponse({ items: [], data_mode: 'DEMO', warning: 'Nessuna quota di una partita reale è disponibile in demo.' }) : api.get(`/odds/${matchId}`);
export const getValueScanner = () => isDemoMode ? demoResponse({ items: [], status: 'DEMO_DISABLED', message: 'Value Scanner disattivato nella preview: nessun segnale o consiglio viene generato.' }) : api.get('/analysis/value-scanner');
export const getResearchEvaluation = (matchId: number) => isDemoMode ? demoUnavailable() : api.get(`/analysis/research-evaluation/${matchId}`);
export const getPreMatchDossier = (matchId: number) => isDemoMode ? demoUnavailable() : api.get(`/dossier/${matchId}`);
export const getSisalOddsBoard = (league?: string, markets = '1x2', limit = 5000) => isDemoMode ? demoResponse({ items: demoOdds.filter(item => !league || item.league === league), count: demoOdds.length, returned: demoOdds.length, source: 'synthetic-demo', snapshots_saved: 0, snapshots_skipped_unchanged: 0, license_notice: 'PREVIEW: prezzi e bookmaker sono esempi sintetici, non quote reali e non giocabili.' }) : api.get('/odds/board', { params: { league: league || undefined, markets, limit } });
export const getSisalOddsArchiveBoard = (league?: string, markets = '1x2,ou,btts', limit = 5000) => isDemoMode ? demoResponse({ items: [], count: 0, returned: 0, source: 'synthetic-demo', archive_read: true, provider_calls: 0, license_notice: 'La preview non contiene osservazioni reali archiviate.' }) : api.get('/odds/archive-board', { params: { league: league || undefined, markets, limit } });
export const getOddsHistory = (eventId: string, market?: string, selection?: string) => isDemoMode ? demoResponse({ event_id: eventId, count: 2, items: [{ odds: 2.05, fetched_at: demoStamp(25), is_stale: false }, { odds: 2.00, fetched_at: demoStamp(2), is_stale: false }] }) : api.get(`/odds/history/${encodeURIComponent(eventId)}`, { params: { market, selection } });
export const getOddsMovement = (eventId: string, market?: string, selection?: string, bookmaker = 'sisal') => isDemoMode ? demoResponse({ event_id: eventId, count: 1, items: [{ bookmaker, market: market || '1x2', selection: selection || 'HOME', observations: 2, opening_odds: 2.05, latest_odds: 2.00, delta: -0.05, change_percent: -2.439, minimum_odds: 2.00, maximum_odds: 2.05, direction: 'shortening', first_seen_at: demoStamp(25), last_seen_at: demoStamp(2), latest_is_stale: false }] }) : api.get(`/odds/movement/${encodeURIComponent(eventId)}`, { params: { market, selection, bookmaker } });
export const buildTicket = (mode: string) => isDemoMode ? demoUnavailable() : api.post('/tickets/build', null, { params: { mode } });
export const getHistoricalSummary = () => isDemoMode ? demoResponse({ datasets: [], total_matches: 0 }) : api.get('/historical/summary');
export const getHistoricalCoverage = () => isDemoMode ? demoResponse({ leagues: [], total_matches: 0, seasons_available: 0, source_policy: 'Demo mode has no verified historical coverage.' }) : api.get('/historical/coverage');
export const getHistoricalCoverageAudit = () => isDemoMode ? demoResponse({ records_audited: 0, checks: {}, policy: 'Demo mode has no verified archive audit.' }) : api.get('/historical/coverage/audit');
export const importHistoricalCsv = (csv: string, competition: string, season: string) => isDemoMode ? demoUnavailable() : api.post('/historical/import', csv, { params: { competition, season }, headers: { 'Content-Type': 'text/csv' }, timeout: 60000 });
export const runHistoricalBacktest = (competition: string, season: string, testFraction = 0.2) => isDemoMode ? demoUnavailable() : api.post('/historical/backtest', null, { params: { competition, season, test_fraction: testFraction }, timeout: 120000 });
export const runCalibratedEnsembleBacktest = (competition: string, season: string) => isDemoMode ? demoUnavailable() : api.post('/historical/calibrated-ensemble', null, { params: { competition, season, train_fraction: 0.6, validation_fraction: 0.2 }, timeout: 180000 });
export const importOpenFootballJson = (json: string, competition: string, season: string) => isDemoMode ? demoUnavailable() : api.post('/historical/import-openfootball', json, { params: { competition, season }, headers: { 'Content-Type': 'application/json' }, timeout: 60000 });
export const syncOpenFootballSerieA = (season: string) => isDemoMode ? demoUnavailable() : api.post('/historical/import-openfootball-serie-a', null, { params: { season }, timeout: 60000 });
export const syncOpenFootballSerieAArchive = () => isDemoMode ? demoUnavailable() : api.post('/historical/import-openfootball-serie-a-archive', null, { timeout: 120000 });
export const syncOpenFootballTopFiveArchive = (startYear = 2018, endYear = new Date().getFullYear()) => isDemoMode ? demoUnavailable() : api.post('/historical/import-openfootball-top-five-archive', null, { params: { start_year: startYear, end_year: endYear }, timeout: 240000 });
export const prepareSerieAResearchEngine = () => isDemoMode ? demoUnavailable() : api.post('/historical/prepare-serie-a', null, { timeout: 240000 });
export const prepareTopFiveResearchModels = (minMatches = 250) => isDemoMode ? demoUnavailable() : api.post('/historical/prepare-top-five', null, { params: { min_matches: minMatches }, timeout: 300000 });

export const getSisalArchiveCoverage = () => isDemoMode ? demoResponse({ bookmaker: 'sisal', quotes_observed: 0, events_observed: 0, series_with_multiple_observations: 0, leagues: [], methodology: 'Demo mode has no verified stored quote history.' }) : api.get('/odds/archive-coverage');

export const getOddsAnalytics = (hours = 24) => isDemoMode ? demoResponse({ demo: true, window_hours: hours, generated_at: demoNow.toISOString(), latest_observation_at: demoStamp(1), quotes_observed: demoOdds.length, events_observed: 2, bookmakers_observed: 2, stale_quotes: 0, fresh_quotes: demoOdds.length, complete_1x2_markets: 2, markets: demoMarkets, methodology: 'PREVIEW DEMO: dati interamente sintetici, creati per provare filtri e componenti. Nessun evento, bookmaker o prezzo rappresenta il mercato reale.' }) : api.get('/odds/analytics/overview', { params: { hours } });

export const getAiStatus = () => isDemoMode ? demoResponse({ enabled: false, active_provider: null, providers: {}, daily_requests_used: 0, daily_request_limit: 0, notice: 'AI disabilitata nella preview dimostrativa.' }) : api.get('/ai/status');
export const analyzeWithAi = (question: string, context: string) => isDemoMode ? demoUnavailable() : api.post('/ai/analyze', { question, context }, { timeout: 45000 });


export const getBetLedger = (status?: string, limit = 100) => isDemoMode
  ? demoResponse({ items: [], count: 0 })
  : api.get('/bets', { params: { status: status || undefined, limit } });
export const createBetLedgerEntry = (payload: {
  event_id: string; event: string; league?: string; market: string; selection: string;
  line?: number | null; odds: number; stake: number; placed_at?: string; kickoff?: string; notes?: string;
}) => isDemoMode ? demoUnavailable() : api.post('/bets', payload);
export const settleBetLedgerEntry = (betId: number, result: 'won' | 'lost' | 'void') => isDemoMode
  ? demoUnavailable()
  : api.post(`/bets/${betId}/settle`, { result });
export const getBetLedgerAnalytics = () => isDemoMode
  ? demoResponse({ bets_total: 0, bets_open: 0, bets_settled: 0, wins: 0, losses: 0, voids: 0, total_staked: 0, net_profit: 0, roi_percent: null, yield_percent: null, max_drawdown_currency: 0, clv_observations: 0, clv_coverage_percent: null, average_clv_percent: null })
  : api.get('/bets/analytics');

export const getTopFiveModelCalibration = () => isDemoMode
  ? demoResponse({ leagues: [], evaluated_leagues: 0, value_scanner_enabled: false, policy: 'Demo mode has no verified walk-forward calibration results.' })
  : api.get('/historical/calibration');

export const getArchivedSisalEvents = (league?: string, limit = 100) => isDemoMode
  ? demoResponse({ items: [], count: 0, events_available: 0, provider_calls: 0, warning: 'La preview non contiene eventi reali archiviati.' })
  : api.get('/odds/archive-events', { params: { league: league || undefined, limit } });


// Evidence-first intelligence center. Mutations are explicit and append-only.
export const getAvailableResearchFixtures = (competition?: string, days = 21, limit = 150) => isDemoMode ? demoResponse({ items: [], count: 0, window_days: days, policy: 'La modalità demo non contiene fixture reali.' }) : api.get('/intelligence/fixtures/available', { params: { competition, days, limit } });
export const matchFixtureEvidence = (payload: any) => isDemoMode ? demoUnavailable() : api.post('/intelligence/fixtures/match', payload);
export const getPredictionArchive = (competition?: string, limit = 100) => isDemoMode ? demoResponse({ items: [], count: 0, immutable: true }) : api.get('/intelligence/predictions/archive', { params: { competition, limit } });
export const archivePredictionSnapshot = (payload: any) => isDemoMode ? demoUnavailable() : api.post('/intelligence/predictions/archive', payload);
export const recordPredictionOutcome = (predictionId: number, payload: any) => isDemoMode ? demoUnavailable() : api.post(`/intelligence/predictions/archive/${predictionId}/outcome`, payload);
export const getDataQualityOverview = () => isDemoMode ? demoResponse({ overall_status: 'NO_DATA', dimensions: [], counts: { fixtures: 0, historical_results: 0, odds_snapshots: 0 }, unknowns: ['demo_mode'] }) : api.get('/intelligence/quality/overview');
export const getValidationComparisons = (competition?: string, limit = 100) => isDemoMode ? demoResponse({ items: [], count: 0 }) : api.get('/intelligence/validation/comparisons', { params: { competition, limit } });
export const runIntelligenceWalkForward = (competition: string, season = 'all', nSplits = 4) => isDemoMode ? demoUnavailable() : api.post('/historical/walk-forward', null, { params: { competition, season, n_splits: nSplits, initial_train_fraction: 0.6 }, timeout: 240000 });
export const getPerformanceOverview = () => isDemoMode ? demoResponse({ bets: {}, clv: { status: 'unavailable' }, prediction_quality: { status: 'unavailable' } }) : api.get('/intelligence/performance/overview');

export const archiveResearchEvaluation = (matchId: number) => isDemoMode ? demoUnavailable() : api.post(`/intelligence/predictions/archive-from-evaluation/${matchId}`);
