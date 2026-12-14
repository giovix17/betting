import React from 'react';
import { useSearchParams } from 'react-router-dom';
import MarketLab from './MarketLab';
import TodaysBestBets from './TodaysBestBets';

type View = 'board' | 'archive';
export default function QuoteCenter() {
  const [params, setParams] = useSearchParams();
  const view: View = params.get('view') === 'archive' ? 'archive' : 'board';
  const selectView = (next: View) => setParams({ view: next }, { replace: true });
  return <div className="space-y-5">
    <header className="rounded-2xl border border-slate-800 bg-slate-900/50 p-5 sm:p-6">
      <p className="eyebrow">Un solo spazio · solo prezzi osservati</p>
      <h1 className="page-title">Centro quote</h1>
      <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-400">Consulta i prezzi Sisal restituiti dal feed aggregato, controlla freschezza e completezza e analizza lo storico. Le probabilità no-vig descrivono il mercato: non sono previsioni del modello. Nessuna giocata viene promossa automaticamente.</p>
      <div className="mt-4 flex flex-wrap gap-2" role="tablist" aria-label="Sezioni del centro quote">
        <button type="button" id="quotes-tab-board" aria-controls="quotes-panel" tabIndex={view === 'board' ? 0 : -1} role="tab" aria-selected={view === 'board'} onClick={() => selectView('board')} className={view === 'board' ? 'rounded-xl bg-cyan-400 px-4 py-2.5 text-sm font-semibold text-slate-950' : 'rounded-xl border border-slate-700 px-4 py-2.5 text-sm text-slate-300 hover:bg-slate-800'}>Quote disponibili</button>
        <button type="button" id="quotes-tab-archive" aria-controls="quotes-panel" tabIndex={view === 'archive' ? 0 : -1} role="tab" aria-selected={view === 'archive'} onClick={() => selectView('archive')} className={view === 'archive' ? 'rounded-xl bg-cyan-400 px-4 py-2.5 text-sm font-semibold text-slate-950' : 'rounded-xl border border-slate-700 px-4 py-2.5 text-sm text-slate-300 hover:bg-slate-800'}>Storico e margini</button>
      </div>
    </header>
    <section id="quotes-panel" role="tabpanel" aria-labelledby={view === 'board' ? 'quotes-tab-board' : 'quotes-tab-archive'} tabIndex={0}>{view === 'board' ? <TodaysBestBets /> : <MarketLab />}</section>
  </div>;
}
