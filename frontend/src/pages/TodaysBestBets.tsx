import React, { useCallback, useMemo, useState } from 'react';
import { getSisalOddsBoard, isDemoMode } from '../services/api';

type Quote = {
  event_id?: string; event?: string; home_team?: string; away_team?: string;
  commence_time?: string; league?: string; market?: string; line?: number | null;
  selection?: string; odds?: number; bookmaker?: string; last_update?: string;
  age_seconds?: number | null; is_stale?: boolean; playable_it?: boolean;
  source?: string; fetched_at?: string;
};
type BoardResponse = { items?: Quote[]; returned?: number; fetched_at?: string; source?: string; mock?: boolean; license_notice?: string; rate_limit_remaining?: string | null };
type MarketFilter = 'ALL' | '1X2' | 'TOTALS' | 'BTTS';
type MarketRow = Quote & { fairProbability: number | null; fairOdds: number | null };

const marketType = (value: string) => {
  const v = (value || '').toLowerCase().replace(/[\s_-]+/g, '');
  if (['1x2','h2h','matchwinner','winner'].includes(v)) return '1X2';
  if (v.includes('total') || v.includes('over') || v.includes('under')) return 'TOTALS';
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

const marketLabel = (value: string) => marketType(value) === '1X2' ? '1X2' : marketType(value) === 'TOTALS' ? 'Over / Under' : marketType(value) === 'BTTS' ? 'Goal / No Goal' : value || 'Mercato';
const outcomeLabel = (value: string) => ({ HOME: '1 · Casa', DRAW: 'X · Pareggio', AWAY: '2 · Trasferta', YES: 'Sì', NO: 'No', OVER: 'Over', UNDER: 'Under' } as Record<string,string>)[normalizeSelection(value)] || value || '—';
const fmtTime = (value?: string) => value ? new Date(value).toLocaleString('it-IT', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }) : 'Orario non disponibile';
const fmtOdds = (value?: number) => typeof value === 'number' && Number.isFinite(value) ? value.toFixed(2) : '—';

