import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { getSisalOddsBoard, getSisalOddsArchiveBoard, getOddsMovement, isDemoMode } from '../services/api';

type Quote = {
  event_id?: string; event?: string; home_team?: string; away_team?: string;
  commence_time?: string; league?: string; market?: string; line?: number | null;
  selection?: string; odds?: number; bookmaker?: string; last_update?: string;
  age_seconds?: number | null; is_stale?: boolean; playable_it?: boolean;
  source?: string; fetched_at?: string; bookmaker_country?: string; derived_from?: string | null; suspension_known?: boolean; scope?: string; period?: string;
};
type BoardResponse = { items?: Quote[]; returned?: number; fetched_at?: string; generated_at?: string | null; source?: string; mock?: boolean; archive_read?: boolean; provider_calls?: number; license_notice?: string; rate_limit_remaining?: string | null; feed_complete_for_italy?: boolean; partial_sources?: string[]; feed_warning?: string };
type MarketFilter = 'ALL' | '1X2' | 'TOTALS' | 'BTTS';
type AnalysisProfile = 'ALL' | 'PRUDENT' | 'BALANCED' | 'INTERESTING' | 'HIGH' | 'EXTREME' | 'AVOID';
type MarketRow = Quote & { fairProbability: number | null; fairOdds: number | null };
type MovementItem = {
  bookmaker: string; market: string; line?: number | null; selection: string;
  observations: number; opening_odds: number; latest_odds: number;
  delta: number | null; change_percent: number | null;
  minimum_odds: number; maximum_odds: number; direction: string;
  first_seen_at?: string | null; last_seen_at?: string | null;
  latest_is_stale?: boolean;
};


const isTopFiveLeague = (value?: string) => {
  const key = (value || '').normalize('NFD').replace(/[\\u0300-\\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]/g, '');
  return new Set([
    'seriea', 'italyseriea', 'italianseriea', 'serieaitaly', 'itseriea', 'ita1', 'sa',
    'premierleague', 'englandpremierleague', 'englishpremierleague', 'premierleagueengland', 'engpremierleague', 'eng1', 'epl', 'pl',
    'bundesliga', 'germanybundesliga', 'bundesligagermany', 'gerbundesliga', 'ger1', 'bl1',
    'laliga', 'spainlaliga', 'laligaspain', 'esplaliga', 'esp1', 'primeradivision', 'primeradivisionspain', 'pd',
    'ligue1', 'franceligue1', 'ligue1france', 'fraligue1', 'fra1', 'fl1',
  ]).has(key);
};

const marketType = (value: string) => {
  const v = (value || '').toLowerCase().replace(/[\s_-]+/g, '');
  if (['1x2','h2h','matchwinner','winner'].includes(v)) return '1X2';
  if (['ou','totals','total','overunder'].includes(v) || v.includes('over') || v.includes('under')) return 'TOTALS';
  if (v.includes('btts') || v.includes('bothteams') || v.includes('goalno')) return 'BTTS';
  return 'OTHER';
};

const normalizeSelection = (value?: string): string => {
  const v = (value || '').trim().toUpperCase().replace(/[_-]+/g, ' ').replace(/\s+/g, ' ');
  if (['HOME', '1', 'TEAM 1', 'HOME TEAM', '1X2 HOME'].includes(v)) return 'HOME';
  if (['DRAW', 'X', 'TIE', '1X2 DRAW'].includes(v)) return 'DRAW';
  if (['AWAY', '2', 'TEAM 2', 'AWAY TEAM', '1X2 AWAY'].includes(v)) return 'AWAY';
  if (/^(OVER|O)(\s|$)/.test(v)) return 'OVER';
  if (/^(UNDER|U)(\s|$)/.test(v)) return 'UNDER';
  if (['YES', 'GG', 'BTTS YES', 'BOTH TEAMS TO SCORE YES'].includes(v)) return 'YES';
  if (['NO', 'NG', 'BTTS NO', 'BOTH TEAMS TO SCORE NO'].includes(v)) return 'NO';
  return v;
};

