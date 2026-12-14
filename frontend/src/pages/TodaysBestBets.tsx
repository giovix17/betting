import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { getSisalOddsBoard, getOddsMovement, isDemoMode } from '../services/api';

type Quote = {
  event_id?: string; event?: string; home_team?: string; away_team?: string;
  commence_time?: string; league?: string; market?: string; line?: number | null;
  selection?: string; odds?: number; bookmaker?: string; last_update?: string;
  age_seconds?: number | null; is_stale?: boolean; playable_it?: boolean;
  source?: string; fetched_at?: string; bookmaker_country?: string; derived_from?: string | null; suspension_known?: boolean; scope?: string; period?: string;
};
type BoardResponse = { items?: Quote[]; returned?: number; fetched_at?: string; generated_at?: string | null; source?: string; mock?: boolean; license_notice?: string; rate_limit_remaining?: string | null; feed_complete_for_italy?: boolean; partial_sources?: string[]; feed_warning?: string };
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
const validTimestamp = (value?: string) => Boolean(value && Number.isFinite(new Date(value).getTime()));

function noVigProbability(group: Quote[], quote: Quote): number | null {
  const market = marketType(quote.market || '');
  const required = market === '1X2' ? ['HOME', 'DRAW', 'AWAY']
    : market === 'TOTALS' ? ['OVER', 'UNDER']
    : market === 'BTTS' ? ['YES', 'NO'] : [];
  if (!required.length || !eventKey(quote) || !quote.bookmaker) return null;

  const sameMarket = group.filter(item =>
    item.suspension_known === true && marketGroupKey(item) === marketGroupKey(quote) &&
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
  const boardFetchedAt = board?.fetched_at ? new Date(board.fetched_at).getTime() : Number.NaN;
  const boardAgeRawSeconds = Number.isFinite(boardFetchedAt) ? (clockNow - boardFetchedAt) / 1000 : Number.NaN;
  const boardAgeSeconds = Number.isFinite(boardAgeRawSeconds) ? Math.max(0, boardAgeRawSeconds) : Number.POSITIVE_INFINITY;
  const boardFresh = Number.isFinite(boardAgeRawSeconds) && boardAgeRawSeconds >= -300 && boardAgeRawSeconds <= 900;

  const rows = useMemo<MarketRow[]>(() => {
    // Strict identity: records without provider event ID or kickoff are excluded.
    // Age is advanced locally from fetched_at, so a tab left open cannot keep displaying stale prices as fresh.
    const all = (board?.items || []).filter(item =>
      board?.feed_complete_for_italy !== false && Boolean(item.event_id?.trim()) && validTimestamp(item.commence_time) && Date.parse(item.commence_time ?? '') > clockNow && item.bookmaker?.toLowerCase() === 'sisal' && !item.derived_from &&
      isTopFiveLeague(item.league) && item.playable_it === true && item.is_stale === false &&
      Boolean(item.bookmaker_country && ['IT', 'ITALY'].includes(item.bookmaker_country.toUpperCase())) &&
      (!item.scope || item.scope === 'match') && (!item.period || item.period === 'full_time') &&
      boardFresh && item.age_seconds !== null && item.age_seconds !== undefined && Number.isFinite(Number(item.age_seconds)) && Number(item.age_seconds) >= 0 && Number(item.age_seconds) + boardAgeSeconds <= 900 &&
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
    result.sort((a,b) => sort === 'ODDS' ? (b.odds || 0) - (a.odds || 0) : sort === 'FRESH' ? (a.age_seconds ?? Infinity) - (b.age_seconds ?? Infinity) : new Date(a.commence_time || 0).getTime() - new Date(b.commence_time || 0).getTime());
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
  const rejectedRecords = (board?.items || []).filter(item => board?.feed_complete_for_italy === false || !item.event_id?.trim() || !validTimestamp(item.commence_time) || Date.parse(item.commence_time ?? '') <= clockNow || item.bookmaker?.toLowerCase() !== 'sisal' || Boolean(item.derived_from) || !isTopFiveLeague(item.league) || item.is_stale !== false || item.age_seconds === null || item.age_seconds === undefined || !Number.isFinite(Number(item.age_seconds)) || Number(item.age_seconds) < 0 || Number(item.age_seconds) + boardAgeSeconds > 900 || !boardFresh || item.playable_it !== true || (!item.bookmaker_country || !['IT', 'ITALY'].includes(item.bookmaker_country.toUpperCase()))).length;
  const events = new Set(rows.map(item => eventKey(item))).size;
  const completeMarkets = new Set(rows.filter(item => item.fairProbability !== null).map(item => marketGroupKey(item))).size;
  const fmtPct = (value: number | null) => value === null ? 'Non calcolabile' : `${(value * 100).toFixed(1)}%`;
  return <div className="space-y-6">
    <section className="relative overflow-hidden rounded-3xl border border-slate-800 bg-gradient-to-br from-slate-900 via-[#101b31] to-slate-950 p-5 sm:p-7">
      <div className="absolute -right-16 -top-20 h-64 w-64 rounded-full bg-blue-500/10 blur-3xl" />
      <div className="relative flex flex-wrap items-end justify-between gap-4">
        <div><p className="eyebrow">Feed Sisal · prezzi osservati</p><h1 className="page-title text-3xl sm:text-4xl">Prezzi e mercati disponibili</h1>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-400">Prezzi osservati dal feed con controlli su freschezza, identità, mercato e completezza. Non sono pronostici: un prezzo interessante non diventa automaticamente una giocata.</p>
        </div>
        <button onClick={() => void refresh()} disabled={loading || isDemoMode} className="btn-primary min-w-40">{loading ? 'Sincronizzazione…' : '↻ Aggiorna quote'}</button>
      </div>
      <div className="relative mt-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[
          ['Quote osservate', rows.length.toString(), 'Sisal · top 5 · flag Italia · max 15 min'],
          ['Partite coperte', events.toString(), 'Eventi con almeno una quota valida'],
          ['Mercati completi', completeMarkets.toString(), 'Mercati con tutti gli esiti univoci'],
          ['Ultima lettura', lastRefresh || '—', board?.fetched_at ? fmtTime(board.fetched_at) : 'Sincronizzazione manuale']
        ].map(([label,value,detail]) => <div key={label} className="rounded-2xl border border-white/5 bg-black/20 p-4"><p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">{label}</p><p className="mt-2 text-2xl font-semibold tabular-nums text-white">{value}</p><p className="mt-1 text-[11px] text-slate-500">{detail}</p></div>)}
      </div>
    </section>
    {isDemoMode && <div className="notice-warning">Preview demo: la sezione non interroga il provider e non mostra quote sintetiche come opportunità reali.</div>}
    {error && <div role="alert" className="notice-warning">{error} {board?.items?.length ? 'Le osservazioni precedenti restano consultabili solo finché non superano la soglia di freschezza.' : ''}</div>}
    {board && !boardFresh && <div role="status" className="notice-warning">Il feed visualizzato ha superato i 15 minuti o non dispone di un timestamp affidabile. Le quote non vengono più mostrate come attuali: aggiorna il feed per ottenere nuove osservazioni.</div>}
    {board?.feed_complete_for_italy === false && <div role="alert" className="notice-warning">Feed italiano incompleto: {board.feed_warning ?? 'il provider segnala una risposta parziale'} ({(board.partial_sources ?? []).join(', ') || 'sorgente non specificata'}). Le quote di questa risposta non vengono mostrate come confrontabili né archiviate; le osservazioni precedenti sono state marcate obsolete.</div>}
    <section className="rounded-2xl border border-amber-900/60 bg-amber-950/20 p-4 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-3"><div><p className="text-xs font-semibold uppercase tracking-wider text-amber-300">Controllo integrità · attivo</p><h2 className="mt-1 text-lg font-semibold text-white">Nessuna giocata promossa senza modello calibrato</h2></div><span className="pill-warning">SEGNALI BLOCCATI</span></div>
      <p className="mt-2 text-sm leading-6 text-slate-300">Le quote sono osservazioni restituite dal provider aggregatore: non confermano che il prezzo sia ancora eseguibile presso l'operatore. La probabilità no-vig rimuove il margine quando sono presenti tutti gli esiti distinti dello stesso evento, bookmaker, mercato e linea; non è una previsione indipendente. Finché calibrazione e backtest cronologico non superano i controlli, vantaggio stimato e affidabilità del modello restano non disponibili.</p>
    </section>
    <section className="panel">
      <div className="flex flex-wrap items-center justify-between gap-3"><div><h2 className="section-title">Esplora le quote disponibili</h2><p className="mt-1 text-xs text-slate-500">Solo quote con ID evento, orario, flag Italia e aggiornamento entro 15 minuti. Il confronto usa esclusivamente esiti omogenei.</p></div><span className="pill-neutral">{rows.length} quote</span></div>
      <div className="mt-4 rounded-xl border border-slate-800 bg-slate-950/60 p-3">
        <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">Profili di esplorazione · fasce quota indicative</p>
        <div className="mt-2 flex flex-wrap gap-2">
          {([
            ['ALL','Tutte'],['PRUDENT','Quote basse · ≤1,60'],['BALANCED','Quote medie · 1,61–2,50'],
            ['INTERESTING','Quote medio-alte · 2,51–4,00'],['HIGH','Quote alte · 4,01–6,00'],['EXTREME','Quote molto alte · >6,00'],['AVOID','Non valutabili · mercato incompleto']
          ] as [AnalysisProfile,string][]).map(([value,label]) => <button key={value} onClick={() => setProfile(value)} className={'rounded-lg border px-3 py-2 text-xs transition ' + (profile === value ? 'border-cyan-500/60 bg-cyan-500/10 text-cyan-200' : 'border-slate-700 text-slate-400 hover:border-slate-500')}>{label}</button>)}
        </div>
        <p className="mt-2 text-xs text-slate-500">Le fasce classificano soltanto il prezzo decimale: non rappresentano probabilità, sicurezza o consigli di puntata. “Non valutabili” raccoglie mercati per cui non è calcolabile una probabilità no-vig completa.</p>
      </div>
      <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        <input aria-label="Cerca squadra, partita o competizione" className="field-input" value={search} onChange={event => setSearch(event.target.value)} placeholder="Cerca squadra o partita…" />
        <select aria-label="Filtra competizione" className="field-input" value={competition} onChange={event => setCompetition(event.target.value)}><option value="ALL">Tutte le competizioni</option>{competitions.map(value => <option key={value} value={value}>{value}</option>)}</select>
        <select aria-label="Filtra mercato" className="field-input" value={filter} onChange={event => setFilter(event.target.value as MarketFilter)}><option value="ALL">Tutti i mercati</option><option value="1X2">1X2</option><option value="TOTALS">Over / Under</option><option value="BTTS">Goal / No Goal</option></select>
        <select aria-label="Ordina quote" className="field-input" value={sort} onChange={event => setSort(event.target.value as typeof sort)}><option value="KICKOFF">Ordina: orario</option><option value="ODDS">Ordina: quota più alta</option><option value="FRESH">Ordina: più recenti</option></select>
        <div className="grid grid-cols-2 gap-2"><input aria-label="Quota minima" className="field-input min-w-0" type="number" min="1.01" step="0.01" value={minOdds} onChange={event => setMinOdds(event.target.value)} placeholder="Quota min."/><input aria-label="Quota massima" className="field-input min-w-0" type="number" min="1.01" step="0.01" value={maxOdds} onChange={event => setMaxOdds(event.target.value)} placeholder="Quota max."/></div>
      </div>
      <div className="mt-3 flex flex-wrap items-center justify-between gap-3"><label className="flex cursor-pointer items-center gap-2 text-xs text-slate-400"><input type="checkbox" checked={completeOnly} onChange={event => setCompleteOnly(event.target.checked)} className="h-4 w-4 accent-cyan-500"/> Mostra solo mercati completi (no-vig calcolabile)</label><button onClick={() => { setSearch(''); setCompetition('ALL'); setFilter('ALL'); setSort('KICKOFF'); setMinOdds(''); setMaxOdds(''); setCompleteOnly(false); setProfile('ALL'); }} className="text-xs font-semibold text-cyan-300 hover:text-cyan-200">Azzera filtri</button></div>
      {invalidRange && <p role="alert" className="mt-3 text-xs text-amber-300">Inserisci quote numeriche pari o superiori a 1,01; la quota minima non può superare la massima.</p>}
      <div className="mt-4 space-y-3">
        {rows.map((item,index) => <article key={`${eventKey(item)}-${item.bookmaker}-${item.market}-${normalizedLine(item)}-${normalizeSelection(item.selection)}-${index}`} className="rounded-2xl border border-slate-800 bg-slate-950/60 p-4 transition hover:border-slate-600">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="min-w-0 flex-1"><div className="flex flex-wrap items-center gap-2"><span className="text-[10px] font-semibold uppercase tracking-wider text-blue-300">{item.league || 'Competizione n/d'}</span><span className="pill-neutral">{marketLabel(item.market || '')}</span><span className="pill-neutral">{item.bookmaker} · osservata</span>{item.suspension_known === true ? <span className="pill-neutral">Stato sospensione noto</span> : <span className="pill-warning">Sospensione non verificata</span>}</div>
              <h3 className="mt-2 text-base font-semibold text-white">{item.event || [item.home_team,item.away_team].filter(Boolean).join(' vs ') || 'Evento non identificato'}</h3>
              <p className="mt-1 text-xs text-slate-500">{fmtTime(item.commence_time)} · {outcomeLabel(item.selection || '')}{normalizedLine(item) !== 'no-line' ? ` · Linea ${normalizedLine(item)}` : ''}</p>
            </div>
            <div className="min-w-24 text-right"><p className="text-[10px] uppercase tracking-wider text-slate-500">Quota rilevata</p><p className="mt-1 text-3xl font-bold tabular-nums text-white">{fmtOdds(item.odds)}</p></div>
          </div>
          <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-2 lg:grid-cols-5">
            <div className="rounded-xl bg-slate-900 p-3"><p className="text-[10px] uppercase text-slate-500">Prob. no-vig</p><p className="mt-1 text-sm font-semibold text-slate-200">{fmtPct(item.fairProbability)}</p></div>
            <div className="rounded-xl bg-slate-900 p-3"><p className="text-[10px] uppercase text-slate-500">Riferimento no-vig Sisal</p><p className="mt-1 text-sm font-semibold text-slate-200">{item.fairOdds !== null ? item.fairOdds.toFixed(2) : '—'}</p></div><div className="rounded-xl bg-slate-900 p-3"><p className="text-[10px] uppercase text-slate-500">Quota Sisal osservata</p><p className="mt-1 text-sm font-semibold text-cyan-200">{fmtOdds(item.odds)}</p><p className="text-[10px] text-slate-500">Unico operatore · fonte aggregata</p></div>
            <div className="rounded-xl bg-slate-900 p-3"><p className="text-[10px] uppercase text-slate-500">Vantaggio modello</p><p className="mt-1 text-sm font-semibold text-amber-300">Non disponibile</p></div>
            <div className="rounded-xl bg-slate-900 p-3"><p className="text-[10px] uppercase text-slate-500">Affidabilità</p><p className="mt-1 text-sm font-semibold text-amber-300">Non validata</p></div>
          </div>
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-slate-800 pt-3 text-[11px] text-slate-500"><span>Ultima lettura aggregatore: {fmtTime(item.last_update)} · età: {Math.max(0, Math.round(Number(item.age_seconds || 0) + boardAgeSeconds))}s</span><span className="font-semibold text-amber-300">OSSERVAZIONE · non è un consiglio</span></div>
          <div className="mt-3">
            <button type="button" onClick={() => void toggleMovement(item)} disabled={movementLoading !== null && movementLoading !== movementKey(item)} className="rounded-lg border border-slate-700 px-3 py-2 text-xs font-semibold text-cyan-300 hover:border-cyan-700 disabled:opacity-40">
              {expandedMovement === movementKey(item) ? 'Nascondi andamento' : 'Mostra andamento quota'}
            </button>
            {expandedMovement === movementKey(item) && <div className="mt-3 rounded-xl border border-slate-800 bg-slate-900/70 p-3">
              {movementLoading === movementKey(item) ? <p className="text-xs text-slate-400">Caricamento storico osservazioni…</p>
                : movementErrors[movementKey(item)] ? <p className="text-xs text-amber-300">{movementErrors[movementKey(item)]}</p>
                : !movementCache[movementKey(item)] ? <p className="text-xs text-slate-400">Nessuno storico disponibile per questo esito.</p>
                : <div className="grid gap-3 sm:grid-cols-4">
                  <div><p className="text-[10px] uppercase text-slate-500">Prima osservazione</p><p className="mt-1 text-sm font-semibold text-white">{movementCache[movementKey(item)]!.opening_odds.toFixed(2)}</p></div>
                  <div><p className="text-[10px] uppercase text-slate-500">Ultima osservazione</p><p className="mt-1 text-sm font-semibold text-white">{movementCache[movementKey(item)]!.latest_odds.toFixed(2)}</p></div>
                  <div><p className="text-[10px] uppercase text-slate-500">Variazione registrata</p><p className="mt-1 text-sm font-semibold text-white">{movementCache[movementKey(item)]!.change_percent == null ? 'Storico insufficiente' : `${movementCache[movementKey(item)]!.change_percent!.toFixed(2)}%`}</p></div>
                  <div><p className="text-[10px] uppercase text-slate-500">Osservazioni</p><p className="mt-1 text-sm font-semibold text-white">{movementCache[movementKey(item)]!.observations}</p><p className="text-[10px] text-slate-500">{movementCache[movementKey(item)]!.last_seen_at ? fmtTime(movementCache[movementKey(item)]!.last_seen_at!) : ''}</p></div>
                </div>}
              {movementCache[movementKey(item)] && <>{movementCache[movementKey(item)]!.latest_is_stale && <p className="mt-2 text-xs text-amber-300">L’ultima osservazione archiviata è attualmente obsoleta.</p>}<p className="mt-3 text-[10px] leading-4 text-slate-500">La prima osservazione archiviata non coincide necessariamente con l'apertura ufficiale del mercato. La variazione descrive soltanto i prezzi effettivamente salvati, non anticipa i movimenti futuri.</p></>}
            </div>}
          </div>
        </article>)}
        {!rows.length && <div className="empty-state"><p className="text-base font-semibold text-slate-300">{board?.feed_complete_for_italy === false ? 'Feed italiano incompleto: quote escluse' : board?.items?.length ? 'Nessuna quota corrisponde ai filtri' : 'Nessuna quota Sisal recente disponibile'}</p><p className="mt-2">{board?.feed_complete_for_italy === false ? 'Attendi una risposta completa del provider: le osservazioni parziali non vengono archiviate né utilizzate nei confronti.' : board?.items?.length ? 'Prova ad ampliare l’intervallo di quote, cambiare competizione o rimuovere il filtro sui mercati completi.' : 'Sincronizza il feed. Se non arrivano prezzi freschi e con il flag Italia, il sistema non inventa alternative.'}</p></div>}
      </div>
    </section>
    <section className="grid gap-4 lg:grid-cols-2">
      <div className="panel"><h2 className="section-title">Controllo qualità del feed</h2><p className="mt-3 text-sm text-slate-400">{rejectedRecords} record esclusi per identità incompleta, prezzo derivato, bookmaker fuori perimetro, campionato non incluso, flag Italia assente o quota scaduta. Nessun record escluso viene promosso come opportunità.</p><p className="mt-2 text-xs text-slate-500">Perimetro attuale: Sisal e i cinque principali campionati. Il confronto con altri operatori resta disattivato finché non viene autorizzato e configurato un provider aggiuntivo.</p></div><div className="panel"><h2 className="section-title">Perché una quota può non essere confrontabile</h2><ul className="mt-3 space-y-2 text-sm text-slate-400"><li>• Quota assente, sospesa, derivata da un altro bookmaker, non giocabile in Italia o più vecchia di 15 minuti.</li><li>• Manca almeno un esito necessario al calcolo no-vig.</li><li>• Esiti duplicati o non riconosciuti: il mercato viene escluso dal calcolo.</li><li>• Evento, bookmaker, mercato o linea non coincidono.</li><li>• Probabilità del modello non calibrata o dati statistici insufficienti.</li></ul></div>
      <div className="panel"><h2 className="section-title">Storico e rendimento</h2><p className="mt-3 text-sm leading-6 text-slate-400">Lo storico delle analisi dovrà registrare selezioni prima del calcio d'inizio, con quota, timestamp e stake immutabili. Ogni esito dovrà essere verificato. Al momento non esistono segnali calibrati da registrare: mostrare un ROI ora sarebbe fuorviante.</p><div className="mt-4 grid grid-cols-3 gap-2">{[['Vinte','—'],['Perse','—'],['ROI','—']].map(([label,value])=><div key={label} className="rounded-xl bg-slate-950 p-3"><p className="text-xs text-slate-500">{label}</p><p className="mt-1 text-lg font-semibold text-slate-300">{value}</p></div>)}</div></div>
    </section>
    <p className="text-xs leading-5 text-slate-600">Fonte quote: aggregatore esterno con filtro esplicito Sisal e paese Italia. L'età indica quando l'aggregatore ha letto il prezzo, non un timestamp nativo Sisal né la garanzia che la quota sia ancora eseguibile. Se il flag Italia manca, il record viene escluso. La licenza Free è per analisi personale interna: non redistribuire prezzi o segnali a terzi. Le scommesse comportano rischio di perdita.</p>
  </div>;
};
export default TodaysBestBets;
