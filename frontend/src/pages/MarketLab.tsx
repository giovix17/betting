import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { getOddsAnalytics, getSisalOddsBoard } from '../services/api';

type Selection = {
  best_odds: number;
  best_bookmaker: string;
  mean_fair_probability: number;
  minimum_odds: number;
  maximum_odds: number;
  bookmakers_compared: number;
};
type MarketRow = {
  event_id: string;
  event: string;
  league?: string | null;
  market: string;
  line?: number | null;
  complete_bookmakers: number;
  average_overround: number;
  minimum_overround: number;
  maximum_overround: number;
  selections: { HOME: Selection; DRAW: Selection; AWAY: Selection };
};
type Analytics = {
  window_hours?: number;
  generated_at?: string;
  latest_observation_at?: string | null;
  quotes_observed?: number;
  events_observed?: number;
  bookmakers_observed?: number;
  stale_quotes?: number;
  fresh_quotes?: number;
  complete_1x2_markets?: number;
  markets?: MarketRow[];
  methodology?: string;
  demo?: boolean;
};

const percent = (value: number) => (value * 100).toLocaleString('it-IT', { maximumFractionDigits: 2 }) + '%';
const dateTime = (value?: string | null) => value ? new Date(value).toLocaleString('it-IT', { dateStyle: 'medium', timeStyle: 'short' }) : 'n/d';

