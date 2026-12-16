import React from 'react';
import { useSearchParams } from 'react-router-dom';
import MarketLab from './MarketLab';
import TodaysBestBets from './TodaysBestBets';

type View = 'board' | 'archive';
export default function QuoteCenter() {
  const [params, setParams] = useSearchParams();
  const view: View = params.get('view') === 'archive' ? 'archive' : 'board';
  const selectView = (next: View) => setParams({ view: next }, { replace: true });
  return <div className="space-y-4">
    <nav className="quote-view-tabs" role="tablist" aria-label="Sezioni mercati">
      <button type="button" role="tab" aria-selected={view === 'board'} onClick={() => selectView('board')} className={view === 'board' ? 'active' : ''}>Quote disponibili</button>
      <button type="button" role="tab" aria-selected={view === 'archive'} onClick={() => selectView('archive')} className={view === 'archive' ? 'active' : ''}>Storico prezzi</button>
    </nav>
    <section role="tabpanel">{view === 'board' ? <TodaysBestBets /> : <MarketLab />}</section>
  </div>;
}
