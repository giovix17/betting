import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { getCalendar, getSisalOddsBoard, getStandings } from '../services/api';

type MatchItem = {
  id: number;
  competition?: string;
  competition_code?: string;
  kickoff?: string;
  home_team: string;
  away_team: string;
  status?: string;
  home_score?: number | null;
  away_score?: number | null;
  matchday?: number | null;
};
type OddsItem = {
  event_id?: string;
  event?: string;
  home_team?: string;
  away_team?: string;
  commence_time?: string;
  league?: string;
  market?: string;
  selection: string;
  odds: number;
  bookmaker?: string;
  last_update?: string;
  age_seconds?: number | null;
  is_stale?: boolean;
  playable_it?: boolean;
  bookmaker_country?: string;
  scope?: string;
  period?: string;
  line?: number | null;
};
type OutcomeQuote = { odds: number; bookmaker: string; updated?: string; age?: number | null };
type MatchQuotes = Record<'HOME' | 'DRAW' | 'AWAY', OutcomeQuote | null>;

const ITALY_TZ = 'Europe/Rome';
const formatDay = (value?: string) => value
  ? new Intl.DateTimeFormat('it-IT', { weekday: 'long', day: '2-digit', month: 'long', timeZone: ITALY_TZ }).format(new Date(value))
  : 'Data non disponibile';
const formatKickoff = (value?: string) => value
  ? new Intl.DateTimeFormat('it-IT', { hour: '2-digit', minute: '2-digit', timeZone: ITALY_TZ }).format(new Date(value))
  : 'Orario n/d';
const formatUpdated = (value?: string) => value
  ? new Intl.DateTimeFormat('it-IT', { hour: '2-digit', minute: '2-digit', timeZone: ITALY_TZ }).format(new Date(value))
  : 'Aggiornamento n/d';
const normalizeTeam = (value?: string) => (value ?? '')
  .normalize('NFD')
  .replace(/[\u0300-\u036f]/g, '')
  .toLowerCase()
  .replace(/^(fc|ac|as|afc|ssc|us)\s+/, '')
  .replace(/\b(fc|cf|sc|calcio|club)\b/g, '')
  .replace(/[^a-z0-9]/g, '');
const topFiveLeagueCode = (value?: string) => {
  const key = (value ?? '').normalize('NFD').replace(/[\\u0300-\\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]/g, '');
  const aliases: Record<string, string> = {
    sa: 'SA', seriea: 'SA', italyseriea: 'SA', italianseriea: 'SA', serieaitaly: 'SA', itseriea: 'SA', ita1: 'SA',
    pl: 'PL', epl: 'PL', premierleague: 'PL', englandpremierleague: 'PL', englishpremierleague: 'PL', premierleagueengland: 'PL', engpremierleague: 'PL', eng1: 'PL',
    bl1: 'BL1', bundesliga: 'BL1', germanybundesliga: 'BL1', bundesligagermany: 'BL1', gerbundesliga: 'BL1', ger1: 'BL1',
    pd: 'PD', laliga: 'PD', spainlaliga: 'PD', laligaspain: 'PD', esplaliga: 'PD', esp1: 'PD', primeradivision: 'PD', primeradivisionspain: 'PD',
    fl1: 'FL1', ligue1: 'FL1', franceligue1: 'FL1', ligue1france: 'FL1', fraligue1: 'FL1', fra1: 'FL1',
  };
  return aliases[key] ?? null;
};

const outcomeKey = (value: string): 'HOME' | 'DRAW' | 'AWAY' | null => {
  const key = value.trim().toUpperCase();
  if (['HOME', '1'].includes(key)) return 'HOME';
  if (['DRAW', 'X'].includes(key)) return 'DRAW';
  if (['AWAY', '2'].includes(key)) return 'AWAY';
  return null;
};
const statusLabel = (status?: string) => {
  const key = (status ?? '').toUpperCase();
  if (['FINISHED', 'AWARDED'].includes(key)) return 'Terminata';
  if (['IN_PLAY', 'PAUSED', 'LIVE'].includes(key)) return 'In corso';
  if (['POSTPONED', 'SUSPENDED'].includes(key)) return 'Rinviata / sospesa';
  if (['CANCELLED'].includes(key)) return 'Annullata';
  return 'Programmata';
};

