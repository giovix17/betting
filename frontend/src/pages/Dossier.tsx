import React, { useEffect, useMemo, useState } from 'react';
import { getCalendar, getSisalOddsBoard, getResearchEvaluation, getPreMatchDossier } from '../services/api';

type MatchItem = { id: number; competition?: string; kickoff?: string; home_team: string; away_team: string; status?: string };
type Dossier = {
  match?: MatchItem;
  fixture?: { league?: string; season?: number; status?: string; referee?: string; venue?: string; city?: string };
  lineups?: { status?: string; note?: string; teams?: Record<string, any> };
  injuries?: { items?: any[]; count?: number };
  head_to_head?: any[];
  standings?: any[];
  team_statistics?: Record<string, any>;
  recent_form?: Record<string, any>;
  coverage?: Record<string, any>;
  source?: string;
  fetched_at?: string;
  cache_hit?: boolean;
  notice?: string;
};

const dateTime = (value?: string) => value ? new Date(value).toLocaleString('it-IT', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Europe/Rome' }) : 'Orario n/d';

function bestQuotes(items: any[], match?: MatchItem) {
  if (!match?.kickoff) return [];
  const normalizeTeam = (value?: string) => (value ?? '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/^(fc|ac|as|afc|ssc|us)\s+/, '')
    .replace(/\b(fc|cf|sc|calcio|club)\b/g, '')
    .replace(/[^a-z0-9]/g, '');
  const home = normalizeTeam(match.home_team);
  const away = normalizeTeam(match.away_team);
  const kickoff = new Date(match.kickoff).getTime();
  const selections = ['HOME', 'DRAW', 'AWAY'];
  return selections.map(selection => {
    const candidates = items.filter(item => {
      if (!item.home_team || !item.away_team || !item.commence_time || item.is_stale === true) return false;
      if (normalizeTeam(item.home_team) !== home || normalizeTeam(item.away_team) !== away) return false;
      const quoteTime = new Date(item.commence_time).getTime();
      return Number.isFinite(quoteTime) && Math.abs(quoteTime - kickoff) <= 12 * 60 * 60 * 1000
        && String(item.selection).toUpperCase() === selection && Number(item.odds) > 1;
    }).sort((a,b) => Number(b.odds)-Number(a.odds));
    return { selection, item: candidates[0] };
  });
}

function StatGrid({ title, data }: { title: string; data: any }) {
  if (!data || typeof data !== 'object') return <div className="text-sm text-slate-500">Statistiche non disponibili per questa squadra.</div>;
  const entries = Object.entries(data).filter(([key, value]) => !['team','league','country','form','fixtures','goals','biggest','clean_sheet','failed_to_score','penalty','lineups','cards'].includes(key) && (typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean')).slice(0, 18);
  const summary = [
    ['Partite', data.fixtures?.played?.total],
    ['Vittorie', data.fixtures?.wins?.total],
    ['Pareggi', data.fixtures?.draws?.total],
    ['Sconfitte', data.fixtures?.loses?.total],
    ['Gol fatti', data.goals?.for?.total?.total],
    ['Gol subiti', data.goals?.against?.total?.total],
    ['Clean sheet', data.clean_sheet?.total],
    ['Senza segnare', data.failed_to_score?.total],
    ['Forma recente', data.form],
  ].filter(([, value]) => value !== undefined && value !== null);
  return <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4"><h3 className="font-semibold text-white">{title}</h3><div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">{summary.map(([label,value]) => <div key={String(label)} className="rounded-lg bg-slate-900 p-3"><div className="text-xs text-slate-500">{label}</div><div className="mt-1 text-lg font-bold tabular-nums text-slate-100">{String(value)}</div></div>)}</div>{entries.length > 0 && <details className="mt-3"><summary className="cursor-pointer text-xs text-cyan-300">Altri indicatori grezzi</summary><div className="mt-2 grid grid-cols-2 gap-2 text-xs">{entries.map(([key,value]) => <div key={key} className="flex justify-between gap-2 border-b border-slate-800 py-1"><span className="text-slate-500">{key.replace(/_/g, ' ')}</span><span className="text-slate-300">{String(value)}</span></div>)}</div></details>}</div>;
}

function VenueSplitGrid({ title, data, venue }: { title: string; data: any; venue: 'home' | 'away' }) {
  const fixtures = data?.fixtures ?? {};
  const played = Number(fixtures.played?.[venue]);
  const wins = Number(fixtures.wins?.[venue]);
  const draws = Number(fixtures.draws?.[venue]);
  const losses = Number(fixtures.loses?.[venue]);
  const goalsFor = data?.goals?.for?.average?.[venue];
  const goalsAgainst = data?.goals?.against?.average?.[venue];
  const valid = Number.isFinite(played) && played > 0;
  const pointsPerGame = valid && Number.isFinite(wins) && Number.isFinite(draws)
    ? ((wins * 3 + draws) / played).toFixed(2) : 'n/d';
  const display = (value: any) => value === undefined || value === null || value === '' ? 'n/d' : String(value);
  return <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
    <div className="flex items-center justify-between gap-2"><h3 className="font-semibold text-white">{title}</h3><span className="text-xs text-slate-500">{venue === 'home' ? 'Solo gare in casa' : 'Solo gare in trasferta'}</span></div>
    {!valid ? <p className="mt-3 text-sm text-slate-500">Split non disponibile nella risposta del provider.</p> :
      <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3">
        {[
          ['Partite', display(played)],
          ['V · P · S', [display(wins), display(draws), display(losses)].join(' · ')],
          ['Punti / gara', pointsPerGame],
          ['Gol fatti / gara', display(goalsFor)],
          ['Gol subiti / gara', display(goalsAgainst)],
        ].map(([label, value]) => <div key={label} className="rounded-lg bg-slate-900 p-3"><div className="text-xs text-slate-500">{label}</div><div className="mt-1 text-lg font-bold tabular-nums text-slate-100">{value}</div></div>)}
      </div>}
  </div>;
}

const Dossier = () => {
  const [matches, setMatches] = useState<MatchItem[]>([]);
  const [selectedId, setSelectedId] = useState<number | ''>('');
  const [data, setData] = useState<Dossier | null>(null);
  const [quotes, setQuotes] = useState<any[]>([]);
  const [loadingMatches, setLoadingMatches] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [quoteError, setQuoteError] = useState('');
  const [research, setResearch] = useState<any>(null);
  const [matchSearch, setMatchSearch] = useState('');
  const [competitionFilter, setCompetitionFilter] = useState('ALL');

  useEffect(() => {
    Promise.allSettled([getCalendar(14), getSisalOddsBoard(undefined, '1x2', 1000)]).then(([calendar, odds]) => {
      if (calendar.status === 'fulfilled') {
        const list = (calendar.value.data.items ?? []) as MatchItem[];
        setMatches(list);
        if (list.length) setSelectedId(list[0].id);
        if (calendar.value.data?.data_mode === 'STALE_CACHE') setError(calendar.value.data.warning ?? 'Calendario locale non aggiornato dal provider.');
      } else setError((calendar.reason as any)?.response?.data?.detail ?? 'Calendario non raggiungibile.');
      if (odds.status === 'fulfilled') setQuotes(odds.value.data.items ?? []);
      else setQuoteError((odds.reason as any)?.response?.data?.detail ?? 'Feed quote non disponibile.');
    }).finally(() => setLoadingMatches(false));
  }, []);

  const competitions = useMemo(() => Array.from(new Set(matches.map(match => match.competition).filter(Boolean) as string[])).sort((a,b) => a.localeCompare(b, 'it')), [matches]);
  const filteredMatches = useMemo(() => {
    const query = matchSearch.trim().toLocaleLowerCase('it');
    return matches.filter(match => {
      const competitionOk = competitionFilter === 'ALL' || match.competition === competitionFilter;
      const text = `${match.home_team} ${match.away_team} ${match.competition ?? ''}`.toLocaleLowerCase('it');
      return competitionOk && (!query || text.includes(query));
    }).sort((a,b) => new Date(a.kickoff ?? 0).getTime() - new Date(b.kickoff ?? 0).getTime());
  }, [matches, matchSearch, competitionFilter]);
  const selected = useMemo(() => matches.find(match => match.id === selectedId), [matches, selectedId]);
  const quoteRows = useMemo(() => bestQuotes(quotes, selected), [quotes, selected]);
  const coverageItems = useMemo(() => {
    if (!data?.coverage) return [];
    const labels: Record<string, string> = {
      team_statistics: 'Statistiche stagionali',
      standings: 'Classifica',
      head_to_head: 'Scontri diretti',
      injuries: 'Indisponibili',
      lineups: 'Formazioni ufficiali',
      recent_form: 'Forma ultime 10 partite',
      xg: 'Expected goals (xG)',
    };
    return Object.entries(labels).map(([key, label]) => ({
      key, label, available: data.coverage?.[key] === true,
    }));
  }, [data]);
  const coverageCount = coverageItems.filter(item => item.available).length;
  const coveragePercent = coverageItems.length ? Math.round(coverageCount / coverageItems.length * 100) : 0;

  const loadDossier = async () => {
    if (!selectedId) return;
    setLoading(true); setError(''); setData(null); setResearch(null);
    try {
      const [dossierResult, researchResult] = await Promise.allSettled([
        getPreMatchDossier(Number(selectedId)),
        getResearchEvaluation(Number(selectedId)),
      ]);
      if (dossierResult.status === 'fulfilled') {
        setData(dossierResult.value.data);
      } else {
        const dossierError = dossierResult.reason as any;
        setError((dossierError?.response?.status === 401 ? 'Sessione scaduta o non valida. Esci e accedi nuovamente: il dossier ora usa la stessa sessione autenticata del resto dell’app.' : dossierError?.response?.status === 403 ? 'Richiesta bloccata dal controllo di sicurezza del backend. Verifica l’origine autorizzata.' : dossierError?.response?.data?.detail ?? (dossierError?.message === 'Network Error' ? 'Connessione al backend non riuscita: controlla rete, CORS e stato Render.' : dossierError?.message)) ?? 'Dossier sportivo non disponibile.');
      }
      if (researchResult.status === 'fulfilled') {
        setResearch(researchResult.value.data);
      } else {
        setResearch({ status: 'UNAVAILABLE', message: 'Modello quantitativo non disponibile: verifica che il dataset Serie A sia stato preparato nello Storico & Backtest.' });
      }
    } finally { setLoading(false); }
  };

  return <div className="space-y-5">
    <header className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
      <div><p className="eyebrow">Match intelligence · on demand</p><h1 className="page-title">Dossier prepartita</h1><p className="mt-2 max-w-3xl text-sm text-slate-400">Un'unica scheda per forma recente, statistiche stagionali, precedenti, indisponibili, formazioni pubblicate e confronto quote. I dati vengono richiesti solo quando premi il pulsante.</p></div>
      <div className="rounded-xl border border-emerald-900/60 bg-emerald-950/20 px-4 py-3 text-xs text-emerald-200">Piano gratuito · cache 6 ore · massimo 7 dossier completi al giorno · nessun polling</div>
    </header>

    <section className="panel">
      <div className="grid gap-3 md:grid-cols-[1fr_auto] md:items-end">
        <div className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="block text-sm text-slate-300">Cerca squadra o partita<input value={matchSearch} onChange={e => setMatchSearch(e.target.value)} placeholder="Es. Inter, Milan, Juventus…" className="mt-2 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-3 text-sm text-white" /></label>
            <label className="block text-sm text-slate-300">Competizione<select value={competitionFilter} onChange={e => setCompetitionFilter(e.target.value)} className="mt-2 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-3 text-sm text-white"><option value="ALL">Tutte le competizioni</option>{competitions.map(name => <option key={name} value={name}>{name}</option>)}</select></label>
          </div>
          <label className="block text-sm text-slate-300">Seleziona partita · {filteredMatches.length} risultati<select className="mt-2 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-3 text-sm text-white" value={selectedId} onChange={e => { setSelectedId(Number(e.target.value)); setData(null); setError(''); }} disabled={loadingMatches}><option value="">{loadingMatches ? 'Caricamento calendario…' : 'Seleziona una partita'}</option>{filteredMatches.map(match => <option key={match.id} value={match.id}>{dateTime(match.kickoff)} · {match.home_team} – {match.away_team} · {match.competition ?? ''}</option>)}</select></label>
        </div>
        <button className="btn-primary" onClick={() => void loadDossier()} disabled={!selectedId || loading || loadingMatches}>{loading ? 'Costruisco il dossier…' : 'Genera dossier completo'}</button>
      </div>
      {selected && <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl bg-slate-950/70 p-4"><div><div className="text-xs text-slate-500">{selected.competition ?? 'Competizione'} · {dateTime(selected.kickoff)}</div><div className="mt-1 text-lg font-bold text-white">{selected.home_team} <span className="text-slate-500">vs</span> {selected.away_team}</div></div><div className="text-xs text-slate-500">ID calendario: {selected.id}</div></div>}
    </section>

    {error && <div role="alert" className="rounded-xl border border-amber-800 bg-amber-950/30 p-4 text-sm text-amber-200">{error}</div>}
    {quoteError && <div className="rounded-xl border border-slate-800 p-3 text-xs text-slate-400">Quote: {quoteError}</div>}

    {research && <section className="panel space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2"><h2 className="section-title">Modello quantitativo · valutazione di ricerca</h2><span className="pill-warning">Non è un pronostico</span></div>
      {research.probabilities ? <>
        <p className="text-xs text-slate-500">Dixon-Coles · {research.training_matches ?? 0} risultati storici · addestrato fino al {research.trained_through ?? "n/d"} · run #{research.model_run_id}</p>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {([["Vittoria casa",research.probabilities.home_win],["Pareggio",research.probabilities.draw],["Vittoria ospite",research.probabilities.away_win],["Entrambe segnano",research.probabilities.btts]] as [string,number][]).map(([label,value]) => <div key={label} className="rounded-lg border border-slate-800 bg-slate-950/60 p-3"><span className="text-xs text-slate-500">{label}</span><strong className="mt-1 block text-xl text-white">{(value*100).toLocaleString("it-IT",{maximumFractionDigits:1})}%</strong></div>)}
        </div>
        {research.market_comparison?.length > 0 ? <div className="overflow-x-auto"><p className="text-xs text-slate-500">Consenso senza margine: {research.market_consensus?.complete_bookmakers ?? 0} bookmaker con tripla 1X2 completa. “Prezzo vs mercato” misura solo quanto la quota osservata supera o meno la quota equa implicita nel consenso: non è una previsione né prova di profitto.</p><table className="w-full min-w-[680px] text-xs"><thead className="text-slate-500"><tr><th className="py-2 text-left">Esito</th><th className="text-right">Miglior quota</th><th className="text-right">Quota equa mercato</th><th className="text-right">Prezzo vs mercato</th><th className="text-right">Prob. modello</th><th className="text-right">Mercato no-vig</th><th className="text-right">Differenza</th><th className="text-right">Quota modello</th><th className="text-right">EV esplorativo</th></tr></thead><tbody>{research.market_comparison.map((row:any)=><tr key={row.selection} className="border-t border-slate-800"><td className="py-2 text-slate-300">{row.selection}<span className="block text-slate-600">{row.bookmaker}</span></td><td className="text-right">{Number(row.odds).toFixed(2)}</td><td className="text-right">{row.market_fair_odds?.toFixed(2) ?? "—"}</td><td className={`text-right font-semibold ${row.price_vs_market_fair_pct > 0 ? "text-emerald-300" : "text-slate-400"}`}>{row.price_vs_market_fair_pct == null ? "—" : (row.price_vs_market_fair_pct > 0 ? "+" : "") + row.price_vs_market_fair_pct.toFixed(1) + "%"}</td><td className="text-right">{(row.model_probability*100).toFixed(1)}%</td><td className="text-right">{row.market_no_vig_probability == null ? "—" : (row.market_no_vig_probability*100).toFixed(1)+"%"}</td><td className={`text-right ${row.model_vs_market_delta_pp > 0 ? "text-amber-300" : "text-slate-400"}`}>{row.model_vs_market_delta_pp == null ? "—" : (row.model_vs_market_delta_pp>0?"+":"")+row.model_vs_market_delta_pp.toFixed(1)+" pp"}</td><td className="text-right">{row.model_fair_odds?.toFixed(2) ?? "—"}</td><td className={`text-right font-semibold ${row.exploratory_expected_return>0?"text-amber-300":"text-slate-400"}`}>{(row.exploratory_expected_return*100).toFixed(1)}%</td></tr>)}</tbody></table></div> : <p className="text-sm text-slate-500">Quote fresche non abbinate in modo affidabile a questa partita.</p>}
        <p className="text-xs leading-5 text-amber-300">{research.warning}</p>
      </> : <p className="text-sm text-slate-400">{research.message ?? "Modello non disponibile."}</p>}
    </section>}
    <section className="panel">
      <div className="flex flex-wrap items-center justify-between gap-2"><h2 className="section-title">Confronto quote 1X2</h2><span className="text-xs text-slate-500">Miglior prezzo ricevuto per esito · feed ODSS, non Sisal ufficiale</span></div>
      <div className="mt-3 grid grid-cols-3 gap-2">{quoteRows.map(row => <div key={row.selection} className="rounded-xl border border-slate-800 bg-slate-950/70 p-3"><div className="text-xs text-slate-500">{row.selection === 'HOME' ? '1 · Casa' : row.selection === 'DRAW' ? 'X · Pareggio' : '2 · Trasferta'}</div><div className="mt-1 text-xl font-bold text-emerald-300">{row.item ? Number(row.item.odds).toFixed(2) : '—'}</div><div className="mt-1 truncate text-xs text-slate-400">{row.item?.bookmaker ?? 'Prezzo non disponibile'}</div>{row.item?.fetched_at && <div className="mt-1 text-[10px] text-slate-600">Rilevata {new Date(row.item.fetched_at).toLocaleTimeString('it-IT',{hour:'2-digit',minute:'2-digit'})}</div>}</div>)}</div>
      <p className="mt-2 text-xs text-slate-500">I prezzi sono mostrati solo se il feed li associa al testo della partita e li marca non obsoleti. Verifica sempre bookmaker, mercato e orario prima di considerarli utilizzabili.</p>
    </section>

    {!data && !loading && <section className="panel"><h2 className="section-title">Informazioni sportive</h2><p className="mt-2 text-sm text-slate-400">Scegli una partita e premi “Genera dossier completo”. Per proteggere il piano gratuito, il sistema non interroga API-Football all'apertura della pagina.</p></section>}
    {loading && <section className="panel py-12 text-center"><div className="text-lg font-semibold text-white">Raccolta dati della partita…</div><p className="mt-2 text-sm text-slate-400">Ricerca fixture, precedenti, statistiche stagionali, indisponibili e formazioni pubblicate.</p></section>}
    {data && <>
      <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <div className="panel"><div className="text-xs text-slate-500">Competizione API-Football</div><div className="mt-2 font-semibold text-white">{data.fixture?.league ?? 'n/d'}</div><div className="text-xs text-slate-500">Stagione {data.fixture?.season ?? 'n/d'}</div></div>
        <div className="panel"><div className="text-xs text-slate-500">Precedenti trovati</div><div className="mt-2 text-2xl font-bold text-white">{data.head_to_head?.length ?? 0}</div><div className="text-xs text-slate-500">Ultimi incontri diretti restituiti</div></div>
        <div className="panel"><div className="text-xs text-slate-500">Indisponibili / dubbi</div><div className="mt-2 text-2xl font-bold text-white">{data.injuries?.count ?? 0}</div><div className="text-xs text-slate-500">Dati provider, non dedotti</div></div>
        <div className="panel"><div className="text-xs text-slate-500">Formazioni pubblicate</div><div className="mt-2 text-2xl font-bold text-white">{data.lineups?.status === 'available' ? 'Sì' : 'Non ancora'}</div><div className="text-xs text-slate-500">Non sono probabili formazioni</div></div>
      </section>

      <section className="panel space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div><p className="eyebrow">Qualità informativa</p><h2 className="section-title mt-1">Copertura del dossier</h2><p className="mt-1 text-xs text-slate-500">Misura quanti blocchi informativi sono stati restituiti dal provider, non la probabilità che un esito si verifichi.</p></div>
          <div className="text-right"><div className="text-2xl font-bold tabular-nums text-white">{coveragePercent}%</div><div className="text-xs text-slate-500">{coverageCount}/{coverageItems.length} sezioni disponibili</div></div>
        </div>
        <div className="h-2 overflow-hidden rounded-full bg-slate-800"><div className="h-full rounded-full bg-cyan-500 transition-all" style={{ width: `${coveragePercent}%` }} /></div>
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {coverageItems.map(item => <div key={item.key} className="flex items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2.5"><span className="text-xs text-slate-300">{item.label}</span><span className={`text-[11px] font-semibold ${item.available ? 'text-emerald-300' : 'text-amber-300'}`}>{item.available ? 'Disponibile' : 'Assente'}</span></div>)}
        </div>
        <div className="rounded-lg border border-slate-800 bg-slate-950/50 p-3 text-xs leading-5 text-slate-400">
          <strong className="text-slate-200">Come leggere il dato:</strong> una sezione assente non viene stimata. “Indisponibili” assente non significa rosa completa; formazioni assenti non sono sostituite da probabili formazioni inventate. xG non è attualmente fornito da questa integrazione.
        </div>
        {(data.coverage?.warnings ?? []).length > 0 && <details className="rounded-lg border border-amber-900/50 bg-amber-950/10 p-3"><summary className="cursor-pointer text-xs font-semibold text-amber-300">Dettagli sulle sezioni mancanti ({data.coverage!.warnings!.length})</summary><ul className="mt-2 list-disc space-y-1 pl-4 text-xs text-amber-200">{data.coverage!.warnings!.map((warning:string,index:number) => <li key={index}>{warning}</li>)}</ul></details>}
        <p className="text-[11px] text-slate-500">Fonte: {data.source ?? 'n/d'} · {data.cache_hit ? 'Risposta da cache' : 'Risposta appena acquisita'} · aggiornato {data.fetched_at ? new Date(data.fetched_at).toLocaleString('it-IT') : 'n/d'}.</p>
      </section>

      <section className="panel space-y-3"><div><h2 className="section-title">Rendimento casa / trasferta</h2><p className="mt-1 text-xs text-slate-500">Confronto descrittivo: rendimento casalingo della squadra di casa e rendimento esterno della squadra ospite. Dati stagionali API-Football, non previsioni.</p></div><div className="grid gap-3 lg:grid-cols-2"><VenueSplitGrid title={selected?.home_team ?? 'Squadra di casa'} data={data.team_statistics?.home} venue="home"/><VenueSplitGrid title={selected?.away_team ?? 'Squadra ospite'} data={data.team_statistics?.away} venue="away"/></div></section>
      <section className="panel space-y-3"><div className="flex flex-wrap items-center justify-between gap-2"><h2 className="section-title">Statistiche stagionali</h2><span className="text-xs text-slate-500">Fonte: API-Football · {data.cache_hit ? 'cache' : 'richiesta live'}</span></div><div className="grid gap-3 lg:grid-cols-2"><StatGrid title={selected?.home_team ?? 'Casa'} data={data.team_statistics?.home}/><StatGrid title={selected?.away_team ?? 'Trasferta'} data={data.team_statistics?.away}/></div></section>

      <section className="panel space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2"><div><p className="eyebrow">Rendimento recente</p><h2 className="section-title mt-1">Confronto forma ultime 5 e 10 partite</h2></div><span className="text-xs text-slate-500">Solo gare concluse · API-Football</span></div>
        <div className="grid gap-3 lg:grid-cols-2">
          {([['home', selected?.home_team ?? 'Casa'], ['away', selected?.away_team ?? 'Trasferta']] as [string,string][]).map(([side,teamName]) => {
            const form = data.recent_form?.[side];
            const five = form?.last_5;
            const ten = form?.last_10;
            return <div key={side} className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
              <div className="flex flex-wrap items-center justify-between gap-2"><h3 className="font-semibold text-white">{teamName}</h3><span className="text-xs text-slate-500">{ten?.played ?? 0} gare trovate</span></div>
              {form?.available ? <>
                <div className="mt-3 grid grid-cols-2 gap-2">
                  {([['Ultime 5',five],['Ultime 10',ten]] as [string,any][]).map(([label,stats]) => <div key={label} className="rounded-lg bg-slate-900 p-3">
                    <div className="text-xs text-slate-500">{label} · W-D-L</div>
                    <div className="mt-1 text-lg font-bold text-white">{stats?.wins ?? 0}-{stats?.draws ?? 0}-{stats?.losses ?? 0}</div>
                    <div className="mt-1 font-mono text-sm tracking-widest text-cyan-300">{stats?.form || '—'}</div>
                    <div className="mt-1 text-[11px] text-slate-500">{stats?.points ?? 0} punti · {stats?.goals_for ?? 0} GF / {stats?.goals_against ?? 0} GS</div>
                  </div>)}
                </div>
                <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3">
                  {([['Media gol fatti',ten?.avg_goals_for],['Media gol subiti',ten?.avg_goals_against],['Over 1.5',ten?.over_15_pct],['Over 2.5',ten?.over_25_pct],['Over 3.5',ten?.over_35_pct],['Goal (BTTS)',ten?.btts_pct],['Clean sheet',ten?.clean_sheet_pct]] as [string,number|null|undefined][]).map(([label,value]) => <div key={label} className="rounded-lg border border-slate-800 p-2"><div className="text-[11px] text-slate-500">{label}</div><div className="mt-1 text-sm font-semibold text-slate-100">{value == null ? '—' : label.startsWith('Media') ? Number(value).toFixed(2) : `${value.toLocaleString('it-IT')}%`}</div></div>)}
                </div>
                <details className="mt-3"><summary className="cursor-pointer text-xs text-cyan-300">Visualizza ultime partite ({form.matches?.length ?? 0})</summary><div className="mt-2 space-y-1">{(form.matches ?? []).slice(0,5).map((match:any,index:number) => <div key={index} className="flex items-center justify-between gap-2 border-b border-slate-800 py-2 text-xs"><div className="min-w-0"><span className="text-slate-500">{match.date ? new Date(match.date).toLocaleDateString('it-IT') : '—'} · {match.venue}</span><div className="truncate text-slate-300">vs {match.opponent ?? 'Avversario n/d'}</div></div><div className="shrink-0 text-right"><strong className={match.result === 'W' ? 'text-emerald-300' : match.result === 'L' ? 'text-rose-300' : 'text-slate-300'}>{match.result}</strong><div className="text-slate-500">{match.goals_for}-{match.goals_against}</div></div></div>)}</div></details>
              </> : <p className="mt-3 text-sm text-slate-500">Forma recente non disponibile: il provider non ha restituito risultati conclusi per questa squadra. Nessuna statistica viene stimata.</p>}
            </div>;
          })}
        </div>
        <p className="text-[11px] leading-5 text-slate-500">Le percentuali Over e Goal sono frequenze osservate nelle partite concluse disponibili, non probabilità previsionali. Se il campione è inferiore a 5 o 10 gare, il numero effettivo è indicato nella scheda.</p>
      </section>

      <section className="panel"><div className="flex flex-wrap items-center justify-between gap-2"><h2 className="section-title">Classifica del campionato</h2><span className="text-xs text-slate-500">Stagione {data.fixture?.season ?? 'n/d'} · API-Football</span></div>{(data.standings ?? []).length ? <div className="mt-3 overflow-x-auto"><table className="w-full min-w-[720px] text-xs"><thead className="border-b border-slate-700 text-slate-500"><tr><th className="px-2 py-2 text-left">#</th><th className="px-2 py-2 text-left">Squadra</th><th className="px-2 py-2">PG</th><th className="px-2 py-2">V</th><th className="px-2 py-2">N</th><th className="px-2 py-2">P</th><th className="px-2 py-2">GF-GS</th><th className="px-2 py-2">DR</th><th className="px-2 py-2">PT</th><th className="px-2 py-2">Forma</th></tr></thead><tbody>{data.standings!.map((row:any,index:number) => <tr key={row.rank ?? index} className={row.team === selected?.home_team || row.team === selected?.away_team ? 'border-b border-slate-800 bg-cyan-950/30' : 'border-b border-slate-800/70'}><td className="px-2 py-2 text-slate-500">{row.rank ?? '—'}</td><td className="px-2 py-2 font-medium text-slate-200">{row.team ?? '—'}</td><td className="px-2 py-2 text-center">{row.played ?? '—'}</td><td className="px-2 py-2 text-center">{row.won ?? '—'}</td><td className="px-2 py-2 text-center">{row.drawn ?? '—'}</td><td className="px-2 py-2 text-center">{row.lost ?? '—'}</td><td className="px-2 py-2 text-center">{row.goals_for ?? '—'}-{row.goals_against ?? '—'}</td><td className="px-2 py-2 text-center">{row.goal_difference ?? '—'}</td><td className="px-2 py-2 text-center font-bold text-white">{row.points ?? '—'}</td><td className="px-2 py-2 font-mono text-cyan-300">{row.form ?? 'n/d'}</td></tr>)}</tbody></table></div> : <p className="mt-2 text-sm text-slate-500">Classifica non restituita per questa competizione o stagione.</p>}</section>

      <section className="panel"><h2 className="section-title">Indisponibili e giocatori in dubbio</h2>{(data.injuries?.items ?? []).length ? <div className="mt-3 space-y-2">{data.injuries!.items!.map((item:any,index:number) => <div key={index} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 p-3"><div><div className="font-medium text-slate-200">{item.player ?? 'Giocatore n/d'}</div><div className="text-xs text-slate-500">{item.team ?? 'Squadra n/d'} · {item.reason ?? 'Motivazione non specificata'}</div></div><span className="text-xs text-amber-300">{item.status === 'questionable' ? 'In dubbio' : 'Indisponibile'}</span></div>)}</div> : <p className="mt-2 text-sm text-slate-500">Nessun indisponibile restituito dal provider. Non equivale a conferma che entrambe le rose siano al completo.</p>}</section>

      <section className="panel"><div className="flex flex-wrap items-center justify-between gap-2"><h2 className="section-title">Formazioni e moduli</h2><span className="text-xs text-slate-500">{data.lineups?.status === 'available' ? 'Pubblicate dal provider' : 'Non ancora pubblicate'}</span></div><p className="mt-2 text-xs text-slate-500">{data.lineups?.note}</p><div className="mt-3 grid gap-3 lg:grid-cols-2">{Object.values(data.lineups?.teams ?? {}).map((team:any,index:number) => <div key={index} className="rounded-xl border border-slate-800 bg-slate-950/60 p-4"><div className="flex justify-between gap-2"><strong className="text-white">{team.team}</strong><span className="text-cyan-300">{team.formation ?? 'Modulo n/d'}</span></div><div className="mt-1 text-xs text-slate-500">Allenatore: {team.coach ?? 'n/d'}</div><div className="mt-3 grid grid-cols-2 gap-2">{(team.startXI ?? []).map((p:any,i:number) => <div key={i} className="rounded bg-slate-900 px-2 py-1 text-xs text-slate-300">{p.number ?? ''} {p.name ?? 'n/d'} <span className="text-slate-500">{p.position ?? ''}</span></div>)}</div></div>)}</div></section>

      <section className="panel"><h2 className="section-title">Precedenti diretti</h2>{(data.head_to_head ?? []).length ? <div className="mt-3 overflow-x-auto"><table className="w-full text-sm"><thead className="text-xs text-slate-500"><tr><th className="py-2 text-left">Data</th><th className="py-2 text-left">Partita</th><th className="py-2 text-right">Risultato</th></tr></thead><tbody>{data.head_to_head!.map((item:any,index:number) => <tr key={index} className="border-t border-slate-800"><td className="py-2 text-slate-400">{item.date ? new Date(item.date).toLocaleDateString('it-IT') : '—'}</td><td className="py-2 text-slate-200">{item.home} – {item.away}</td><td className="py-2 text-right font-semibold text-white">{item.home_goals ?? '—'} – {item.away_goals ?? '—'}</td></tr>)}</tbody></table></div> : <p className="mt-2 text-sm text-slate-500">Precedenti non restituiti per questa partita.</p>}</section>

      <section className="panel"><h2 className="section-title">Note sulla fonte</h2><p className="mt-2 text-xs leading-5 text-slate-400">{data.notice}</p><p className="mt-2 text-xs text-slate-500">La copertura varia in base alla competizione e alla partita. I dati sono descrittivi e non costituiscono pronostici, indicazioni di puntata o garanzie di accuratezza.</p></section>
    </>}
  </div>;
};

export default Dossier;