function noVigProbability(group: Quote[], quote: Quote): number | null {
  const market = marketType(quote.market || '');
  const required = market === '1X2' ? ['HOME', 'DRAW', 'AWAY']
    : market === 'TOTALS' ? ['OVER', 'UNDER']
    : market === 'BTTS' ? ['YES', 'NO'] : [];
  if (!required.length || !eventKey(quote) || !quote.bookmaker) return null;

  const sameMarket = group.filter(item =>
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
  const [lastRefresh, setLastRefresh] = useState('');
  const refresh = useCallback(async () => {
    setLoading(true); setError('');
    try {
      const response = await getSisalOddsBoard(undefined, '1x2,totals,btts', 5000);
      const data = response.data as BoardResponse;
      setBoard(data);
      setLastRefresh(new Date().toLocaleTimeString('it-IT'));
    } catch (e: any) {
      setError(e?.response?.data?.detail || 'Feed quote non raggiungibile. Nessuna quota viene inventata o recuperata da fonti alternative.');
    } finally { setLoading(false); }
  }, []);
  const rows = useMemo<MarketRow[]>(() => {
    const all = (board?.items || []).filter(item =>
      item.bookmaker?.trim().toLowerCase() === 'sisal' &&
      item.playable_it === true && item.is_stale !== true &&
      (item.age_seconds ?? Infinity) <= 900 &&
      typeof item.odds === 'number' && Number.isFinite(item.odds) && item.odds > 1 &&
      Boolean(eventKey(item))
    );
    const grouped = new Map<string, Quote[]>();
    all.forEach(item => {
      const key = marketGroupKey(item);
      grouped.set(key, [...(grouped.get(key) || []), item]);
    });
    let result: MarketRow[] = all.map(item => {
      const probability = noVigProbability(grouped.get(marketGroupKey(item)) || [], item);
      return { ...item, fairProbability: probability, fairOdds: probability !== null ? 1 / probability : null };
    });
    if (filter !== 'ALL') result = result.filter(item => marketType(item.market || '') === filter);
    if (search.trim()) result = result.filter(item => [item.event, item.home_team, item.away_team, item.league].join(' ').toLowerCase().includes(search.toLowerCase()));
    result.sort((a,b) => sort === 'ODDS' ? (b.odds || 0) - (a.odds || 0) : sort === 'FRESH' ? (a.age_seconds ?? Infinity) - (b.age_seconds ?? Infinity) : new Date(a.commence_time || 0).getTime() - new Date(b.commence_time || 0).getTime());
    return result;
  }, [board, filter, search, sort]);
  const events = new Set(rows.map(item => eventKey(item))).size;
  const completeMarkets = new Set(rows.filter(item => item.fairProbability !== null).map(item => marketGroupKey(item))).size;
  const fmtPct = (value: number | null) => value === null ? 'Non calcolabile' : `${(value * 100).toFixed(1)}%`;
  return <div className="space-y-6">
    <section className="relative overflow-hidden rounded-3xl border border-slate-800 bg-gradient-to-br from-slate-900 via-[#101b31] to-slate-950 p-5 sm:p-7">
      <div className="absolute -right-16 -top-20 h-64 w-64 rounded-full bg-blue-500/10 blur-3xl" />
      <div className="relative flex flex-wrap items-end justify-between gap-4">
        <div><p className="eyebrow">Daily market intelligence · Sisal Italia</p><h1 className="page-title text-3xl sm:text-4xl">Opportunità di mercato</h1>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-400">Quote osservate dal feed, con controlli su freschezza, mercato e completezza. Un prezzo interessante non diventa automaticamente una giocata.</p>
        </div>
        <button onClick={() => void refresh()} disabled={loading || isDemoMode} className="btn-primary min-w-40">{loading ? 'Sincronizzazione…' : '↻ Sincronizza Sisal'}</button>
      </div>
      <div className="relative mt-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[
          ['Quote osservate', rows.length.toString(), 'Sisal · flag Italia · max 15 min'],
          ['Partite coperte', events.toString(), 'Eventi con almeno una quota valida'],
          ['Mercati completi', completeMarkets.toString(), 'Mercati con tutti gli esiti univoci'],
          ['Ultima lettura', lastRefresh || '—', board?.fetched_at ? fmtTime(board.fetched_at) : 'Sincronizzazione manuale']
        ].map(([label,value,detail]) => <div key={label} className="rounded-2xl border border-white/5 bg-black/20 p-4"><p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">{label}</p><p className="mt-2 text-2xl font-semibold tabular-nums text-white">{value}</p><p className="mt-1 text-[11px] text-slate-500">{detail}</p></div>)}
      </div>
    </section>
    {isDemoMode && <div className="notice-warning">Preview demo: la sezione non interroga il provider e non mostra quote sintetiche come opportunità reali.</div>}
    {error && <div role="alert" className="notice-warning">{error}</div>}
    <section className="rounded-2xl border border-amber-900/60 bg-amber-950/20 p-4 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-3"><div><p className="text-xs font-semibold uppercase tracking-wider text-amber-300">Controllo integrità · attivo</p><h2 className="mt-1 text-lg font-semibold text-white">Nessuna giocata promossa senza modello calibrato</h2></div><span className="pill-warning">SEGNALI BLOCCATI</span></div>
      <p className="mt-2 text-sm leading-6 text-slate-300">Le quote sono osservazioni del feed Sisal tramite ODSS: non confermano che il prezzo sia ancora eseguibile nel conto Sisal. La probabilità no-vig rimuove il margine quando sono presenti tutti gli esiti distinti dello stesso evento, bookmaker, mercato e linea; non è una previsione indipendente. Finché calibrazione e backtest cronologico non superano i controlli, vantaggio stimato e affidabilità del modello restano non disponibili.</p>
    </section>
    <section className="panel">
      <div className="flex flex-wrap items-center justify-between gap-3"><div><h2 className="section-title">Esplora le quote disponibili</h2><p className="mt-1 text-xs text-slate-500">Solo osservazioni Sisal con flag giocabile in Italia e aggiornate negli ultimi 15 minuti.</p></div><span className="pill-neutral">{rows.length} quote</span></div>
      <div className="mt-4 grid gap-3 md:grid-cols-[1fr_auto_auto]">
        <input className="field-input" value={search} onChange={event => setSearch(event.target.value)} placeholder="Cerca squadra, partita o competizione…" />
        <select className="field-input md:w-48" value={filter} onChange={event => setFilter(event.target.value as MarketFilter)}><option value="ALL">Tutti i mercati</option><option value="1X2">1X2</option><option value="TOTALS">Over / Under</option><option value="BTTS">Goal / No Goal</option></select>
        <select className="field-input md:w-48" value={sort} onChange={event => setSort(event.target.value as typeof sort)}><option value="KICKOFF">Ordina: orario</option><option value="ODDS">Ordina: quota</option><option value="FRESH">Ordina: freschezza</option></select>
      </div>
      <div className="mt-4 space-y-3">
        {rows.map((item,index) => <article key={`${eventKey(item)}-${item.bookmaker}-${item.market}-${normalizedLine(item)}-${normalizeSelection(item.selection)}-${index}`} className="rounded-2xl border border-slate-800 bg-slate-950/60 p-4 transition hover:border-slate-600">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="min-w-0 flex-1"><div className="flex flex-wrap items-center gap-2"><span className="text-[10px] font-semibold uppercase tracking-wider text-blue-300">{item.league || 'Competizione n/d'}</span><span className="pill-neutral">{marketLabel(item.market || '')}</span><span className="pill-neutral">Feed Sisal · osservata</span></div>
              <h3 className="mt-2 text-base font-semibold text-white">{item.event || [item.home_team,item.away_team].filter(Boolean).join(' vs ') || 'Evento non identificato'}</h3>
              <p className="mt-1 text-xs text-slate-500">{fmtTime(item.commence_time)} · {outcomeLabel(item.selection || '')}{normalizedLine(item) !== 'no-line' ? ` · Linea ${normalizedLine(item)}` : ''}</p>
            </div>
            <div className="min-w-24 text-right"><p className="text-[10px] uppercase tracking-wider text-slate-500">Quota rilevata</p><p className="mt-1 text-3xl font-bold tabular-nums text-white">{fmtOdds(item.odds)}</p></div>
          </div>
          <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
            <div className="rounded-xl bg-slate-900 p-3"><p className="text-[10px] uppercase text-slate-500">Prob. no-vig</p><p className="mt-1 text-sm font-semibold text-slate-200">{fmtPct(item.fairProbability)}</p></div>
            <div className="rounded-xl bg-slate-900 p-3"><p className="text-[10px] uppercase text-slate-500">Quota equa mercato</p><p className="mt-1 text-sm font-semibold text-slate-200">{item.fairOdds !== null ? item.fairOdds.toFixed(2) : '—'}</p></div>
            <div className="rounded-xl bg-slate-900 p-3"><p className="text-[10px] uppercase text-slate-500">Vantaggio modello</p><p className="mt-1 text-sm font-semibold text-amber-300">Non disponibile</p></div>
            <div className="rounded-xl bg-slate-900 p-3"><p className="text-[10px] uppercase text-slate-500">Affidabilità</p><p className="mt-1 text-sm font-semibold text-amber-300">Non validata</p></div>
          </div>
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-slate-800 pt-3 text-[11px] text-slate-500"><span>Ultimo aggiornamento: {fmtTime(item.last_update)} · età: {Math.round(item.age_seconds || 0)}s</span><span className="font-semibold text-amber-300">OSSERVAZIONE · non è un consiglio</span></div>
        </article>)}
        {!rows.length && <div className="empty-state"><p className="text-base font-semibold text-slate-300">Nessuna quota Sisal recente disponibile</p><p className="mt-2">Sincronizza il feed. Se non arrivano prezzi freschi e con il flag Italia, il sistema non inventa alternative.</p></div>}
      </div>
    </section>
    <section className="grid gap-4 lg:grid-cols-2">
      <div className="panel"><h2 className="section-title">Perché una quota può non essere confrontabile</h2><ul className="mt-3 space-y-2 text-sm text-slate-400"><li>• Quota assente, sospesa, non giocabile in Italia o più vecchia di 15 minuti.</li><li>• Manca almeno un esito necessario al calcolo no-vig.</li><li>• Esiti duplicati o non riconosciuti: il mercato viene escluso dal calcolo.</li><li>• Evento, bookmaker, mercato o linea non coincidono.</li><li>• Probabilità del modello non calibrata o dati statistici insufficienti.</li></ul></div>
      <div className="panel"><h2 className="section-title">Storico e rendimento</h2><p className="mt-3 text-sm leading-6 text-slate-400">Lo storico delle analisi dovrà registrare selezioni prima del calcio d'inizio, con quota, timestamp e stake immutabili. Ogni esito dovrà essere verificato. Al momento non esistono segnali calibrati da registrare: mostrare un ROI ora sarebbe fuorviante.</p><div className="mt-4 grid grid-cols-3 gap-2">{[['Vinte','—'],['Perse','—'],['ROI','—']].map(([label,value])=><div key={label} className="rounded-xl bg-slate-950 p-3"><p className="text-xs text-slate-500">{label}</p><p className="mt-1 text-lg font-semibold text-slate-300">{value}</p></div>)}</div></div>
    </section>
    <p className="text-xs leading-5 text-slate-600">Fonte quote: ODSS API, bookmaker Sisal, filtro Italia. La licenza Free è per analisi personale interna: non redistribuire prezzi o segnali a terzi. Le scommesse comportano rischio di perdita.</p>
  </div>;
};
export default TodaysBestBets;