function findQuotes(match: MatchItem, odds: OddsItem[]): MatchQuotes {
  const result: MatchQuotes = { HOME: null, DRAW: null, AWAY: null };
  const home = normalizeTeam(match.home_team);
  const away = normalizeTeam(match.away_team);
  const kickoff = match.kickoff ? new Date(match.kickoff).getTime() : null;
  if (kickoff === null || !Number.isFinite(kickoff)) return result;

  for (const item of odds) {
    if (!item.event_id || !item.home_team || !item.away_team || !item.commence_time) continue;
    if (String(item.bookmaker ?? '').toLowerCase() !== 'sisal') continue;
    if (item.playable_it !== true || (item.bookmaker_country && !['IT', 'ITALY'].includes(item.bookmaker_country.toUpperCase()))) continue;
    if (String(item.market ?? '').toLowerCase() !== '1x2') continue;
    if ((item.scope && item.scope !== 'match') || (item.period && item.period !== 'full_time') || item.line != null) continue;
    if (item.is_stale !== false) continue;
    if (normalizeTeam(item.home_team) !== home || normalizeTeam(item.away_team) !== away) continue;
    const matchLeague = match.competition_code || topFiveLeagueCode(match.competition);
    const oddsLeague = topFiveLeagueCode(item.league);
    if (!matchLeague || !oddsLeague || matchLeague !== oddsLeague) continue;

    const quoteTime = new Date(item.commence_time).getTime();
    if (!Number.isFinite(quoteTime) || Math.abs(quoteTime - kickoff) > 15 * 60 * 1000) continue;
    const age = item.age_seconds != null && Number.isFinite(Number(item.age_seconds))
      ? Number(item.age_seconds)
      : item.last_update ? (Date.now() - new Date(item.last_update).getTime()) / 1000 : Infinity;
    if (!Number.isFinite(age) || age < 0 || age > 900) continue;

    const selection = outcomeKey(item.selection);
    const price = Number(item.odds);
    if (!selection || !Number.isFinite(price) || price <= 1) continue;
    const previous = result[selection];
    if (!previous || price > previous.odds) {
      result[selection] = {
        odds: price,
        bookmaker: 'Sisal',
        updated: item.last_update,
        age,
      };
    }
  }
  return result;
}

const QuoteCell = ({ label, quote }: { label: string; quote: OutcomeQuote | null }) => (
  <div className="rounded-xl border border-slate-800 bg-slate-950/70 px-3 py-3">
    <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">{label}</div>
    {quote ? <>
      <div className="mt-1 text-xl font-bold tabular-nums text-emerald-300">{quote.odds.toFixed(2)}</div>
      <div className="mt-1 truncate text-[11px] text-slate-400">{quote.bookmaker}</div>{quote.age != null && <div className="mt-1 text-[10px] text-slate-500">Aggiornata {Math.max(0, Math.floor(quote.age / 60))} min fa</div>}
    </> : <>
      <div className="mt-1 text-lg font-semibold text-slate-600">—</div>
      <div className="mt-1 text-[11px] text-slate-600">Non disponibile</div>
    </>}
  </div>
);

const exportMatchesCsv = (matches: MatchItem[], odds: OddsItem[]) => {
  const columns = ['data_ora_italiana', 'competizione', 'squadra_casa', 'squadra_trasferta', 'stato', 'quota_1', 'bookmaker_1', 'quota_x', 'bookmaker_x', 'quota_2', 'bookmaker_2'];
  const escapeCsv = (value: unknown) => {
    const raw = String(value ?? '');
    const safe = ['=', '+', '-', '@', '\t', '\r'].includes(raw.charAt(0)) ? "'" + raw : raw;
    return `"${safe.replace(/"/g, '""')}"`;
  };
  const rows = matches.map(match => {
    const quotes = findQuotes(match, odds);
    return [
      match.kickoff ? new Date(match.kickoff).toLocaleString('it-IT', { timeZone: ITALY_TZ }) : '',
      match.competition ?? '', match.home_team, match.away_team, statusLabel(match.status),
      quotes.HOME?.odds ?? '', quotes.HOME?.bookmaker ?? '',
      quotes.DRAW?.odds ?? '', quotes.DRAW?.bookmaker ?? '',
      quotes.AWAY?.odds ?? '', quotes.AWAY?.bookmaker ?? '',
    ].map(escapeCsv).join(';');
  });
  const csv = '\uFEFF' + [columns.map(escapeCsv).join(';'), ...rows].join('\r\n');
  const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8;' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = `betting-matches-${new Date().toISOString().slice(0, 10)}.csv`;
  document.body.appendChild(link); link.click(); link.remove(); window.setTimeout(() => URL.revokeObjectURL(url), 1000);
};