const MarketLab = () => {
  const [data, setData] = useState<Analytics>({});
  const [hours, setHours] = useState(24);
  const [query, setQuery] = useState('');
  const [league, setLeague] = useState('ALL');
  const [minBooks, setMinBooks] = useState(1);
  const [sort, setSort] = useState('overround');
  const [loading, setLoading] = useState(false);
  const [acquiring, setAcquiring] = useState(false);
  const [acquisition, setAcquisition] = useState<{ returned?: number; saved?: number; cacheHit?: boolean; source?: string } | null>(null);
  const [error, setError] = useState('');
  const [lastRefresh, setLastRefresh] = useState('');

  const refresh = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const response = await getOddsAnalytics(hours);
      setData(response.data);
      setLastRefresh(new Date().toLocaleTimeString('it-IT'));
    } catch (err: any) {
      setError(err?.response?.data?.detail ?? 'Analisi quote non disponibile. Verifica backend, autenticazione e snapshot salvati.');
      setData({});
    } finally {
      setLoading(false);
    }
  }, [hours]);

  const acquireLiveOdds = async () => {
    setAcquiring(true);
    setError('');
    setAcquisition(null);
    try {
      const feed = await getSisalOddsBoard(undefined, '1x2', 1000);
      const payload = feed.data ?? {};
      setAcquisition({
        returned: Number(payload.returned ?? payload.items?.length ?? 0),
        saved: Number(payload.snapshots_saved ?? 0),
        cacheHit: Boolean(payload.cache_hit),
        source: payload.source,
      });
      const analytics = await getOddsAnalytics(hours);
      setData(analytics.data);
      setLastRefresh(new Date().toLocaleTimeString('it-IT'));
      if (!(payload.items ?? []).length) {
        setError('Il feed ha risposto, ma non ha restituito quote 1X2 utilizzabili per l’operatore configurato. Verifica copertura, competizioni e mercato sul provider.');
      }
    } catch (err: any) {
      setError(err?.response?.data?.detail ?? 'Acquisizione quote non riuscita. Controlla autenticazione, chiave e disponibilità del provider.');
    } finally {
      setAcquiring(false);
    }
  };

  useEffect(() => { void refresh(); }, [refresh]);

  const leagues = useMemo(
    () => Array.from(new Set((data.markets ?? []).map(row => row.league).filter(Boolean) as string[])).sort(),
    [data.markets],
  );
  const visible = useMemo(() => (data.markets ?? []).filter(row => {
    const searchable = `${row.event} ${row.league ?? ''} ${row.event_id}`.toLowerCase();
    return searchable.includes(query.toLowerCase())
      && (league === 'ALL' || row.league === league)
      && row.complete_bookmakers >= minBooks;
  }).sort((a, b) => sort === 'books' ? b.complete_bookmakers - a.complete_bookmakers
    : sort === 'event' ? a.event.localeCompare(b.event)
    : a.average_overround - b.average_overround), [data.markets, query, league, minBooks, sort]);

  const exportCsv = () => {
    const headers = ['evento', 'competizione', 'bookmaker_completi', 'overround_medio_pct', 'esito', 'probabilita_fair_media_pct', 'quota_migliore', 'bookmaker_migliore', 'quota_minima', 'quota_massima'];
    const rows = visible.flatMap(row => (['HOME', 'DRAW', 'AWAY'] as const).map(key => {
      const selection = row.selections[key];
      return [row.event, row.league ?? '', row.complete_bookmakers, (row.average_overround * 100).toFixed(4), key, (selection.mean_fair_probability * 100).toFixed(4), selection.best_odds, selection.best_bookmaker, selection.minimum_odds, selection.maximum_odds];
    }));
    const csv = [headers, ...rows].map(line => line.map(value => {
      const raw = String(value);
      const safe = /^[=+@\t\r-]/.test(raw) ? "'" + raw : raw;
      return '"' + safe.replace(/"/g, '""') + '"';
    }).join(',')).join('\r\n');
    const blob = new Blob(['\uFEFF' + csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `market-lab-${new Date().toISOString().slice(0, 10)}.csv`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  };

  const averageMargin = visible.length
    ? visible.reduce((total, row) => total + row.average_overround, 0) / visible.length
    : null;

  return <div className="space-y-6">
    <header className="flex flex-wrap items-end justify-between gap-3">
      <div>
        <p className="eyebrow">Archivio quote · dati osservati</p>
        <h1 className="page-title">Storico prezzi e margini</h1>
        <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-400">
          Analizza le osservazioni già salvate, la freschezza dei prezzi e il margine implicito. I dati dipendono dalla copertura effettiva del feed.
        </p>
      </div>
      <div className="flex flex-wrap gap-2">
        <label className="field-label">Finestra<select className="field-input min-w-28" value={hours} onChange={event => setHours(Number(event.target.value))}>
          <option value={6}>Ultime 6 ore</option><option value={24}>Ultime 24 ore</option><option value={72}>Ultime 72 ore</option><option value={168}>Ultimi 7 giorni</option>
        </select></label>
        <button className="btn-secondary self-end" onClick={() => void refresh()} disabled={loading || acquiring}>{loading ? 'Analisi…' : 'Aggiorna analisi'}</button>
        <button className="btn-primary self-end" onClick={() => void acquireLiveOdds()} disabled={loading || acquiring}>{acquiring ? 'Acquisizione…' : 'Acquisisci quote live'}</button>
      </div>
    </header>

    {data.demo && <div role="status" className="rounded-xl border border-violet-800 bg-violet-950/40 p-3 text-sm text-violet-200"><strong>Modalità preview · dati sintetici.</strong> Quote, squadre e bookmaker sono esempi inventati per testare l'interfaccia. Non sono prezzi reali né giocabili.</div>}
    {error && <div role="alert" className="notice-warning">{error}</div>}
    {acquisition && <div role="status" className="rounded-xl border border-slate-700 bg-slate-900/70 p-3 text-xs text-slate-300">
      Feed {acquisition.source ?? 'quote'} · ricevute {acquisition.returned ?? 0} selezioni · nuovi snapshot salvati {acquisition.saved ?? 0} · {acquisition.cacheHit ? 'risposta da cache' : 'richiesta provider'}
    </div>}

    <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
      <Metric label="Osservazioni" value={(data.quotes_observed ?? 0).toLocaleString('it-IT')} detail="Snapshot nella finestra" />
      <Metric label="Eventi" value={(data.events_observed ?? 0).toLocaleString('it-IT')} detail="ID evento distinti" />
      <Metric label="Operatori osservati" value={(data.bookmakers_observed ?? 0).toLocaleString('it-IT')} detail="Presenti nello storico" />
      <Metric label="Quote stale" value={(data.stale_quotes ?? 0).toLocaleString('it-IT')} detail={data.quotes_observed ? percent((data.stale_quotes ?? 0) / data.quotes_observed) + ' delle osservazioni' : 'Nessun dato'} warning={(data.stale_quotes ?? 0) > 0} />
      <Metric label="Mercati 1X2 completi" value={(data.complete_1x2_markets ?? 0).toLocaleString('it-IT')} detail="Almeno un operatore completo" />
    </section>

    <section className="grid gap-3 lg:grid-cols-[1.3fr_0.7fr]">
      <div className="panel">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div><h2 className="section-title">Sintesi del mercato</h2><p className="mt-1 text-xs text-slate-500">Calcolo sui soli mercati 1X2 con tre esiti disponibili per lo stesso operatore.</p></div>
          <span className="pill-neutral">{visible.length} mercati visibili</span>
        </div>
        <div className="mt-4 grid gap-3 sm:grid-cols-3">
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3"><span className="text-xs text-slate-500">Quote fresche</span><strong className="mt-1 block text-xl text-emerald-300">{(data.fresh_quotes ?? 0).toLocaleString('it-IT')}</strong></div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3"><span className="text-xs text-slate-500">Margine medio visibile</span><strong className="mt-1 block text-xl">{averageMargin == null ? '—' : percent(averageMargin)}</strong></div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3"><span className="text-xs text-slate-500">Ultima osservazione</span><strong className="mt-1 block text-sm">{dateTime(data.latest_observation_at)}</strong></div>
        </div>
      </div>
      <div className="panel">
        <h2 className="section-title">Come leggere i numeri</h2>
        <ul className="mt-3 space-y-2 text-xs leading-5 text-slate-400">
          <li><strong className="text-slate-200">Overround:</strong> somma delle probabilità implicite grezze meno 100%.</li>
          <li><strong className="text-slate-200">Probabilità fair:</strong> probabilità implicite normalizzate per rimuovere proporzionalmente il margine.</li>
          <li><strong className="text-slate-200">Quota migliore:</strong> prezzo massimo tra gli operatori completi confrontati.</li>
          <li><strong className="text-slate-200">Stale:</strong> indicatore del provider, non prova autonoma che la quota sia sospesa.</li>
        </ul>
      </div>
    </section>

    <section className="panel space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div><h2 className="section-title">Confronto prezzi 1X2</h2><p className="mt-1 text-xs text-slate-500">Probabilità medie fair e miglior prezzo rilevato per esito.</p></div>
        <button className="btn-secondary" onClick={exportCsv} disabled={!visible.length}>Esporta CSV ({visible.length})</button>
      </div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <label className="field-label sm:col-span-2">Cerca evento<input className="field-input" value={query} onChange={event => setQuery(event.target.value)} placeholder="Squadra, evento o ID…" /></label>
        <label className="field-label">Competizione<select className="field-input" value={league} onChange={event => setLeague(event.target.value)}><option value="ALL">Tutte</option>{leagues.map(item => <option key={item} value={item}>{item}</option>)}</select></label>
        <label className="field-label">Minimo operatori<select className="field-input" value={minBooks} onChange={event => setMinBooks(Number(event.target.value))}><option value={1}>Almeno 1</option><option value={2}>Almeno 2</option><option value={3}>Almeno 3</option></select></label>
      </div>
      <div className="flex flex-wrap items-center gap-3 text-xs text-slate-400">
        <label className="flex items-center gap-2">Ordina<select className="field-input !w-auto" value={sort} onChange={event => setSort(event.target.value)}><option value="overround">Margine più basso</option><option value="books">Più operatori</option><option value="event">Evento A-Z</option></select></label>
        <span>Aggiornato alle {lastRefresh || '—'}</span>
      </div>
      {visible.length === 0 ? <div className="empty-state">{loading || acquiring ? 'Calcolo delle statistiche…' : (data.quotes_observed ?? 0) === 0 ? 'Nessuno snapshot salvato. Premi “Acquisisci quote live” per interrogare il feed una sola volta e costruire lo storico.' : 'Nessun mercato completo corrisponde ai filtri. Non vengono completati esiti mancanti.'}</div> : <div className="space-y-3">
        {visible.map(row => <article key={row.event_id + row.market + String(row.line)} className="rounded-xl border border-slate-800 bg-slate-950/50 p-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div><div className="font-semibold text-slate-100">{row.event}</div><div className="mt-1 text-xs text-slate-500">{row.league ?? 'Competizione n/d'} · {row.market.toUpperCase()} · {row.complete_bookmakers} operatori completi</div></div>
            <div className="text-right"><div className="text-xs text-slate-500">Overround medio</div><div className="font-mono text-lg font-semibold text-amber-200">{percent(row.average_overround)}</div><div className="text-[11px] text-slate-500">Range {percent(row.minimum_overround)} – {percent(row.maximum_overround)}</div></div>
          </div>
          <div className="mt-4 grid gap-3 md:grid-cols-3">
            {(['HOME', 'DRAW', 'AWAY'] as const).map(key => {
              const selection = row.selections[key];
              const labels = { HOME: '1 · Casa', DRAW: 'X · Pareggio', AWAY: '2 · Trasferta' };
              return <div key={key} className="rounded-lg border border-slate-800 bg-slate-900/80 p-3">
                <div className="text-xs font-medium text-slate-400">{labels[key]}</div>
                <div className="mt-1 flex items-baseline justify-between gap-2"><strong className="font-mono text-xl text-blue-200">{selection.best_odds.toFixed(2)}</strong><span className="text-xs text-slate-400">{percent(selection.mean_fair_probability)}</span></div>
                <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-slate-800"><div className="h-full rounded-full bg-blue-500" style={{ width: `${Math.max(0, Math.min(100, selection.mean_fair_probability * 100))}%` }} /></div>
                <div className="mt-2 text-xs text-slate-500">Migliore: {selection.best_bookmaker}</div>
                <div className="text-[11px] text-slate-600">Range {selection.minimum_odds.toFixed(2)}–{selection.maximum_odds.toFixed(2)} · {selection.bookmakers_compared} operatori</div>
              </div>;
            })}
          </div>
        </article>)}
      </div>}
      <p className="text-[11px] leading-5 text-slate-600">{data.methodology ?? 'Le statistiche vengono calcolate esclusivamente sulle osservazioni memorizzate. Non sono quote garantite o consigli di puntata.'}</p>
    </section>
  </div>;
};

const Metric = ({ label, value, detail, warning = false }: { label: string; value: string; detail: string; warning?: boolean }) => (
  <div className="metric-card"><span>{label}</span><strong className={warning ? 'text-amber-300' : ''}>{value}</strong><small>{detail}</small></div>
);

export default MarketLab;
