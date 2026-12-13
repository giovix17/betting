import React, { useCallback, useEffect, useState } from 'react';
import { getValueScanner } from '../services/api';

type ReadinessCheck = {
 id: string; label: string; status: 'pass' | 'fail'; observed: number | null;
 required: number | string; bookmakers?: number; model_status?: string | null; detail: string;
};
type ScannerResponse = {
 items?: unknown[]; status?: string; message?: string; generated_at?: string;
 checks?: ReadinessCheck[];
 data?: { matches?: number; historical_matches?: number; fresh_1x2_quotes_15m?: number; fresh_bookmakers_15m?: number };
 safety?: { signals_emitted?: boolean; model_calibration_confirmed?: boolean };
};
const ValueScanner = () => {
 const [data,setData]=useState<ScannerResponse>({});
 const [error,setError]=useState('');
 const [loading,setLoading]=useState(false);
 const [checked,setChecked]=useState('');
 const refresh=useCallback(async()=>{
  setLoading(true);setError('');
  try { const r=await getValueScanner();setData(r.data);setChecked(new Date().toLocaleTimeString('it-IT')); }
  catch(e:any){setError(e?.response?.data?.detail??'Impossibile recuperare la diagnosi dello scanner.');}
  finally{setLoading(false);}
 },[]);
 useEffect(()=>{void refresh();},[refresh]);
 const ready=data.status==='READY_FOR_REVIEW';
 const checks=data.checks??[];
 const passed=checks.filter(x=>x.status==='pass').length;
 const count=(value:number|undefined)=>new Intl.NumberFormat('it-IT').format(value??0);
 return <div className="space-y-5">
  <div className="flex flex-wrap items-end justify-between gap-3">
   <div><p className="eyebrow">Quant research · trasparenza dei dati</p><h1 className="page-title">Value Scanner</h1>
    <p className="mt-2 max-w-2xl text-sm text-slate-400">La piattaforma verifica i prerequisiti prima di confrontare probabilità e prezzi. Nessun segnale viene inventato o mostrato se i controlli non sono superati.</p></div>
   <button onClick={()=>void refresh()} disabled={loading} className="btn-secondary">{loading?'Analisi…':'↻ Aggiorna diagnosi'}</button>
  </div>
  <div className={`rounded-2xl border p-5 ${ready?'border-emerald-900 bg-emerald-950/20':'border-amber-900 bg-amber-950/20'}`}>
   <div className="flex flex-wrap items-center justify-between gap-3"><div><p className="text-xs uppercase tracking-wider text-slate-500">Stato di affidabilità</p>
    <h2 className="mt-1 text-xl font-semibold">{ready?'Prerequisiti tecnici presenti':'Scanner in modalità protetta'}</h2></div>
    <span className={ready?'pill-success':'pill-warning'}>{data.status??'DIAGNOSI NON DISPONIBILE'}</span></div>
   <p className="mt-3 text-sm text-slate-300">{data.message??'Caricamento della diagnosi…'}</p>
   <div className="mt-4 flex items-center justify-between text-xs text-slate-400"><span>{passed} di {checks.length} controlli superati</span><span>Ultimo aggiornamento: {checked||'—'}</span></div>
   <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-900"><div className="h-full rounded-full bg-emerald-500 transition-all" style={{width:checks.length?`${passed/checks.length*100}%`:'0%'}}/></div>
  </div>
  {error&&<div role="alert" className="notice-warning">{error}</div>}
  <section className="panel">
   <div className="flex flex-wrap items-center justify-between gap-2"><h2 className="section-title">Prerequisiti verificati</h2><span className="text-xs text-slate-500">Valori letti dal database, non simulati</span></div>
   <div className="mt-4 space-y-3">
    {checks.map((check,index)=><article key={check.id} className="rounded-xl border border-slate-800 bg-slate-950/50 p-4">
     <div className="flex items-start gap-3"><span className={check.status==='pass'?'mt-0.5 text-emerald-400':'mt-0.5 text-amber-400'}>{check.status==='pass'?'✓':'!'}</span>
      <div className="min-w-0 flex-1"><div className="flex flex-wrap items-center justify-between gap-2"><h3 className="text-sm font-semibold text-slate-200">{index+1}. {check.label}</h3>
       <span className={check.status==='pass'?'pill-success':'pill-warning'}>{check.status==='pass'?'Superato':'Da completare'}</span></div>
       <p className="mt-1 text-sm text-slate-400">{check.detail}</p>
       <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500"><span>Rilevato: {check.observed===null?'non disponibile':count(check.observed)}</span><span>Obiettivo: {typeof check.required==='number'?count(check.required):check.required}</span>
        {check.bookmakers!==undefined&&<span>Bookmaker: {check.bookmakers}</span>}{check.model_status&&<span>Modello: {check.model_status}</span>}</div>
      </div></div>
    </article>)}
    {!checks.length&&!loading&&<p className="text-sm text-slate-500">Nessun dettaglio disponibile. Aggiorna la diagnosi.</p>}
   </div>
  </section>
  <section className="panel">
   <h2 className="section-title">Copertura attuale</h2>
   <div className="mt-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
    {[
     ['Partite',data.data?.matches],['Storiche',data.data?.historical_matches],
     ['Quote 1X2 fresche',data.data?.fresh_1x2_quotes_15m],['Bookmaker freschi',data.data?.fresh_bookmakers_15m]
    ].map(([label,value])=><div key={String(label)} className="rounded-xl border border-slate-800 bg-slate-950/50 p-3"><p className="text-xs text-slate-500">{label}</p><p className="mt-1 text-xl font-semibold tabular-nums text-slate-100">{count(value as number|undefined)}</p></div>)}
   </div>
  </section>
  <div className="rounded-xl border border-slate-800 bg-slate-950/40 p-4 text-xs leading-5 text-slate-500">
   <strong className="text-slate-300">Regola di sicurezza:</strong> anche con i prerequisiti tecnici presenti, il sistema non abilita automaticamente puntate o suggerimenti. Servono calibrazione delle probabilità, validazione out-of-sample e revisione delle metriche. “Nessuna opportunità” è un risultato corretto.
  </div>
 </div>;
};
export default ValueScanner;