const Matches = () => {
  const [matches, setMatches] = useState<MatchItem[]>([]);
  const [odds, setOdds] = useState<OddsItem[]>([]);
  const [days, setDays] = useState(7);
  const [search, setSearch] = useState('');
  const [competition, setCompetition] = useState('ALL');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [quoteFilter, setQuoteFilter] = useState('ALL');
  const [favoriteOnly, setFavoriteOnly] = useState(false);
  const [favoriteIds, setFavoriteIds] = useState<number[]>(() => { try { return JSON.parse(window.localStorage.getItem('betting_favorite_matches') || '[]'); } catch { return []; } });
  const [loadingMatches, setLoadingMatches] = useState(false);
  const [loadingOdds, setLoadingOdds] = useState(false);
  const [calendarError, setCalendarError] = useState('');
  const [oddsError, setOddsError] = useState('');
  const [calendarMeta, setCalendarMeta] = useState<{ date_from?: string; date_to?: string; source?: string; coverage_note?: string; diagnostics?: any }>({});
  const [lastRefresh, setLastRefresh] = useState('');
  const [standingsCode, setStandingsCode] = useState('');
  const [standings, setStandings] = useState<any>(null);
  const [standingsLoading, setStandingsLoading] = useState(false);
  const [standingsError, setStandingsError] = useState('');

  const loadCalendar = useCallback(async () => {
    setLoadingMatches(true);
    setCalendarError('');
    try {
      const response = await getCalendar(days);
      const items = (response.data.items ?? []) as MatchItem[];
      setMatches(items);
      setCalendarMeta(response.data);
    } catch (error: any) {
      setMatches([]);
      setCalendarError(error?.response?.data?.detail ?? error?.message ?? 'Calendario non raggiungibile.');
    } finally {
      setLoadingMatches(false);
      setLastRefresh(new Date().toLocaleTimeString('it-IT'));
    }
  }, [days]);

  const loadOdds = useCallback(async () => {
    setLoadingOdds(true);
    setOddsError('');
    try {
      const response = await getSisalOddsBoard(undefined, '1x2', 5000);
      setOdds((response.data.items ?? []) as OddsItem[]);
      if (response.data.mock) setOddsError('Feed sintetico: non usare queste quote.');
    } catch (error: any) {
      setOdds([]);
      setOddsError(error?.response?.data?.detail ?? error?.message ?? 'Feed quote non raggiungibile.');
    } finally {
      setLoadingOdds(false);
    }
  }, []);

  useEffect(() => { try { window.localStorage.setItem('betting_favorite_matches', JSON.stringify(favoriteIds)); } catch { /* Favorites remain usable for the current session when storage is unavailable. */ } }, [favoriteIds]);
  const toggleFavorite = (id: number) => setFavoriteIds(current => current.includes(id) ? current.filter(value => value !== id) : [...current, id]);

  useEffect(() => { void loadCalendar(); }, [loadCalendar]);
  useEffect(() => { void loadOdds(); }, [loadOdds]);

  const competitions = useMemo(
    () => Array.from(new Set(matches.map(item => item.competition).filter(Boolean) as string[])).sort(),
    [matches],
  );
  const competitionEntries = useMemo(() => {
    const byCode = new Map<string, string>();
    matches.forEach(item => {
      if (item.competition_code) byCode.set(item.competition_code, item.competition ?? item.competition_code);
    });
    return Array.from(byCode, ([code, name]) => ({ code, name })).sort((a, b) => a.name.localeCompare(b.name));
  }, [matches]);
  useEffect(() => {
    if (!standingsCode && competitionEntries.length) setStandingsCode(competitionEntries[0].code);
  }, [competitionEntries, standingsCode]);
  const loadStandings = async () => {
    if (!standingsCode) return;
    setStandingsLoading(true);
    setStandingsError('');
    try {
      const response = await getStandings(standingsCode);
      setStandings(response.data);
    } catch (error: any) {
      setStandings(null);
      setStandingsError(error?.response?.data?.detail ?? error?.message ?? 'Classifica non disponibile.');
    } finally {
      setStandingsLoading(false);
    }
  };
  const visibleMatches = useMemo(() => matches
    .filter(match => competition === 'ALL' || match.competition === competition)
    .filter(match => !search || `${match.home_team} ${match.away_team} ${match.competition ?? ''}`.toLowerCase().includes(search.toLowerCase()))
    .filter(match => {
      const status = (match.status ?? '').toUpperCase();
      if (statusFilter === 'UPCOMING') return !['FINISHED', 'AWARDED', 'IN_PLAY', 'PAUSED', 'LIVE', 'POSTPONED', 'SUSPENDED', 'CANCELLED'].includes(status);
      if (statusFilter === 'LIVE') return ['IN_PLAY', 'PAUSED', 'LIVE'].includes(status);
      if (statusFilter === 'FINISHED') return ['FINISHED', 'AWARDED'].includes(status);
      if (statusFilter === 'POSTPONED') return ['POSTPONED', 'SUSPENDED', 'CANCELLED'].includes(status);
      return true;
    })
    .filter(match => {
      const q = findQuotes(match, odds);
      const hasQuotes = Boolean(q.HOME || q.DRAW || q.AWAY);
      const hasCompleteMarket = Boolean(q.HOME && q.DRAW && q.AWAY);
      if (quoteFilter === 'WITH_QUOTES') return hasQuotes;
      if (quoteFilter === 'COMPLETE_1X2') return hasCompleteMarket;
      if (quoteFilter === 'WITHOUT_QUOTES') return !hasQuotes;
      return true;
    })
    .filter(match => !favoriteOnly || favoriteIds.includes(match.id))
    .sort((a, b) => (a.kickoff ?? '').localeCompare(b.kickoff ?? '')),
  [matches, competition, search, statusFilter, quoteFilter, odds, favoriteOnly, favoriteIds]);
  const matchedQuoteEvents = useMemo(() => {
    let count = 0;
    for (const match of visibleMatches) {
      const q = findQuotes(match, odds);
      if (q.HOME || q.DRAW || q.AWAY) count += 1;
    }
    return count;
  }, [visibleMatches, odds]);
  const freshOdds = odds.filter(item => item.bookmaker?.toLowerCase() === 'sisal' && item.playable_it === true && item.is_stale === false && item.age_seconds != null && Number.isFinite(Number(item.age_seconds)) && Number(item.age_seconds) <= 900).length;
  const staleOdds = odds.length - freshOdds;

  return <div className="space-y-6">
    <section className="flex flex-col gap-4 xl:flex-row xl:items-end xl:justify-between">
      <div>
        <p className="text-xs font-semibold uppercase tracking-[0.2em] text-cyan-400">Live football workspace</p>
        <h1 className="mt-2 text-3xl font-bold tracking-tight text-white">Centro Partite</h1>
        <p className="mt-2 max-w-3xl text-sm text-slate-400">Calendario ordinato, orari italiani e migliori quote osservate per ogni incontro. Nessun dato viene inventato.</p>
      </div>
      <div className="flex flex-wrap gap-2">
        <button className="rounded-lg border border-slate-700 px-4 py-2 text-sm text-slate-200 hover:bg-slate-800" onClick={() => void loadCalendar()} disabled={loadingMatches}>{loadingMatches ? 'Carico calendario…' : 'Aggiorna partite'}</button>
        <button className="rounded-lg bg-cyan-600 px-4 py-2 text-sm font-semibold text-white hover:bg-cyan-500" onClick={() => void loadOdds()} disabled={loadingOdds}>{loadingOdds ? 'Carico quote…' : 'Aggiorna quote'}</button>
        <button className="rounded-lg border border-slate-700 px-4 py-2 text-sm font-medium text-slate-200 hover:bg-slate-800 disabled:opacity-40" onClick={() => exportMatchesCsv(visibleMatches, odds)} disabled={!visibleMatches.length} title="Esporta le partite attualmente filtrate con le quote abbinate">Esporta CSV</button>
        <button className={`rounded-lg border px-4 py-2 text-sm font-medium transition ${favoriteOnly ? 'border-amber-500/60 bg-amber-500/10 text-amber-200' : 'border-slate-700 text-slate-300 hover:bg-slate-800'}`} onClick={() => setFavoriteOnly(value => !value)} aria-pressed={favoriteOnly}>★ {favoriteOnly ? 'Mostra tutte' : `Preferiti (${favoriteIds.length})`}</button>
      </div>
    </section>

    <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-4"><div className="text-xs text-slate-500">Partite nel periodo</div><div className="mt-2 text-3xl font-bold tabular-nums">{matches.length}</div><div className="mt-1 text-xs text-slate-500">{calendarMeta.date_from ?? '—'} → {calendarMeta.date_to ?? '—'}</div></div>
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-4"><div className="text-xs text-slate-500">Incontri con quote abbinate</div><div className="mt-2 text-3xl font-bold tabular-nums">{matchedQuoteEvents}</div><div className="mt-1 text-xs text-slate-500">Sisal · squadre + orario entro 15 min</div></div>
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-4"><div className="text-xs text-slate-500">Quote ricevute</div><div className="mt-2 text-3xl font-bold tabular-nums">{odds.length}</div><div className="mt-1 text-xs text-slate-500">{freshOdds} recenti · {staleOdds} obsolete / non verificate</div></div>
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-4"><div className="text-xs text-slate-500">Ultimo aggiornamento</div><div className="mt-2 text-2xl font-bold tabular-nums">{lastRefresh || '—'}</div><div className="mt-1 text-xs text-slate-500">Ora locale del browser</div></div>
    </section>

    {(calendarError || oddsError) && <div role="alert" className="space-y-1 rounded-xl border border-amber-800/70 bg-amber-950/30 p-4 text-sm text-amber-200">{calendarError && <p><strong>Calendario:</strong> {calendarError}</p>}{oddsError && <p><strong>Quote:</strong> {oddsError}</p>}</div>}

    <section className="rounded-2xl border border-slate-800 bg-slate-900/50 p-4 sm:p-5">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
        <div><h2 className="text-lg font-semibold text-white">Programma delle partite</h2><p className="mt-1 text-xs text-slate-500">Fuso orario: Europe/Rome · ordinamento per calcio d'inizio</p></div>
        <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-5">
          <label className="text-xs text-slate-400">Orizzonte<select className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white" value={days} onChange={event => setDays(Number(event.target.value))}><option value={3}>Prossimi 3 giorni</option><option value={7}>Prossimi 7 giorni</option><option value={14}>Prossimi 14 giorni</option></select></label>
          <label className="text-xs text-slate-400">Competizione<select className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white" value={competition} onChange={event => setCompetition(event.target.value)}><option value="ALL">Tutte</option>{competitions.map(value => <option key={value} value={value}>{value}</option>)}</select></label>
          <label className="text-xs text-slate-400">Cerca squadra<input className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white placeholder:text-slate-600" value={search} onChange={event => setSearch(event.target.value)} placeholder="Es. Inter, Roma…" /></label>
          <label className="text-xs text-slate-400">Stato partita<select className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white" value={statusFilter} onChange={event => setStatusFilter(event.target.value)}><option value="ALL">Tutti gli stati</option><option value="UPCOMING">Programmate</option><option value="LIVE">In corso</option><option value="FINISHED">Terminate</option><option value="POSTPONED">Rinviate / annullate</option></select></label>
          <label className="text-xs text-slate-400">Copertura quote<select className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white" value={quoteFilter} onChange={event => setQuoteFilter(event.target.value)}><option value="ALL">Tutte le partite</option><option value="WITH_QUOTES">Con almeno una quota</option><option value="COMPLETE_1X2">Mercato 1X2 completo</option><option value="WITHOUT_QUOTES">Senza quote abbinate</option></select></label>
        </div>
      </div>

      <div className="mt-4 space-y-3">
        {loadingMatches && !matches.length && <div className="rounded-xl border border-slate-800 p-8 text-center text-sm text-slate-400">Caricamento calendario reale…</div>}
        {!loadingMatches && !calendarError && !visibleMatches.length && <div className="rounded-xl border border-dashed border-slate-700 p-8 text-center"><div className="text-base font-semibold text-white">Nessuna partita trovata nel periodo</div><p className="mt-2 text-sm text-slate-400">La fonte gratuita potrebbe non coprire tutte le competizioni o non avere ancora il calendario aggiornato. Prova ad ampliare il periodo o controlla la copertura della chiave.</p>{calendarMeta.diagnostics && <p className="mt-3 text-xs text-slate-500">Richiesti {calendarMeta.diagnostics.competitions_requested?.join(', ')} · ricevuti {calendarMeta.diagnostics.upstream_match_count ?? 0} · validi {calendarMeta.diagnostics.normalized_match_count ?? 0}</p>}</div>}
        {visibleMatches.map(match => {
          const quotes = findQuotes(match, odds);
          const kickoff = match.kickoff ? new Date(match.kickoff) : null;
          return <article key={match.id} className="rounded-2xl border border-slate-800 bg-[#0b1220] p-4 sm:p-5">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
              <div className="flex flex-wrap items-center gap-2"><span className="rounded-md bg-slate-800 px-2 py-1 text-xs font-medium text-slate-300">{match.competition ?? 'Competizione n/d'}</span>{match.matchday ? <span className="text-xs text-slate-500">Giornata {match.matchday}</span> : null}<span className="text-xs text-slate-500">{statusLabel(match.status)}</span></div>
              <div className="text-right"><div className="text-sm font-bold text-cyan-300">{formatKickoff(match.kickoff)}</div><div className="text-xs capitalize text-slate-500">{formatDay(match.kickoff)}</div></div>
              <button onClick={() => toggleFavorite(match.id)} aria-label={favoriteIds.includes(match.id) ? 'Rimuovi dai preferiti' : 'Aggiungi ai preferiti'} aria-pressed={favoriteIds.includes(match.id)} className={`rounded-lg border px-2.5 py-2 text-xs transition ${favoriteIds.includes(match.id) ? 'border-amber-500/50 bg-amber-500/10 text-amber-200' : 'border-slate-700 text-slate-500 hover:text-amber-200'}`}>{favoriteIds.includes(match.id) ? '★ Salvata' : '☆ Salva'}</button>
            </div>
            <div className="grid items-center gap-3 py-4 md:grid-cols-[1fr_auto_1fr]">
              <div className="text-lg font-semibold text-white md:text-right">{match.home_team}</div>
              <div className="text-center text-xs font-semibold uppercase tracking-widest text-slate-600">{match.status?.toLowerCase() === 'finished' && match.home_score != null ? <span className="text-xl tabular-nums text-white">{match.home_score} – {match.away_score ?? '—'}</span> : 'VS'}</div>
              <div className="text-lg font-semibold text-white">{match.away_team}</div>
            </div>
            <div className="mb-2 flex items-center justify-between gap-2"><h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">Quote Sisal 1X2 osservate</h3><span className="text-[11px] text-slate-600">Solo quote Sisal, giocabili in Italia e aggiornate · {quotes.HOME || quotes.DRAW || quotes.AWAY ? 'prezzi verificati dal feed' : 'nessun prezzo abbinato'}</span></div>
            <div className="grid grid-cols-3 gap-2"><QuoteCell label="1 · Casa" quote={quotes.HOME}/><QuoteCell label="X · Pareggio" quote={quotes.DRAW}/><QuoteCell label="2 · Trasferta" quote={quotes.AWAY}/></div>
            <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500"><span>Fonte calendario: football-data.org</span><span>{quotes.HOME || quotes.DRAW || quotes.AWAY ? 'Fonte quote: aggregatore ODSS · Sisal' : 'Quote non disponibili o non abbinabili con certezza'}</span></div>
          </article>;
        })}
      </div>
    </section>

    <section className="rounded-2xl border border-slate-800 bg-slate-900/50 p-4 sm:p-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div><h2 className="text-lg font-semibold text-white">Classifiche e forma recente</h2><p className="mt-1 text-xs text-slate-500">Dati ufficiali della competizione dal piano gratuito football-data.org. Caricamento su richiesta, cache locale di sei ore.</p></div>
        <div className="flex flex-wrap gap-2">
          <select aria-label="Competizione classifica" className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white" value={standingsCode} onChange={event => { setStandingsCode(event.target.value); setStandings(null); }}><option value="">Seleziona competizione</option>{competitionEntries.map(item => <option key={item.code} value={item.code}>{item.name}</option>)}</select>
          <button onClick={() => void loadStandings()} disabled={!standingsCode || standingsLoading} className="rounded-lg bg-slate-700 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-600 disabled:opacity-50">{standingsLoading ? 'Caricamento…' : 'Carica classifica'}</button>
        </div>
      </div>
      {standingsError && <p role="alert" className="mt-3 rounded-lg bg-amber-950/30 p-3 text-sm text-amber-200">{standingsError}</p>}
      {standings && <div className="mt-4 overflow-x-auto">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2"><strong className="text-sm text-white">{standings.competition}</strong><span className="text-xs text-slate-500">{standings.cache_hit ? 'Cache · ' : ''}Aggiornata {standings.fetched_at ? new Date(standings.fetched_at).toLocaleString('it-IT') : 'n/d'}</span></div>
        <table className="w-full min-w-[720px] text-left text-xs">
          <thead className="border-b border-slate-700 text-slate-500"><tr><th className="px-2 py-2">#</th><th className="px-2 py-2">Squadra</th><th className="px-2 py-2">PG</th><th className="px-2 py-2">V</th><th className="px-2 py-2">N</th><th className="px-2 py-2">P</th><th className="px-2 py-2">GF-GS</th><th className="px-2 py-2">DR</th><th className="px-2 py-2">PT</th><th className="px-2 py-2">Forma</th></tr></thead>
          <tbody>{(standings.table ?? []).map((row: any) => <tr key={row.position + '-' + row.team} className="border-b border-slate-800/70 last:border-0"><td className="px-2 py-2 tabular-nums text-slate-400">{row.position ?? '—'}</td><td className="px-2 py-2 font-medium text-slate-200">{row.team ?? '—'}</td><td className="px-2 py-2 tabular-nums">{row.played ?? '—'}</td><td className="px-2 py-2 tabular-nums">{row.won ?? '—'}</td><td className="px-2 py-2 tabular-nums">{row.drawn ?? '—'}</td><td className="px-2 py-2 tabular-nums">{row.lost ?? '—'}</td><td className="px-2 py-2 tabular-nums">{row.goals_for ?? '—'}-{row.goals_against ?? '—'}</td><td className="px-2 py-2 tabular-nums">{row.goal_difference ?? '—'}</td><td className="px-2 py-2 font-bold tabular-nums text-white">{row.points ?? '—'}</td><td className="px-2 py-2 font-mono text-cyan-300">{row.form ?? 'n/d'}</td></tr>)}</tbody>
        </table>
      </div>}
      {!standings && !standingsError && <p className="mt-3 text-sm text-slate-500">Seleziona una competizione e carica la classifica. La richiesta non parte automaticamente e non consuma chiamate ad ogni apertura del Match Center.</p>}
    </section>

    <section className="rounded-2xl border border-slate-800 bg-slate-900/40 p-4 sm:p-5">
      <h2 className="font-semibold text-white">Copertura informativa: cosa sappiamo davvero</h2>
      <div className="mt-3 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <div className="rounded-xl bg-slate-950/70 p-3"><div className="text-xs text-emerald-300">Disponibile</div><div className="mt-1 text-sm font-medium">Calendario, orario, competizione e risultati</div><p className="mt-1 text-xs text-slate-500">football-data.org · piano gratuito, dati talvolta ritardati.</p></div>
        <div className="rounded-xl bg-slate-950/70 p-3"><div className="text-xs text-emerald-300">Se il feed restituisce dati</div><div className="mt-1 text-sm font-medium">Quote 1X2 e bookmaker</div><p className="mt-1 text-xs text-slate-500">ODSS è un aggregatore indipendente, non API ufficiale Sisal.</p></div>
        <div className="rounded-xl bg-slate-950/70 p-3"><div className="text-xs text-amber-300">Non coperto dalla fonte attuale</div><div className="mt-1 text-sm font-medium">Formazioni, indisponibili e xG</div><p className="mt-1 text-xs text-slate-500">Non verranno mostrati valori inventati o ricostruiti.</p></div>
        <div className="rounded-xl bg-slate-950/70 p-3"><div className="text-xs text-amber-300">Da integrare</div><div className="mt-1 text-sm font-medium">Forma recente e statistiche squadra</div><p className="mt-1 text-xs text-slate-500">Richiede endpoint aggiuntivi o dataset pubblici con licenza compatibile.</p></div>
      </div>
    </section>
  </div>;
};

export default Matches;
