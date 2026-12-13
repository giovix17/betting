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
const marketType = (value: string) => {
  const v = (value || '').toLowerCase();
  if (['1x2','h2h','match_winner'].includes(v)) return '1X2';
  if (v.includes('total') || v.includes('over') || v.includes('under')) return 'TOTALS';
  if (v.includes('btts') || v.includes('both')) return 'BTTS';
  return 'OTHER';
};
const marketLabel = (value: string) => marketType(value) === '1X2' ? '1X2' : marketType(value) === 'TOTALS' ? 'Over / Under' : marketType(value) === 'BTTS' ? 'Goal / No Goal' : value || 'Mercato';
const outcomeLabel = (value: string) => ({ HOME: '1 · Casa', DRAW: 'X · Pareggio', AWAY: '2 · Trasferta', '1': '1 · Casa', X: 'X · Pareggio', '2': '2 · Trasferta', YES: 'Sì', NO: 'No', OVER: 'Over', UNDER: 'Under' } as Record<string,string>)[(value || '').toUpperCase()] || value || '—';
const fmtTime = (value?: string) => value ? new Date(value).toLocaleString('it-IT', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }) : 'Orario non disponibile';
const fmtOdds = (value?: number) => typeof value === 'number' && Number.isFinite(value) ? value.toFixed(2) : '—';

