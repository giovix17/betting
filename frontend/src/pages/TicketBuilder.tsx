import React, { useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';

type Pick = { id: number; label: string; odds: string };
const TicketBuilder = () => {
  const [params] = useSearchParams();
  const initialLabel = params.get('label') || '';
  const initialOdds = params.get('odds') || '';
  const validInitial = initialLabel.trim() && Number.isFinite(Number(initialOdds)) && Number(initialOdds) > 1;
  const [picks,setPicks] = useState<Pick[]>(() => validInitial ? [{id:1,label:initialLabel,odds:initialOdds}] : []);
  const [label,setLabel] = useState('');
  const [price,setPrice] = useState('');
  const [stake,setStake] = useState('10');
  const add = () => {
    const n=Number(price);
    if (!label.trim() || !Number.isFinite(n) || n <= 1 || n > 1000) return;
    setPicks(p=>[...p,{id:Date.now(),label:label.trim(),odds:String(n)}]);
    setLabel(''); setPrice('');
  };
  const totalOdds = useMemo(()=>picks.reduce((v,p)=>v*Number(p.odds),1),[picks]);
  const amount = Number(stake);
  const validStake = Number.isFinite(amount) && amount > 0 && amount <= 100000;
  const potential = picks.length && validStake ? amount*totalOdds : 0;
  const netProfit = potential - (validStake ? amount : 0);
  const implied = totalOdds > 0 ? 100/totalOdds : 0;
  const remove = (id:number)=>setPicks(p=>p.filter(x=>x.id!==id));
  return <div className="space-y-6">
    <div><p className="eyebrow">Calcolo matematico · quote inserite o importate dai mercati</p><h1 className="page-title">Calcolatore schedina</h1><p className="mt-2 text-sm text-slate-400">Puoi importare una quota dalla sezione Mercati oppure inserirla manualmente. Il calcolatore non formula pronostici, non valuta correlazioni e non invia giocate.</p></div>
    {validInitial && <div role="status" className="rounded-lg border border-sky-900 bg-sky-950/30 p-3 text-xs text-sky-200">Una selezione è stata importata dalla quota osservata. Verifica che il prezzo sia ancora disponibile prima di usarlo.</div>}
    <div className="grid gap-5 xl:grid-cols-[1.2fr_.8fr]">
      <section className="panel space-y-4"><h2 className="section-title">Selezioni</h2>
        <label className="field-label">Evento e selezione<input className="field-input" value={label} onChange={e=>setLabel(e.target.value)} placeholder="Es. Roma – Lazio · Under 2.5"/></label>
        <div className="flex flex-wrap items-end gap-3"><label className="field-label flex-1">Quota decimale<input className="field-input" type="number" min="1.01" max="1000" step="0.01" value={price} onChange={e=>setPrice(e.target.value)} placeholder="1.85"/></label><button onClick={add} className="btn-primary" disabled={!label.trim() || !(Number(price)>1) || Number(price)>1000}>Aggiungi</button></div>
        <div className="space-y-2">{picks.map((p,i)=><div key={p.id} className="flex items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-950/50 p-3"><div className="min-w-0"><small className="text-slate-500">Selezione {i+1}</small><div className="truncate text-sm font-medium">{p.label}</div></div><div className="flex shrink-0 items-center gap-3"><strong className="font-mono">{Number(p.odds).toFixed(2)}</strong><button onClick={()=>remove(p.id)} className="text-xs text-red-300 hover:text-red-200">Rimuovi</button></div></div>)}
        {!picks.length && <div className="empty-state">Non hai ancora aggiunto selezioni. Apri <Link to="/quotes" className="font-semibold text-lime-300">Mercati</Link> per importare una quota osservata.</div>}</div>
        <button onClick={()=>setPicks([])} disabled={!picks.length} className="btn-secondary">Svuota calcolatore</button>
      </section>
      <section className="panel space-y-4"><h2 className="section-title">Riepilogo matematico</h2>
        <label className="field-label">Importo ipotetico (€)<input className="field-input" type="number" min="0.01" max="100000" step="0.5" value={stake} onChange={e=>setStake(e.target.value)}/></label>
        {!validStake && <p role="alert" className="text-xs text-amber-300">Inserisci un importo positivo non superiore a 100.000 €.</p>}
        <div className="metric-card"><span>Quota totale</span><strong>{picks.length?totalOdds.toFixed(2):'—'}</strong><small>Prodotto delle quote inserite</small></div>
        <div className="metric-card"><span>Probabilità implicita grezza</span><strong>{picks.length?implied.toFixed(2)+'%':'—'}</strong><small>1 / quota combinata; non è una stima calibrata</small></div>
        <div className="metric-card"><span>Ritorno lordo teorico</span><strong>{picks.length && validStake ? potential.toFixed(2)+' €':'—'}</strong><small>Stake × quota totale</small></div>
        <div className="metric-card"><span>Utile netto teorico</span><strong>{picks.length && validStake ? netProfit.toFixed(2)+' €':'—'}</strong><small>Ritorno lordo meno importo ipotetico</small></div>
        <div className="notice-warning">La probabilità implicita della multipla è solo il reciproco della quota totale. Non è una probabilità reale: indipendenza degli eventi, correlazioni, margine, tasse e condizioni del bookmaker non sono modellati.</div>
      </section>
    </div>
  </div>;
};
export default TicketBuilder;
