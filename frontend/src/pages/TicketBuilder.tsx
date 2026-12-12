import React, { useMemo, useState } from 'react';

type Pick = { id: number; label: string; odds: string };
const TicketBuilder = () => {
  const [picks,setPicks] = useState<Pick[]>([]);
  const [label,setLabel] = useState('');
  const [price,setPrice] = useState('');
  const [stake,setStake] = useState('10');
  const add = () => { const n=Number(price); if (!label.trim() || !Number.isFinite(n) || n <= 1) return; setPicks(p=>[...p,{id:Date.now(),label:label.trim(),odds:price}]); setLabel(''); setPrice(''); };
  const totalOdds = useMemo(()=>picks.reduce((v,p)=>v*Number(p.odds),1),[picks]);
  const amount = Math.max(0,Number(stake)||0);
  const potential = picks.length ? amount*totalOdds : 0;
  const implied = totalOdds > 0 ? 100/totalOdds : 0;
  const remove = (id:number)=>setPicks(p=>p.filter(x=>x.id!==id));
  return <div className="space-y-6">
    <div><p className="eyebrow">Research calculator</p><h1 className="page-title">Calcolatore schedina</h1><p className="mt-2 text-sm text-slate-400">Inserisci manualmente quote osservate per calcolare combinazioni e probabilità implicita. Nessun suggerimento automatico o invio di giocate.</p></div>
    <div className="grid gap-5 xl:grid-cols-[1.2fr_.8fr]">
      <section className="panel space-y-4"><h2 className="section-title">Aggiungi selezione</h2>
        <label className="field-label">Evento e selezione<input className="field-input" value={label} onChange={e=>setLabel(e.target.value)} placeholder="Es. Roma – Lazio · Under 2.5"/></label>
        <div className="flex flex-wrap items-end gap-3"><label className="field-label flex-1">Quota decimale<input className="field-input" type="number" min="1.01" step="0.01" value={price} onChange={e=>setPrice(e.target.value)} placeholder="1.85"/></label><button onClick={add} className="btn-primary" disabled={!label.trim() || !(Number(price)>1)}>Aggiungi</button></div>
        <div className="space-y-2">{picks.map((p,i)=><div key={p.id} className="flex items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-950/50 p-3"><div><small className="text-slate-500">Selezione {i+1}</small><div className="text-sm font-medium">{p.label}</div></div><div className="flex items-center gap-3"><strong className="font-mono">{Number(p.odds).toFixed(2)}</strong><button onClick={()=>remove(p.id)} className="text-xs text-red-300 hover:text-red-200">Rimuovi</button></div></div>)}
        {!picks.length && <div className="empty-state">Aggiungi una o più selezioni per iniziare il calcolo.</div>}</div>
        <button onClick={()=>setPicks([])} disabled={!picks.length} className="btn-secondary">Svuota calcolatore</button>
      </section>
      <section className="panel space-y-4"><h2 className="section-title">Riepilogo matematico</h2>
        <label className="field-label">Importo ipotetico (€)<input className="field-input" type="number" min="0" step="0.5" value={stake} onChange={e=>setStake(e.target.value)}/></label>
        <div className="metric-card"><span>Quota totale</span><strong>{picks.length?totalOdds.toFixed(2):'—'}</strong><small>Prodotto delle quote inserite</small></div>
        <div className="metric-card"><span>Probabilità implicita grezza</span><strong>{picks.length?implied.toFixed(2)+'%':'—'}</strong><small>1 / quota combinata; non è una stima calibrata</small></div>
        <div className="metric-card"><span>Ritorno lordo teorico</span><strong>{picks.length?potential.toFixed(2)+' €':'—'}</strong><small>Importo ipotetico × quota totale</small></div>
        <div className="notice-warning">Calcolo teorico: non considera margine del bookmaker, dipendenza tra eventi, limiti, tasse o probabilità reali. Non costituisce una raccomandazione.</div>
      </section>
    </div>
  </div>;
};
export default TicketBuilder;