function noVigProbability(group: Quote[], quote: Quote): number | null {
  const market = marketType(quote.market || '');
  const sameLine = group.filter(item => item.line === quote.line && marketType(item.market || '') === market && (item.odds || 0) > 1);
  let required: string[] = [];
  if (market === '1X2') required = ['HOME', 'DRAW', 'AWAY'];
  else if (market === 'TOTALS') required = ['OVER', 'UNDER'];
  else if (market === 'BTTS') required = ['YES', 'NO'];
  if (!required.length) return null;
  const normalized = sameLine.map(item => ({ ...item, selection: (item.selection || '').toUpperCase() }));
  const probs = required.map(key => {
    const row = normalized.find(item => item.selection === key || (key === 'HOME' && item.selection === '1') || (key === 'DRAW' && item.selection === 'X') || (key === 'AWAY' && item.selection === '2'));
    return row?.odds && row.odds > 1 ? 1 / row.odds : null;
  });
  if (probs.some(value => value === null)) return null;
  const total = (probs as number[]).reduce((sum, value) => sum + value, 0);
  const target = normalized.find(item => item.event_id === quote.event_id && item.selection === (quote.selection || '').toUpperCase());
  if (!target || total <= 0 || !target.odds || target.odds <= 1) return null;
  return (1 / target.odds) / total;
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
  const rows = useMemo(() => {
    const all = (board?.items || []).filter(item => item.bookmaker?.toLowerCase() === 'sisal' && item.playable_it === true && item.is_stale !== true && (item.age_seconds ?? Infinity) <= 900 && (item.odds || 0) > 1);
    const grouped = new Map<string, Quote[]>();
    all.forEach(item => {
      const key = [item.event_id || item.event, item.market, item.line ?? ''].join('|');
      grouped.set(key, [...(grouped.get(key) || []), item]);
    });
    let result = all.map(item => {
      const key = [item.event_id || item.event, item.market, item.line ?? ''].join('|');
      const group = grouped.get(key) || [];
      const probability = noVigProbability(group, item);
      return { ...item, fairProbability: probability, fairOdds: probability ? 1 / probability : null };
    });
    if (filter !== 'ALL') result = result.filter(item => marketType(item.market || '') === filter);
    if (search.trim()) result = result.filter(item => [item.event, item.home_team, item.away_team, item.league].join(' ').toLowerCase().includes(search.toLowerCase()));
    result.sort((a,b) => sort === 'ODDS' ? (b.odds || 0) - (a.odds || 0) : sort === 'FRESH' ? (a.age_seconds || 0) - (b.age_seconds || 0) : new Date(a.commence_time || 0).getTime() - new Date(b.commence_time || 0).getTime());
    return result;
  }, [board, filter, search, sort]);
  const events = new Set(rows.map(item => item.event_id || item.event)).size;
  const complete = rows.filter(item => item.fairProbability !== null).length;
  const fmtPct = (value: number | null) => value === null ? 'Non calcolabile' : `${(value * 100).toFixed(1)}%`;
  return <div className="space-y-6">
    <section className="relative overflow-hidden rounded-3xl border border-slate-800 bg-gradient-to-br from-slate-900 via-[#101b31] to-slate-950 p-5 sm:p-7">
      <div className="absolute -right-16 -top-20 h-64 w-64 rounded-full bg-blue-500/10 blur-3xl" />
      <div className="relative flex flex-wrap items-end justify-between gap-4">
        <div><p className="eyebrow">Daily market intelligence · Sisal Italia</p><h1 className="page-title text-3xl sm:text-4xl">Today's Best Bets</h1>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-400">La sala operativa delle opportunità: quote reali verificabili, mercati completi, confronto no-vig e controlli di affidabilità. Un prezzo interessante non diventa automaticamente una giocata.</p>
        </div>
        <button onClick={() => void refresh()} disabled={loading || isDemoMode} className="btn-primary min-w-40">{loading ? 'Sincronizzazione…' : '↻ Sincronizza Sisal'}</button>
      </div>
      <div className="relative mt-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[
          ['Quote verificate', rows.length.toString(), 'Sisal · giocabili · max 15 min'],
          ['Partite coperte', events.toString(), 'Eventi con almeno una quota valida'],
          ['Mercati confrontabili', complete.toString(), 'Esiti completi per calcolo no-vig'],
          ['Ultima lettura', lastRefresh || '—', board?.fetched_at ? fmtTime(board.fetched_at) : 'Sincronizzazione manuale']
        ].map(([label,value,detail]) => <div key={label} className="rounded-2xl border border-white/5 bg-black/20 p-4"><p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">{label}</p><p className="mt-2 text-2xl font-semibold tabular-nums text-white">{value}</p><p className="mt-1 text-[11px] text-slate-500">{detail}</p></div>)}
      </div>
    </section>
    {isDemoMode && <div className="notice-warning">Preview demo: la sezione non interroga il provider e non mostra quote sintetiche come opportunità reali.</div>}
    {error && <div role="alert" className="notice-warning">{error}</div>}
    <section className="rounded-2xl border border-amber-900/60 bg-amber-950/20 p-4 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-3"><div><p className="text-xs font-semibold uppercase tracking-wider text-amber-300">Integrity gate · attivo</p><h2 className="mt-1 text-lg font-semibold text-white">Nessuna giocata promossa senza modello calibrato</h2></div><span className="pill-warning">BET SIGNALS LOCKED</span></div>
      <p className="mt-2 text-sm leading-6 text-slate-300">Le quote qui sotto sono osservazioni del feed Sisal tramite ODSS, non una conferma dell'eseguibilità nel conto Sisal. La probabilità no-vig rimuove il margine del bookmaker quando sono presenti tutti gli esiti dello stesso mercato; non è una previsione indipendente. Finché calibrazione e backtest cronologico non superano i controlli, vantaggio stimato e affidabilità del modello restano non disponibili.</p>
    </section>
    <section className="panel">
      <div className="flex flex-wrap items-center justify-between gap-3"><div><h2 className="section-title">Market opportunity board</h2><p className="mt-1 text-xs text-slate-500">Solo quote Sisal con flag giocabile in Italia e osservate negli ultimi 15 minuti.</p></div><span className="pill-neutral">{rows.length} righe valide</span></div>
      <div className="mt-4 grid gap-3 md:grid-cols-[1fr_auto_auto]">
        <input className="field-input" value={search} onChange={event => setSearch(event.target.value)} placeholder="Cerca squadra, partita o competizione…" />
        <select className="field-input md:w-48" value={filter} onChange={event => setFilter(event.target.value as MarketFilter)}><option value="ALL">Tutti i mercati</option><option value="1X2">1X2</option><option value="TOTALS">Over / Under</option><option value="BTTS">Goal / No Goal</option></select>
        <select className="field-input md:w-48" value={sort} onChange={event => setSort(event.target.value as typeof sort)}><option value="KICKOFF">Ordina: orario</option><option value="ODDS">Ordina: quota</option><option value="FRESH">Ordina: freschezza</option></select>
      </div>
      <div className="mt-4 space-y-3">
        {rows.map((item,index) => <article key={`${item.event_id}-${item.market}-${item.selection}-${item.line}-${index}`} className="rounded-2xl border border-slate-800 bg-slate-950/60 p-4 transition hover:border-slate-600">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="min-w-0 flex-1"><div className="flex flex-wrap items-center gap-2"><span className="text-[10px] font-semibold uppercase tracking-wider text-blue-300">{item.league || 'Competizione n/d'}</span><span className="pill-neutral">{marketLabel(item.market || '')}</span><span className="pill-success">Sisal · verificata dal feed</span></div>
              <h3 className="mt-2 text-base font-semibold text-white">{item.event || [item.home_team,item.away_team].filter(Boolean).join(' vs ') || 'Evento non identificato'}</h3>
              <p className="mt-1 text-xs text-slate-500">{fmtTime(item.commence_time)} · {outcomeLabel(item.selection || '')}{item.line !== null && item.line !== undefined ? ` · Linea ${item.line}` : ''}</p>
            </div>
            <div className="min-w-24 text-right"><p className="text-[10px] uppercase tracking-wider text-slate-500">Quota Sisal</p><p className="mt-1 text-3xl font-bold tabular-nums text-white">{fmtOdds(item.odds)}</p></div>
          </div>
          <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
            <div className="rounded-xl bg-slate-900 p-3"><p className="text-[10px] uppercase text-slate-500">Prob. no-vig</p><p className="mt-1 text-sm font-semibold text-slate-200">{fmtPct(item.fairProbability)}</p></div>
            <div className="rounded-xl bg-slate-900 p-3"><p className="text-[10px] uppercase text-slate-500">Quota equa mercato</p><p className="mt-1 text-sm font-semibold text-slate-200">{item.fairOdds ? item.fairOdds.toFixed(2) : '—'}</p></div>
            <div className="rounded-xl bg-slate-900 p-3"><p className="text-[10px] uppercase text-slate-500">Vantaggio modello</p><p className="mt-1 text-sm font-semibold text-amber-300">Non disponibile</p></div>
            <div className="rounded-xl bg-slate-900 p-3"><p className="text-[10px] uppercase text-slate-500">Affidabilità</p><p className="mt-1 text-sm font-semibold text-amber-300">Non validata</p></div>
          </div>
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-slate-800 pt-3 text-[11px] text-slate-500"><span>Ultimo aggiornamento quota: {fmtTime(item.last_update)} · età: {Math.round(item.age_seconds || 0)}s</span><span className="font-semibold text-amber-300">WATCHLIST · non è un consiglio</span></div>
        </article>)}
        {!rows.length && <div className="empty-state"><p className="text-base font-semibold text-slate-300">Nessuna quota Sisal verificata disponibile</p><p className="mt-2">Sincronizza il feed. Se non arrivano prezzi freschi e giocabili, il sistema non completa la scheda e non inventa alternative.</p></div>}
      </div>
    </section>
    <section className="grid gap-4 lg:grid-cols-2">
      <div className="panel"><h2 className="section-title">Perché una partita viene esclusa</h2><ul className="mt-3 space-y-2 text-sm text-slate-400"><li>• Quota assente, sospesa, non giocabile in Italia o più vecchia di 15 minuti.</li><li>• Mercato incompleto: manca almeno un esito necessario al calcolo no-vig.</li><li>• Evento non abbinabile con certezza a calendario e competizione.</li><li>• Probabilità del modello non calibrata o dati statistici insufficienti.</li><li>• Vantaggio che scompare applicando stress test e margine d'errore.</li></ul></div>
      <div className="panel"><h2 className="section-title">Storico e rendimento</h2><p className="mt-3 text-sm leading-6 text-slate-400">Lo storico dei consigli verrà alimentato solo da selezioni registrate prima del calcio d'inizio, con quota, timestamp e stake immutabili. Ogni esito — vincente, perdente, void o annullato — dovrà essere contabilizzato. Al momento non esistono segnali calibrati da registrare: mostrare un ROI ora sarebbe fuorviante.</p><div className="mt-4 grid grid-cols-3 gap-2">{[['Vinte','—'],['Perse','—'],['ROI','—']].map(([label,value])=><div key={label} className="rounded-xl bg-slate-950 p-3"><p className="text-xs text-slate-500">{label}</p><p className="mt-1 text-lg font-semibold text-slate-300">{value}</p></div>)}</div></div>
    </section>
    <p className="text-xs leading-5 text-slate-600">Fonte quote: ODSS API, bookmaker Sisal, filtro Italia. La licenza Free è per analisi personale interna: non redistribuire prezzi o segnali a terzi. Le scommesse comportano rischio di perdita.</p>
  </div>;
};
export default TodaysBestBets;