const selectionLine = (selection?: string): number | null => {
  const match = (selection || '').match(/(?:OVER|UNDER|O|U)\s*([0-9]+(?:[.,][0-9]+)?)/i);
  if (!match) return null;
  const parsed = Number(match[1].replace(',', '.'));
  return Number.isFinite(parsed) ? parsed : null;
};

const normalizedLine = (quote: Quote): string => {
  const line = quote.line ?? (marketType(quote.market || '') === 'TOTALS' ? selectionLine(quote.selection) : null);
  return line === null || line === undefined ? 'no-line' : String(Number(line));
};

const eventKey = (quote: Quote): string => {
  if (quote.event_id) return String(quote.event_id).trim();
  return (quote.event || [quote.home_team, quote.away_team].filter(Boolean).join(' vs '))
    .trim().toLowerCase().replace(/\s+/g, ' ');
};

const marketGroupKey = (quote: Quote): string => [
  eventKey(quote),
  (quote.bookmaker || '').trim().toLowerCase(),
  marketType(quote.market || ''),
  normalizedLine(quote)
].join('|');

const movementKey = (item: MarketRow) => [item.event_id, item.market, normalizedLine(item), normalizeSelection(item.selection)].join('|');
const marketLabel = (value: string) => marketType(value) === '1X2' ? '1X2' : marketType(value) === 'TOTALS' ? 'Over / Under' : marketType(value) === 'BTTS' ? 'Goal / No Goal' : value || 'Mercato';
const outcomeLabel = (value: string) => ({ HOME: '1 · Casa', DRAW: 'X · Pareggio', AWAY: '2 · Trasferta', YES: 'Sì', NO: 'No', OVER: 'Over', UNDER: 'Under' } as Record<string,string>)[normalizeSelection(value)] || value || '—';
const fmtTime = (value?: string) => {
  if (!value) return 'Orario non disponibile';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? 'Orario non valido'
    : date.toLocaleString('it-IT', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Rome' });
};
const fmtOdds = (value?: number) => typeof value === 'number' && Number.isFinite(value) ? value.toFixed(2) : '—';
const ledgerRoute = (item: MarketRow) => {
  const rawMarket = String(item.market || '').toLowerCase();
  const kind = marketType(rawMarket);
  const market = kind === '1X2' ? (['1x2','h2h','match_winner'].includes(rawMarket) ? rawMarket : '1x2')
    : kind === 'TOTALS' ? (['totals','over_under'].includes(rawMarket) ? rawMarket : 'totals')
    : kind === 'BTTS' ? 'btts' : rawMarket;
  const params = new URLSearchParams({
    event_id: String(item.event_id || ''),
    event: String(item.event || [item.home_team,item.away_team].filter(Boolean).join(' - ')),
    league: String(item.league || ''),
    market,
    selection: String(item.selection || ''),
    odds: String(item.odds || ''),
    kickoff: String(item.commence_time || ''),
    line: item.line == null ? String(selectionLine(item.selection) ?? '') : String(item.line),
  });
  return { pathname: '/bet-ledger', search: '?' + params.toString() };
};
const calculatorRoute = (item: MarketRow) => {
  const params = new URLSearchParams({
    label: String(item.event || [item.home_team,item.away_team].filter(Boolean).join(' - ')) + ' · ' + outcomeLabel(item.selection || ''),
    odds: String(item.odds || ''),
  });
  return { pathname: '/tickets', search: '?' + params.toString() };
};
const validTimestamp = (value?: string) => Boolean(value && Number.isFinite(new Date(value).getTime()));

function noVigProbability(group: Quote[], quote: Quote): number | null {
  const market = marketType(quote.market || '');
  const required = market === '1X2' ? ['HOME', 'DRAW', 'AWAY']
    : market === 'TOTALS' ? ['OVER', 'UNDER']
    : market === 'BTTS' ? ['YES', 'NO'] : [];
  if (!required.length || !eventKey(quote) || !quote.bookmaker) return null;

  const sameMarket = group.filter(item =>
    item.is_stale === false && item.playable_it === true && !item.derived_from &&
    marketGroupKey(item) === marketGroupKey(quote) &&
    typeof item.odds === 'number' && Number.isFinite(item.odds) && item.odds > 1
  );
  const byOutcome = new Map<string, Quote[]>();
  sameMarket.forEach(item => {
    const selection = normalizeSelection(item.selection);
    byOutcome.set(selection, [...(byOutcome.get(selection) || []), item]);
  });

  // Duplicated outcomes are ambiguous (e.g. multiple snapshots); never choose one silently.
  if (required.some(key => (byOutcome.get(key) || []).length !== 1)) return null;
  const outcomes = required.map(key => byOutcome.get(key)![0]);
  // No-vig is meaningful only when all outcomes were observed together.
  // Never combine asynchronous snapshots merely because each is individually fresh.
  const observedAt = outcomes.map(item => item.last_update && validTimestamp(item.last_update)
    ? new Date(item.last_update).getTime() : Number.NaN);
  if (observedAt.some(value => !Number.isFinite(value))
    || Math.max(...observedAt) - Math.min(...observedAt) > 5 * 60 * 1000) return null;
  const total = outcomes.reduce((sum, item) => sum + 1 / (item.odds as number), 0);
  const targetSelection = normalizeSelection(quote.selection);
  const target = byOutcome.get(targetSelection);
  if (!target || target.length !== 1 || !Number.isFinite(total) || total <= 0) return null;
  return (1 / (target[0].odds as number)) / total;
}

const TodaysBestBets = () => {
  const [board, setBoard] = useState<BoardResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [filter, setFilter] = useState<MarketFilter>('ALL');
  const [search, setSearch] = useState('');
  const [sort, setSort] = useState<'KICKOFF' | 'ODDS' | 'FRESH'>('KICKOFF');
  const [competition, setCompetition] = useState('ALL');
  const [minOdds, setMinOdds] = useState('');
  const [maxOdds, setMaxOdds] = useState('');
  const [completeOnly, setCompleteOnly] = useState(false);
  const [profile, setProfile] = useState<AnalysisProfile>('ALL');
  const [lastRefresh, setLastRefresh] = useState('');
  const [clockNow, setClockNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setClockNow(Date.now()), 30000);
    return () => window.clearInterval(timer);
  }, []);
  const [expandedMovement, setExpandedMovement] = useState<string | null>(null);
  const [movementCache, setMovementCache] = useState<Record<string, MovementItem | null>>({});
  const [movementLoading, setMovementLoading] = useState<string | null>(null);
  const [movementErrors, setMovementErrors] = useState<Record<string, string>>({});
  const refresh = useCallback(async () => {
    setLoading(true); setError('');
    try {
      const response = await getSisalOddsBoard(undefined, '1x2,ou,btts', 5000);
      const data = response.data as BoardResponse;
      setBoard(data);
      setLastRefresh(new Date().toLocaleTimeString('it-IT'));
    } catch (e: any) {
      setError(e?.response?.data?.detail || 'Feed quote non raggiungibile. Nessuna quota viene inventata o recuperata da fonti alternative.');
    } finally { setLoading(false); }
  }, []);
  const loadArchive = useCallback(async () => {
    setLoading(true); setError('');
    try {
      const response = await getSisalOddsArchiveBoard(undefined, '1x2,ou,btts', 5000);
      setBoard(response.data as BoardResponse);
      setLastRefresh('Archivio locale · nessuna chiamata provider');
    } catch (e: any) {
      setError(e?.response?.data?.detail || 'Archivio quote non raggiungibile.');
    } finally { setLoading(false); }
  }, []);
  useEffect(() => { void loadArchive(); }, [loadArchive]);
  const boardFetchedAt = board?.fetched_at ? new Date(board.fetched_at).getTime() : Number.NaN;
  const boardAgeRawSeconds = Number.isFinite(boardFetchedAt) ? (clockNow - boardFetchedAt) / 1000 : Number.NaN;
  const boardAgeSeconds = Number.isFinite(boardAgeRawSeconds) ? Math.max(0, boardAgeRawSeconds) : Number.POSITIVE_INFINITY;
  const boardFresh = Number.isFinite(boardAgeRawSeconds) && boardAgeRawSeconds >= -300 && boardAgeRawSeconds <= 900;
  const quoteAgeNow = (item: Quote) => {
    const fetched = item.fetched_at && validTimestamp(item.fetched_at) ? new Date(item.fetched_at).getTime() : boardFetchedAt;
    const elapsed = Number.isFinite(fetched) ? Math.max(0, (clockNow - fetched) / 1000) : 0;
    return item.age_seconds != null && Number.isFinite(Number(item.age_seconds)) ? Number(item.age_seconds) + elapsed : Number.POSITIVE_INFINITY;
  };

  const rows = useMemo<MarketRow[]>(() => {
    // Strict identity: records without provider event ID or kickoff are excluded.
    // Age is advanced locally from fetched_at, so a tab left open cannot keep displaying stale prices as fresh.
    const all = (board?.items || []).filter(item =>
      board?.feed_complete_for_italy !== false && Boolean(item.event_id?.trim()) && validTimestamp(item.commence_time) && Date.parse(item.commence_time ?? '') > clockNow && item.bookmaker?.toLowerCase() === 'sisal' && !item.derived_from &&
      isTopFiveLeague(item.league) && item.playable_it === true && item.is_stale === false &&
      Boolean(item.bookmaker_country && ['IT', 'ITALY'].includes(item.bookmaker_country.toUpperCase())) &&
      (!item.scope || item.scope === 'match') && (!item.period || item.period === 'full_time') &&
      boardFresh && item.age_seconds !== null && item.age_seconds !== undefined && Number.isFinite(Number(item.age_seconds)) && Number(item.age_seconds) >= 0 && quoteAgeNow(item) <= 900 &&
      typeof item.odds === 'number' && Number.isFinite(item.odds) && item.odds > 1
    );
    const grouped = new Map<string, Quote[]>();
    all.forEach(item => { const key = marketGroupKey(item); grouped.set(key, [...(grouped.get(key) || []), item]); });
    let result: MarketRow[] = all.map(item => {
      const probability = noVigProbability(grouped.get(marketGroupKey(item)) || [], item);
      return { ...item, fairProbability: probability, fairOdds: probability !== null ? 1 / probability : null };
    });
    if (profile === 'PRUDENT') result = result.filter(item => (item.odds ?? 0) <= 1.60);
    if (profile === 'BALANCED') result = result.filter(item => (item.odds ?? 0) > 1.60 && (item.odds ?? 0) <= 2.50);
    if (profile === 'INTERESTING') result = result.filter(item => (item.odds ?? 0) > 2.50 && (item.odds ?? 0) <= 4.00);
    if (profile === 'HIGH') result = result.filter(item => (item.odds ?? 0) > 4.00 && (item.odds ?? 0) <= 6.00);
    if (profile === 'EXTREME') result = result.filter(item => (item.odds ?? 0) > 6.00);
    if (profile === 'AVOID') result = result.filter(item => item.fairProbability === null);
    if (filter !== 'ALL') result = result.filter(item => marketType(item.market || '') === filter);
    if (competition !== 'ALL') result = result.filter(item => item.league === competition);
    if (search.trim()) result = result.filter(item => [item.event, item.home_team, item.away_team, item.league].join(' ').toLowerCase().includes(search.toLowerCase()));
    const minValue = minOdds.trim() ? Number(minOdds) : null;
    const maxValue = maxOdds.trim() ? Number(maxOdds) : null;
    if (minValue !== null && Number.isFinite(minValue)) result = result.filter(item => (item.odds ?? 0) >= minValue);
    if (maxValue !== null && Number.isFinite(maxValue)) result = result.filter(item => (item.odds ?? Infinity) <= maxValue);
    if (completeOnly) result = result.filter(item => item.fairProbability !== null);
    result.sort((a,b) => sort === 'ODDS' ? (b.odds || 0) - (a.odds || 0) : sort === 'FRESH' ? quoteAgeNow(a) - quoteAgeNow(b) : new Date(a.commence_time || 0).getTime() - new Date(b.commence_time || 0).getTime());
    return result;
  }, [board, boardAgeSeconds, boardFresh, filter, search, sort, competition, minOdds, maxOdds, completeOnly, profile]);
  const toggleMovement = async (item: MarketRow) => {
    const key = movementKey(item);
    if (expandedMovement === key) {
      setExpandedMovement(null);
      return;
    }
    setExpandedMovement(key);
    if (Object.prototype.hasOwnProperty.call(movementCache, key) || movementLoading === key) return;
    setMovementLoading(key);
    setMovementErrors(current => ({ ...current, [key]: '' }));
    try {
      const response = await getOddsMovement(
        String(item.event_id),
        item.market,
        normalizeSelection(item.selection),
        'sisal',
      );
      const candidate = (response.data.items || []).find((row: MovementItem) =>
        row.bookmaker === 'sisal'
        && row.market === item.market
        && normalizeSelection(row.selection) === normalizeSelection(item.selection)
        && (row.line == null ? 'no-line' : String(Number(row.line))) === normalizedLine(item)
      ) as MovementItem | undefined;
      setMovementCache(current => ({ ...current, [key]: candidate ?? null }));
    } catch (error: any) {
      setMovementErrors(current => ({
        ...current,
        [key]: error?.response?.data?.detail ?? error?.message ?? 'Storico quote non disponibile.',
      }));
    } finally {
      setMovementLoading(null);
    }
  };

  const competitions = useMemo(() => Array.from(new Set((board?.items || []).filter(item => item.bookmaker?.toLowerCase() === 'sisal' && isTopFiveLeague(item.league)).map(item => item.league).filter((value): value is string => Boolean(value)))).sort((a,b) => a.localeCompare(b, 'it')), [board]);
  const minValue = minOdds.trim() === '' ? null : Number(minOdds);
  const maxValue = maxOdds.trim() === '' ? null : Number(maxOdds);
  const invalidRange = (minValue !== null && (!Number.isFinite(minValue) || minValue < 1.01))
    || (maxValue !== null && (!Number.isFinite(maxValue) || maxValue < 1.01))
    || (minValue !== null && maxValue !== null && minValue > maxValue);
  const rejectedRecords = (board?.items || []).filter(item => board?.feed_complete_for_italy === false || !item.event_id?.trim() || !validTimestamp(item.commence_time) || Date.parse(item.commence_time ?? '') <= clockNow || item.bookmaker?.toLowerCase() !== 'sisal' || Boolean(item.derived_from) || !isTopFiveLeague(item.league) || item.is_stale !== false || item.age_seconds === null || item.age_seconds === undefined || !Number.isFinite(Number(item.age_seconds)) || Number(item.age_seconds) < 0 || quoteAgeNow(item) > 900 || !boardFresh || item.playable_it !== true || (!item.bookmaker_country || !['IT', 'ITALY'].includes(item.bookmaker_country.toUpperCase()))).length;
  const events = new Set(rows.map(item => eventKey(item))).size;
  const completeMarkets = new Set(rows.filter(item => item.fairProbability !== null).map(item => marketGroupKey(item))).size;
  const fmtPct = (value: number | null) => value === null ? 'n/d' : (value * 100).toFixed(1) + '%';
  const groupedEvents = useMemo(() => {
    const byEvent = new Map<string, MarketRow[]>();
    rows.forEach(item => {
      const key = eventKey(item);
      byEvent.set(key, [...(byEvent.get(key) || []), item]);
    });
    return Array.from(byEvent.entries()).map(([key, items]) => {
      const markets = new Map<string, MarketRow[]>();
      items.forEach(item => {
        const marketKey = marketGroupKey(item);
        markets.set(marketKey, [...(markets.get(marketKey) || []), item]);
      });
      return { key, items, markets: Array.from(markets.entries()) };
    }).sort((a,b) => new Date(a.items[0]?.commence_time || 0).getTime() - new Date(b.items[0]?.commence_time || 0).getTime());
  }, [rows]);

  return <div className="space-y-5">
    <header className="flex flex-wrap items-end justify-between gap-4">
      <div><p className="eyebrow">Mercati · Sisal via aggregatore</p><h1 className="page-title">Quote osservate</h1><p className="mt-2 max-w-2xl text-sm text-slate-400">Prezzi disponibili per le partite future dei cinque campionati. Le probabilità no-vig descrivono il mercato, non sono previsioni indipendenti.</p></div>
      <button onClick={() => void refresh()} disabled={loading || isDemoMode} className="btn-primary">{loading ? 'Lettura / aggiornamento…' : 'Aggiorna feed live'}</button>
    </header>
    {isDemoMode && <div className="notice-warning">Ambiente demo: nessuna richiesta al provider e nessuna quota simulata viene mostrata.</div>}
    {error && <div role="alert" className="notice-warning">{error}</div>}
    {board?.archive_read && <div className="text-xs text-slate-500">Vista archivio locale · nessuna richiesta al provider · ultima osservazione {board.fetched_at ? fmtTime(board.fetched_at) : 'non disponibile'}.</div>}
    {board && !boardFresh && <div role="status" className="notice-warning">Feed non aggiornato: le quote non vengono mostrate come attuali. Aggiorna per ottenere nuove osservazioni.</div>}
    {board?.feed_complete_for_italy === false && <div role="alert" className="notice-warning">Feed italiano incompleto: le osservazioni parziali sono escluse. {board.feed_warning || ''}</div>}

    <section className="workspace-overview-strip">
      <div><span>Eventi coperti</span><strong>{events}</strong></div>
      <div><span>Mercati completi</span><strong>{completeMarkets}</strong></div>
      <div><span>Esiti osservati</span><strong>{rows.length}</strong></div>
      <div><span>Ultima lettura</span><strong className="text-sm">{board?.fetched_at ? fmtTime(board.fetched_at) : '—'}</strong></div>
    </section>

    <section className="match-toolbar">
      <label className="match-search"><span aria-hidden="true">⌕</span><input aria-label="Cerca partita o squadra" value={search} onChange={e => setSearch(e.target.value)} placeholder="Cerca partita o squadra…" /></label>
      <select aria-label="Campionato" className="field-input match-filter" value={competition} onChange={e => setCompetition(e.target.value)}><option value="ALL">Tutti i campionati</option>{competitions.map(value => <option key={value} value={value}>{value}</option>)}</select>
      <select aria-label="Mercato" className="field-input match-filter" value={filter} onChange={e => setFilter(e.target.value as MarketFilter)}><option value="ALL">Tutti i mercati</option><option value="1X2">1X2</option><option value="TOTALS">Over / Under</option><option value="BTTS">Goal / No Goal</option></select>
      <select aria-label="Ordinamento" className="field-input match-filter" value={sort} onChange={e => setSort(e.target.value as typeof sort)}><option value="KICKOFF">Per orario</option><option value="ODDS">Quota più alta</option><option value="FRESH">Più recenti</option></select>
    </section>
    <div className="flex flex-wrap items-center justify-between gap-3">
      <label className="flex items-center gap-2 text-xs text-slate-400"><input type="checkbox" checked={completeOnly} onChange={e => setCompleteOnly(e.target.checked)} className="h-4 w-4 accent-lime-400" /> Solo mercati completi con probabilità no-vig</label>
      <button onClick={() => { setSearch(''); setCompetition('ALL'); setFilter('ALL'); setSort('KICKOFF'); setCompleteOnly(false); setMinOdds(''); setMaxOdds(''); setProfile('ALL'); }} className="text-xs font-semibold text-lime-300">Azzera filtri</button>
    </div>
    <details className="rounded-xl border border-slate-800 bg-slate-900/40 p-3">
      <summary className="cursor-pointer text-xs font-semibold text-slate-300">Filtri quota e criteri di inclusione</summary>
      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        <label className="field-label">Quota minima<input className="field-input" type="number" min="1.01" step="0.01" value={minOdds} onChange={e => setMinOdds(e.target.value)} placeholder="1,01" /></label>
        <label className="field-label">Quota massima<input className="field-input" type="number" min="1.01" step="0.01" value={maxOdds} onChange={e => setMaxOdds(e.target.value)} placeholder="10,00" /></label>
      </div>
      {invalidRange && <p role="alert" className="mt-2 text-xs text-amber-300">Intervallo non valido: usa quote da 1,01 in su e verifica che la minima non superi la massima.</p>}
      <p className="mt-3 text-xs leading-5 text-slate-500">Sono inclusi soltanto eventi identificati, futuri, dei cinque campionati, con flag Italia, prezzo non derivato e osservazione entro 15 minuti. Record esclusi dal controllo: {rejectedRecords.toLocaleString('it-IT')}.</p>
    </details>

    <section className="workspace-surface overflow-hidden">
      <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3"><h2 className="text-sm font-semibold text-white">Partite e mercati</h2><span className="text-xs text-slate-500">{groupedEvents.length} partite</span></div>
      {loading && !board && <div className="empty-state m-4">Caricamento quote…</div>}
      {!groupedEvents.length && <div className="empty-state m-4"><strong className="block text-slate-300">{board?.items?.length ? 'Nessun mercato corrisponde ai filtri' : 'Nessuna quota recente disponibile'}</strong><span className="mt-2 block">{board?.items?.length ? 'Rimuovi alcuni filtri o amplia l’intervallo delle quote.' : 'L’archivio locale è vuoto. Usa “Aggiorna feed live” per acquisire nuove osservazioni: la richiesta consuma quota del provider e può essere limitata.'}</span><div className="mt-3 flex flex-wrap justify-center gap-3"><Link to="/settings" className="text-xs font-semibold text-lime-300">Verifica configurazione fonti</Link><Link to="/historical" className="text-xs font-semibold text-lime-300">Apri dati storici</Link></div></div>}
      {groupedEvents.map(event => {
        const first = event.items[0];
        return <article key={event.key} className="border-b border-slate-800 last:border-0">
          <div className="flex flex-wrap items-center justify-between gap-3 bg-[#0e161f] px-4 py-3">
            <div className="min-w-0"><div className="text-[10px] font-semibold uppercase tracking-wider text-lime-300">{first.league || 'Competizione n/d'}</div><h3 className="mt-1 truncate text-sm font-semibold text-white">{first.home_team || first.event || 'Casa'} <span className="mx-1 text-slate-500">—</span>{first.away_team || ''}</h3></div>
            <div className="text-right"><div className="text-xs font-semibold tabular-nums text-slate-200">{fmtTime(first.commence_time)}</div><div className="mt-1 text-[10px] text-slate-500">Sisal · feed aggregato</div></div>
          </div>
          <div className="space-y-3 p-3 sm:p-4">
            {event.markets.map(([marketKey, outcomes]) => <div key={marketKey} className="rounded-xl border border-slate-800 bg-[#0c131b] p-3">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2"><div className="text-xs font-semibold text-slate-200">{marketLabel(outcomes[0]?.market || '')}{normalizedLine(outcomes[0]) !== 'no-line' ? ' · Linea ' + normalizedLine(outcomes[0]) : ''}</div><span className={outcomes.every(x => x.fairProbability !== null) ? 'pill-success' : 'pill-warning'}>{outcomes.every(x => x.fairProbability !== null) ? 'Mercato completo' : 'No-vig non calcolabile'}</span></div>
              <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                {outcomes.map(item => {
                  const key = movementKey(item);
                  return <div key={key} className="rounded-lg border border-slate-800 bg-slate-900/70 p-3">
                    <div className="flex items-center justify-between gap-2"><span className="text-xs text-slate-400">{outcomeLabel(item.selection || '')}</span><strong className="text-xl font-bold tabular-nums text-white">{fmtOdds(item.odds)}</strong></div>
                    <div className="mt-2 flex items-center justify-between gap-2"><span className="text-[10px] text-slate-500">No-vig: {fmtPct(item.fairProbability)}</span><button type="button" onClick={() => void toggleMovement(item)} disabled={movementLoading !== null && movementLoading !== key} className="text-[10px] font-semibold text-lime-300 disabled:opacity-40">{expandedMovement === key ? 'Nascondi storico' : 'Storico prezzo'}</button></div>
                    <div className="mt-3 flex flex-wrap items-center gap-3 border-t border-slate-800 pt-2">
                      <Link className="text-[10px] font-semibold text-sky-300 hover:text-sky-200" to={calculatorRoute(item)}>Usa nel calcolatore</Link>
                      <Link className="text-[10px] font-semibold text-lime-300 hover:text-lime-200" to={ledgerRoute(item)}>Precompila registro</Link>
                    </div>
                    {item.suspension_known !== true && <p className="mt-2 text-[10px] text-amber-300">Stato sospensione non verificato</p>}
                    {expandedMovement === key && <div className="mt-3 border-t border-slate-800 pt-3">
                      {movementLoading === key ? <p className="text-xs text-slate-400">Caricamento storico…</p>
                        : movementErrors[key] ? <p className="text-xs text-amber-300">{movementErrors[key]}</p>
                        : !movementCache[key] ? <p className="text-xs text-slate-500">Nessuno storico disponibile per questo esito.</p>
                        : <div className="grid grid-cols-2 gap-2 text-xs"><div><span className="block text-slate-500">Prima</span><strong>{movementCache[key]!.opening_odds.toFixed(2)}</strong></div><div><span className="block text-slate-500">Ultima</span><strong>{movementCache[key]!.latest_odds.toFixed(2)}</strong></div><div><span className="block text-slate-500">Variazione</span><strong>{movementCache[key]!.change_percent == null ? 'n/d' : movementCache[key]!.change_percent!.toFixed(2) + '%'}</strong></div><div><span className="block text-slate-500">Osservazioni</span><strong>{movementCache[key]!.observations}</strong></div></div>}
                    </div>}
                  </div>;
                })}
              </div>
            </div>)}
          </div>
        </article>;
      })}
    </section>
    <details className="text-xs text-slate-500"><summary className="cursor-pointer">Provenienza e limiti del feed</summary><p className="mt-2 leading-5">{board?.license_notice || 'Le quote provengono da un aggregatore esterno con filtro bookmaker Sisal e paese Italia. L’orario di lettura non è un timestamp nativo Sisal e non garantisce che il prezzo sia ancora eseguibile.'} Le probabilità no-vig sono normalizzazioni matematiche dei prezzi osservati, non stime indipendenti. Nessuna giocata viene promossa: il modello non è ancora validato.</p></details>
  </div>;
};
export default TodaysBestBets;
