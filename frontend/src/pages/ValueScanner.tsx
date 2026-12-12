import React, { useCallback, useEffect, useState } from 'react';
import { getValueScanner } from '../services/api';

type ScannerResponse = { items?: unknown[]; status?: string; message?: string };
const ValueScanner = () => {
 const [data,setData]=useState<ScannerResponse>({}); const [error,setError]=useState(''); const [loading,setLoading]=useState(false); const [checked,setChecked]=useState('');
 const refresh=useCallback(async()=>{setLoading(true);setError('');try{const r=await getValueScanner();setData(r.data);setChecked(new Date().toLocaleTimeString('it-IT'));}catch(e:any){setError(e?.response?.data?.detail??'Impossibile recuperare lo stato dello scanner.');}finally{setLoading(false);}},[]);
 useEffect(()=>{void refresh();},[refresh]);
 const ready=data.status==='READY'&&(data.items?.length??0)>0;
 return <div className="space-y-5">
  <div className="flex flex-wrap items-end justify-between gap-3"><div><p className="eyebrow">Quant research</p><h1 className="page-title">Value Scanner</h1><p className="mt-2 text-sm text-slate-400">Ricerca di prezzi potenzialmente interessanti solo dopo validazione di dati, mercato e modello.</p></div><button onClick={()=>void refresh()} disabled={loading} className="btn-secondary">{loading?'Verifica…':'↻ Aggiorna stato'}</button></div>
  <div className={`rounded-2xl border p-5 ${ready?'border-emerald-900 bg-emerald-950/20':'border-amber-900 bg-amber-950/20'}`}><div className="flex flex-wrap items-center justify-between gap-3"><div><p className="text-xs uppercase tracking-wider text-slate-500">Stato motore</p><h2 className="mt-1 text-xl font-semibold">{ready?'Scanner pronto':'Scanner non abilitato'}</h2></div><span className={ready?'pill-success':'pill-warning'}>{data.status??'STATO NON DISPONIBILE'}</span></div><p className="mt-3 text-sm text-slate-300">{data.message??(ready?'Sono disponibili risultati da verificare.':'Il sistema non ha autorizzato la produzione di segnali.')}</p></div>
  {error&&<div role="alert" className="notice-warning">{error}</div>}
  <section className="panel"><h2 className="section-title">Controlli necessari prima di produrre segnali</h2><div className="mt-4 grid gap-3 sm:grid-cols-2">
   {['Quote con origine e timestamp verificabili','Mapping certo tra evento, squadra e mercato','Dati storici sufficienti e senza leakage','Probabilità calibrate su holdout cronologico','Confronto con baseline e metriche di calibrazione','Monitoraggio del drift e delle quote stale'].map((x,i)=><div key={x} className="flex gap-3 rounded-xl border border-slate-800 bg-slate-950/50 p-3"><span className="text-sm font-semibold text-slate-500">0{i+1}</span><span className="text-sm text-slate-300">{x}</span></div>)}
  </div><p className="mt-4 text-xs text-slate-500">Ultimo controllo: {checked||'—'}. L'assenza di opportunità è un esito valido: NO BET è preferibile a un segnale non dimostrato.</p></section>
  {(data.items?.length??0)>0&&<div className="notice-warning">Sono presenti righe API, ma non vengono presentate come value bet finché lo stato non è READY.</div>}
 </div>;
};
export default ValueScanner;
