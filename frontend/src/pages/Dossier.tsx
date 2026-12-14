import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { getCalendar, getPreMatchDossier } from '../services/api';

type MatchItem = { id: number; competition?: string; competition_code?: string; kickoff?: string; home_team: string; away_team: string; status?: string };
type Dossier = {
  match?: MatchItem;
  fixture?: { league?: string; season?: number; status?: string; referee?: string; venue?: string; city?: string };
  lineups?: { status?: string; note?: string; teams?: Record<string, any> };
  injuries?: { items?: any[]; count?: number; status?: string; note?: string };
  head_to_head?: any[];
  standings?: any[];
  team_statistics?: Record<string, any>;
  recent_form?: Record<string, any>;
  coverage?: Record<string, any>;
  source?: string;
  fetched_at?: string;
  cache_hit?: boolean;
  notice?: string;
  fallback?: { active?: boolean; provider?: string; reason?: string; coverage?: string };
  editorial_research?: { status?: string; items?: { title: string; publisher?: string; url: string; published_at?: string | null }[]; sources?: { name: string; topic?: string; url: string }[]; statistics_sources?: { name: string; url: string }[]; fetched_at?: string; warning?: string | null; note?: string };
  pitchapi?: { configured?: boolean; active?: boolean; status?: string; warning?: string; note?: string; fetched_at?: string };
  xg_data?: { source?: string; status?: string; note?: string; teams?: Record<string, { team?: string; matches_available?: number; sample_requested?: number; avg_xg_for?: number | null; avg_xg_against?: number | null; matches?: { date?: string; opponent?: string; venue?: string; xg_for?: number; xg_against?: number }[] }> };
};

const dateTime = (value?: string) => {
  if (!value) return 'Orario n/d';
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? 'Orario non valido'
    : parsed.toLocaleString('it-IT', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Europe/Rome' });
};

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


const numeric = (value: unknown): number | null => {
  if (value === null || value === undefined || value === '') return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
};
const displayMetric = (value: unknown, suffix = '') => {
  const parsed = numeric(value);
  return parsed === null ? 'n/d' : String(Number.isInteger(parsed) ? parsed : parsed.toFixed(2)) + suffix;
};
const resultTone = (result: string) => result === 'W'
  ? 'bg-emerald-500 text-white'
  : result === 'L' ? 'bg-rose-500 text-white' : 'bg-amber-500 text-slate-950';

function FormStrip({ value }: { value?: string }) {
  const results = (value ?? '').split('').filter(char => ['W', 'D', 'L'].includes(char));
  if (!results.length) return <span className="text-xs text-slate-500">Forma non disponibile</span>;
  return <div className="flex flex-wrap gap-1" aria-label={'Forma recente ' + results.join(' ')}>
    {results.map((result, index) => <span key={result + '-' + index} title={result === 'W' ? 'Vittoria' : result === 'D' ? 'Pareggio' : 'Sconfitta'} className={'grid h-7 w-7 place-items-center rounded-md text-[11px] font-bold ' + resultTone(result)}>{result}</span>)}
  </div>;
}

function ComparativeAnalysis({ data, homeName, awayName }: { data: Dossier; homeName: string; awayName: string }) {
  const home = data.recent_form?.home;
  const away = data.recent_form?.away;
  const home10 = home?.last_10;
  const away10 = away?.last_10;
  const rows: [string, unknown, unknown, string][] = [
    ['Campione (gare)', home10?.played, away10?.played, ''],
    ['Punti / gara', numeric(home10?.played) ? (numeric(home10?.points) ?? 0) / Number(home10.played) : null, numeric(away10?.played) ? (numeric(away10?.points) ?? 0) / Number(away10.played) : null, ''],
    ['Gol fatti / gara', home10?.avg_goals_for, away10?.avg_goals_for, ''],
    ['Gol subiti / gara', home10?.avg_goals_against, away10?.avg_goals_against, ''],
    ['Over 2.5 osservato', home10?.over_25_pct, away10?.over_25_pct, '%'],
    ['Entrambe a segno', home10?.btts_pct, away10?.btts_pct, '%'],
    ['Clean sheet', home10?.clean_sheet_pct, away10?.clean_sheet_pct, '%'],
  ];
  const maxGoals = Math.max(1, numeric(home10?.avg_goals_for) ?? 0, numeric(home10?.avg_goals_against) ?? 0, numeric(away10?.avg_goals_for) ?? 0, numeric(away10?.avg_goals_against) ?? 0);
  const goalRows: [string, unknown, unknown][] = [
    ['Segnati per gara', home10?.avg_goals_for, away10?.avg_goals_for],
    ['Subiti per gara', home10?.avg_goals_against, away10?.avg_goals_against],
  ];
  return <section className="panel space-y-5">
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div><p className="eyebrow">Confronto diretto</p><h2 className="section-title mt-1">Le due squadre a confronto</h2><p className="mt-1 text-xs text-slate-500">Indicatori descrittivi sulle ultime 10 gare concluse disponibili per ciascuna squadra.</p></div>
      <span className="pill-neutral">Campione variabile · non previsione</span>
    </div>
    <div className="grid gap-3 sm:grid-cols-2">
      <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
        <div className="text-xs text-slate-500">{homeName} · ultime 5</div>
        <div className="mt-2"><FormStrip value={home?.last_5?.form}/></div>
        <div className="mt-3 text-xs text-slate-400">Ultime 10</div>
        <div className="mt-2"><FormStrip value={home10?.form}/></div>
      </div>
      <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
        <div className="text-xs text-slate-500">{awayName} · ultime 5</div>
        <div className="mt-2"><FormStrip value={away?.last_5?.form}/></div>
        <div className="mt-3 text-xs text-slate-400">Ultime 10</div>
        <div className="mt-2"><FormStrip value={away10?.form}/></div>
      </div>
    </div>
    <div className="overflow-x-auto">
      <table className="data-table min-w-[560px]">
        <thead><tr><th>Indicatore</th><th className="text-right">{homeName}</th><th className="text-right">{awayName}</th><th className="text-right">Differenza</th></tr></thead>
        <tbody>{rows.map(([label, homeValue, awayValue, suffix]) => {
          const h = numeric(homeValue), a = numeric(awayValue);
          const delta = h === null || a === null ? null : h - a;
          return <tr key={label}><td className="font-medium text-slate-300">{label}</td><td className="text-right font-semibold tabular-nums">{displayMetric(h, suffix)}</td><td className="text-right font-semibold tabular-nums">{displayMetric(a, suffix)}</td><td className={'text-right font-semibold tabular-nums ' + (delta === null || delta === 0 ? 'text-slate-500' : delta > 0 ? 'text-cyan-300' : 'text-amber-300')}>{delta === null ? 'n/d' : (delta > 0 ? '+' : '') + delta.toFixed(2) + suffix}</td></tr>;
        })}</tbody>
      </table>
    </div>
    <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2"><h3 className="text-sm font-semibold text-white">Andamento dei gol · ultime 10</h3><span className="text-[11px] text-slate-500">Media per partita</span></div>
      <div className="mt-4 space-y-4">{goalRows.map(([label, homeValue, awayValue]) => {
        const h = numeric(homeValue), a = numeric(awayValue);
        return <div key={label}>
          <div className="mb-2 text-xs text-slate-400">{label}</div>
          <div className="grid grid-cols-[minmax(0,1fr)_42px] items-center gap-2"><div className="h-3 overflow-hidden rounded-full bg-slate-800"><div className="h-full rounded-full bg-cyan-500" style={{width: (h === null ? 0 : Math.max(0, Math.min(100, h / maxGoals * 100))) + '%'}}/></div><span className="text-right text-xs font-semibold tabular-nums text-slate-200">{displayMetric(h)}</span></div>
          <div className="mt-2 grid grid-cols-[minmax(0,1fr)_42px] items-center gap-2"><div className="h-3 overflow-hidden rounded-full bg-slate-800"><div className="h-full rounded-full bg-violet-500" style={{width: (a === null ? 0 : Math.max(0, Math.min(100, a / maxGoals * 100))) + '%'}}/></div><span className="text-right text-xs font-semibold tabular-nums text-slate-200">{displayMetric(a)}</span></div>
          <div className="mt-1 flex justify-between text-[10px] text-slate-500"><span>{homeName}</span><span>{awayName}</span></div>
        </div>;
      })}</div>
      <p className="mt-3 text-[11px] leading-5 text-slate-500">Barre proporzionali al valore massimo osservato in questo confronto. Un valore mancante resta non disponibile e non viene trasformato in zero.</p>
    </div>
  </section>;
}


function GoalBands({data,homeName,awayName}:{data:Dossier;homeName:string;awayName:string}){return <section className="panel space-y-4"><div><p className="eyebrow">Distribuzione osservata</p><h2 className="section-title mt-1">Fasce di gol nelle ultime partite</h2><p className="mt-1 text-xs text-slate-500">Gol totali fatti + subiti nelle gare concluse restituite. Frequenze storiche, non previsioni.</p></div><div className="grid gap-3 lg:grid-cols-2">{([['home',homeName],['away',awayName]] as [string,string][]).map(([side,name])=>{const ms=data.recent_form?.[side]?.matches??[];const bs=[{l:'0–1 gol',n:ms.filter((m:any)=>Number(m.goals_for)+Number(m.goals_against)<=1).length},{l:'2–3 gol',n:ms.filter((m:any)=>{const t=Number(m.goals_for)+Number(m.goals_against);return t>=2&&t<=3}).length},{l:'4+ gol',n:ms.filter((m:any)=>Number(m.goals_for)+Number(m.goals_against)>=4).length}];return <div key={side} className="rounded-xl border border-slate-800 bg-slate-950/60 p-4"><div className="flex justify-between"><h3 className="font-semibold text-white">{name}</h3><span className="text-xs text-slate-500">{ms.length} gare</span></div>{ms.length?<div className="mt-4 space-y-3">{bs.map(b=><div key={b.l}><div className="mb-1 flex justify-between text-xs"><span>{b.l}</span><strong>{b.n}/{ms.length} · {(b.n/ms.length*100).toFixed(0)}%</strong></div><div className="h-2 overflow-hidden rounded-full bg-slate-800"><div className="h-full rounded-full bg-cyan-500" style={{width:(b.n/ms.length*100)+'%'}}/></div></div>)}</div>:<p className="mt-3 text-sm text-slate-500">Nessun dato storico disponibile.</p>}</div>})}</div></section>}
function RecentResultsTimeline({data,homeName,awayName}:{data:Dossier;homeName:string;awayName:string}){return <section className="panel space-y-4"><div><p className="eyebrow">Archivio recente</p><h2 className="section-title mt-1">Cronologia risultati</h2><p className="mt-1 text-xs text-slate-500">Ultime gare concluse, dalla più recente. Punteggio dal punto di vista della squadra.</p></div><div className="grid gap-3 lg:grid-cols-2">{([['home',homeName],['away',awayName]] as [string,string][]).map(([side,name])=>{const ms=data.recent_form?.[side]?.matches??[];return <div key={side} className="rounded-xl border border-slate-800 bg-slate-950/60 p-4"><h3 className="mb-3 font-semibold text-white">{name}</h3>{ms.length?<div className="space-y-2">{ms.map((m:any,i:number)=><div key={m.date+'-'+i} className="flex items-center justify-between gap-3 rounded-lg bg-slate-900/80 px-3 py-2.5"><div className="min-w-0"><div className="text-[11px] text-slate-500">{m.date?new Date(m.date).toLocaleDateString('it-IT',{day:'2-digit',month:'short',year:'numeric'}):'Data n/d'} · {m.venue??'Sede n/d'}</div><div className="truncate text-sm text-slate-200">vs {m.opponent??'Avversario n/d'}</div></div><div className="shrink-0 text-right"><span className={'rounded px-2 py-1 text-[11px] font-bold '+(m.result==='W'?'bg-emerald-500/15 text-emerald-300':m.result==='L'?'bg-rose-500/15 text-rose-300':'bg-amber-500/15 text-amber-300')}>{m.result??'n/d'}</span><div className="mt-1 text-sm font-bold tabular-nums text-white">{m.goals_for??'—'} – {m.goals_against??'—'}</div></div></div>)}</div>:<p className="text-sm text-slate-500">Nessun risultato storico disponibile.</p>}</div>})}</div></section>}
function SeasonalVsRecent({data,homeName,awayName}:{data:Dossier;homeName:string;awayName:string}){return <section className="panel space-y-4"><div><p className="eyebrow">Trend e contesto</p><h2 className="section-title mt-1">Stagione vs forma recente</h2><p className="mt-1 text-xs text-slate-500">Medie stagionali aggregate e ultime 10 partite. Campioni differenti: confronto descrittivo.</p></div><div className="grid gap-3 lg:grid-cols-2">{([['home',homeName],['away',awayName]] as [string,string][]).map(([side,name])=>{const st=data.team_statistics?.[side],r=data.recent_form?.[side]?.last_10;const rows:[string,number|null,number|null][]=[['Gol fatti / gara',numeric(st?.goals?.for?.average?.total),numeric(r?.avg_goals_for)],['Gol subiti / gara',numeric(st?.goals?.against?.average?.total),numeric(r?.avg_goals_against)]];return <div key={side} className="rounded-xl border border-slate-800 bg-slate-950/60 p-4"><h3 className="font-semibold text-white">{name}</h3><table className="mt-3 w-full text-xs"><thead className="text-slate-500"><tr><th className="py-2 text-left">Indicatore</th><th className="py-2 text-right">Stagione</th><th className="py-2 text-right">Ultime 10</th><th className="py-2 text-right">Scarto</th></tr></thead><tbody>{rows.map(([l,s,v])=><tr key={l} className="border-t border-slate-800"><td className="py-2 text-slate-300">{l}</td><td className="py-2 text-right">{displayMetric(s)}</td><td className="py-2 text-right">{displayMetric(v)}</td><td className="py-2 text-right">{s===null||v===null?'n/d':(v-s>0?'+':'')+(v-s).toFixed(2)}</td></tr>)}</tbody></table><div className="mt-2 text-[11px] text-slate-500">Campione recente: {r?.played??'n/d'} gare · API-Football</div></div>})}</div></section>}
function EvidenceSummary({data,homeName,awayName}:{data:Dossier;homeName:string;awayName:string}){const h=data.recent_form?.home?.last_10,a=data.recent_form?.away?.last_10;const hp=numeric(h?.played)&&Number(h.played)>0?Number(h.points)/Number(h.played):null,ap=numeric(a?.played)&&Number(a.played)>0?Number(a.points)/Number(a.played):null,hg=numeric(h?.avg_goals_for),ag=numeric(a?.avg_goals_for),hs=numeric(h?.avg_goals_against),as=numeric(a?.avg_goals_against);const good:string[]=[],bad:string[]=[],missing:string[]=[];if(hp!==null&&ap!==null){if(hp>ap)good.push(homeName+' ha raccolto più punti per gara nel campione recente.');else if(ap>hp)bad.push(awayName+' ha raccolto più punti per gara nel campione recente.');else good.push('Punti per gara recenti allineati.')}else missing.push('Confronto punti per gara non disponibile.');if(hg!==null&&ag!==null){if(hg>ag)good.push(homeName+' ha segnato più gol per gara.');else if(ag>hg)bad.push(awayName+' ha segnato più gol per gara.');else good.push('Media realizzativa simile.')}else missing.push('Confronto gol segnati incompleto.');if(hs!==null&&as!==null){if(hs<as)good.push(homeName+' ha subito meno gol per gara.');else if(as<hs)bad.push(awayName+' ha subito meno gol per gara.');else good.push('Media dei gol subiti simile.')}else missing.push('Confronto gol subiti incompleto.');if(!data.coverage?.team_statistics)missing.push('Statistiche stagionali complete non disponibili.');if(!data.coverage?.injuries)missing.push('Quadro indisponibili non verificabile.');if(!data.coverage?.lineups)missing.push('Formazioni ufficiali non disponibili per entrambe.');const list=(xs:string[],empty:string)=><ul className="mt-2 list-disc space-y-2 pl-4 text-xs leading-5 text-slate-300">{xs.length?xs.map((x,i)=><li key={i}>{x}</li>):<li className="list-none text-slate-500">{empty}</li>}</ul>;return <section className="panel space-y-4"><div><p className="eyebrow">Sintesi informativa</p><h2 className="section-title mt-1">Cosa emerge dai dati disponibili</h2><p className="mt-1 text-xs text-slate-500">Evidenze comparative descrittive: non sono un pronostico o una raccomandazione di puntata.</p></div><div className="grid gap-3 lg:grid-cols-3"><div className="rounded-xl border border-emerald-900/50 bg-emerald-950/10 p-4"><h3 className="text-sm font-semibold text-emerald-300">Elementi relativamente favorevoli</h3>{list(good,'Nessuna evidenza sufficiente.')}</div><div className="rounded-xl border border-rose-900/50 bg-rose-950/10 p-4"><h3 className="text-sm font-semibold text-rose-300">Elementi contrari / dall'altra parte</h3>{list(bad,'Nessuna evidenza opposta sufficiente.')}</div><div className="rounded-xl border border-amber-900/50 bg-amber-950/10 p-4"><h3 className="text-sm font-semibold text-amber-300">Non verificabile / mancante</h3>{list(missing,'Nessuna lacuna principale individuata.')}</div></div><p className="text-[11px] text-slate-500">Non viene assegnato un vantaggio probabilistico. Differenze piccole e campioni ridotti richiedono cautela.</p></section>}
function SourceRegister({data}:{data:Dossier}){
  const labels:Record<string,string>={recent_form:'Forma recente',team_statistics:'Statistiche stagionali',standings:'Classifica',head_to_head:'Scontri diretti',injuries:'Indisponibili',lineups:'Formazioni',xg:'Expected goals (xG)'};
  const items=Object.entries(labels).map(([key,label])=>({key,label,available:data.coverage?.[key]===true}));
  const available=items.filter(x=>x.available).length;
  const fetchedAtMs=data.fetched_at?new Date(data.fetched_at).getTime():null;
  const ageMinutes=fetchedAtMs!==null&&Number.isFinite(fetchedAtMs)?(Date.now()-fetchedAtMs)/60000:null;
  const freshness=ageMinutes===null?'Orario non disponibile':ageMinutes<15?'Aggiornato da poco':ageMinutes<360?'In cache':'Da aggiornare';
  return <section className="panel space-y-3"><div><p className="eyebrow">Qualità dei dati</p><h2 className="section-title mt-1">Fonti e aggiornamento</h2></div>
    <div className="grid gap-2 sm:grid-cols-3"><div className="metric-card"><span>Dati presenti</span><strong>{available}/{items.length}</strong><small>Copertura, non affidabilità del pronostico</small></div><div className="metric-card"><span>Ultimo recupero</span><strong className="text-base">{freshness}</strong><small>{fetchedAtMs!==null&&Number.isFinite(fetchedAtMs)?new Date(fetchedAtMs).toLocaleString('it-IT',{timeZone:'Europe/Rome'}):'Orario non disponibile'}</small></div><div className="metric-card"><span>Fonte principale</span><strong className="text-base">{data.source??'Non identificata'}</strong><small>{data.cache_hit?'Risposta in cache':'Richiesta live'}</small></div></div>
    <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">{items.map(item=><div key={item.key} className="flex items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2.5"><span className="text-xs text-slate-300">{item.label}</span><span className={'text-[11px] font-semibold '+(item.available?'text-emerald-300':'text-amber-300')}>{item.available?'Presente':'Non disponibile'}</span></div>)}</div>
    {(data.coverage?.warnings??[]).length>0&&<details className="rounded-lg border border-slate-800 p-3"><summary className="cursor-pointer text-xs font-semibold text-slate-300">Problemi tecnici ({data.coverage!.warnings!.length})</summary><ul className="mt-2 list-disc space-y-1 pl-4 text-xs text-slate-400">{data.coverage!.warnings!.map((w:string,i:number)=><li key={i}>{w}</li>)}</ul></details>}
  </section>;
}

function FormationBoard({team}:{team:any}){
  const players=Array.isArray(team?.startXI)?team.startXI:[];
  const formation=String(team?.formation??'');
  const lineCounts=formation.match(/^\d+(?:-\d+)*$/)?formation.split('-').map(Number):[];
  const group=(p:any)=>{const pos=String(p?.position??'').toUpperCase();const n=Number(p?.position);if(pos==='G'||pos.includes('GOAL')||n===1)return 'GK';if(pos.includes('DEF')||pos==='D'||n===2)return 'DEF';if(pos.includes('MID')||pos==='M'||n===3)return 'MID';if(pos.includes('ATT')||pos==='F'||pos==='FW'||n===4)return 'ATT';const y=Number(p?.pitch_y);return Number.isFinite(y)?(y<25?'GK':y<50?'DEF':y<75?'MID':'ATT'):'';};
  const groups:Record<string,any[]>={GK:[],DEF:[],MID:[],ATT:[]};
  players.forEach((p:any)=>{const key=group(p);if(key)groups[key].push(p)});
  const rows=lineCounts.length?['GK',...lineCounts.map((_,i)=>['DEF','MID','ATT'][i]??'ATT')]:['GK','DEF','MID','ATT'];
  return <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3 sm:p-4">
    <div className="mb-3 flex flex-wrap items-center justify-between gap-2"><div><div className="font-semibold text-white">{team?.team??'Squadra'}</div><div className="text-xs text-slate-500">{team?.coach?`Allenatore: ${team.coach} · `:''}{team?.confirmed?'Formazione ufficiale':'Formazione prevista'}</div></div><div className="text-lg font-bold text-cyan-300">{formation||'Modulo n/d'}</div></div>
    {players.length===0?<p className="py-8 text-center text-sm text-slate-500">Nessun undici iniziale restituito dalla fonte.</p>:<div className="relative overflow-hidden rounded-lg border border-emerald-800/70 bg-gradient-to-b from-emerald-950 to-green-950 p-3">
      <div className="pointer-events-none absolute inset-3 rounded border border-white/25"/><div className="pointer-events-none absolute left-3 right-3 top-1/2 border-t border-white/25"/><div className="pointer-events-none absolute left-1/2 top-1/2 h-20 w-20 -translate-x-1/2 -translate-y-1/2 rounded-full border border-white/25"/>
      <div className="relative flex min-h-[310px] flex-col justify-around gap-3 py-2">{rows.map(key=><div key={key} className="flex items-center justify-center gap-1 sm:gap-3">{groups[key].length?groups[key].map((p:any,i:number)=><div key={p.name??i} className="flex min-w-0 flex-1 flex-col items-center text-center" title={p.name??''}><div className="grid h-8 w-8 place-items-center rounded-full border border-white/70 bg-slate-950/90 text-[10px] font-bold text-white shadow sm:h-9 sm:w-9">{p.number??'•'}</div><span className="mt-1 max-w-full truncate rounded bg-slate-950/70 px-1.5 py-0.5 text-[10px] font-medium text-white sm:text-xs">{p.name??'Giocatore n/d'}</span></div>):<div className="py-2 text-[10px] text-white/40">{key==='GK'?'Portiere':key==='DEF'?'Difesa':key==='MID'?'Centrocampo':'Attacco'}</div>}</div>)}</div>
    </div>}
    <div className="mt-3 flex flex-wrap gap-2 text-[11px] text-slate-400"><span>{players.length} titolari ricevuti</span><span>·</span><span>{team?.substitutes?.length??0} riserve</span></div>
    {(team?.substitutes??[]).length>0&&<details className="mt-2"><summary className="cursor-pointer text-xs text-cyan-300">Panchina ({team.substitutes.length})</summary><div className="mt-2 flex flex-wrap gap-2">{team.substitutes.map((p:any,i:number)=><span key={p.name??i} className="rounded bg-slate-900 px-2 py-1 text-xs text-slate-300">{p.number??''} {p.name??'Giocatore'}</span>)}</div></details>}
  </div>;
}

const Dossier = () => {
  const [searchParams] = useSearchParams();
  const requestedMatchId = Number(searchParams.get('matchId'));
  const validRequestedMatchId = Number.isSafeInteger(requestedMatchId) && requestedMatchId > 0 ? requestedMatchId : null;
  const autoLoadAttempted = useRef(false);
  const [matches, setMatches] = useState<MatchItem[]>([]);
  const [selectedId, setSelectedId] = useState<number | ''>(() => validRequestedMatchId ?? '');
  const [data, setData] = useState<Dossier | null>(null);
  const [loadingMatches, setLoadingMatches] = useState(true);
  const [loading, setLoading] = useState(false);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [error, setError] = useState('');
  const [matchSearch, setMatchSearch] = useState('');
  const [competitionFilter, setCompetitionFilter] = useState('ALL');

  useEffect(() => {
    getCalendar(14).then(response => {
      const list = (response.data.items ?? []) as MatchItem[];
      setMatches(list);
      if (list.length) {
        const requestedMatch = validRequestedMatchId ? list.find(match => match.id === validRequestedMatchId) : undefined;
        setSelectedId(requestedMatch?.id ?? list[0].id);
        if (validRequestedMatchId && !requestedMatch) setError('La partita richiesta non è più presente nel calendario disponibile. Selezionane un’altra.');
      }
      if (response.data?.data_mode === 'STALE_CACHE') setError(response.data.warning ?? 'Calendario locale non aggiornato dal provider.');
    }).catch(error => {
      setError(error?.response?.data?.detail ?? 'Calendario non raggiungibile.');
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
  useEffect(() => {
    if (loadingMatches || !validRequestedMatchId || !matches.some(match => match.id === validRequestedMatchId)) return;
    if (selectedId !== validRequestedMatchId) {
      autoLoadAttempted.current = false;
      setSelectedId(validRequestedMatchId);
      setData(null);
      setError('');
    }
  }, [loadingMatches, validRequestedMatchId, matches, selectedId]);

  const selected = useMemo(() => matches.find(match => match.id === selectedId), [matches, selectedId]);
  const coverageItems = useMemo(() => {
    if (!data?.coverage) return [];
    const labels: Record<string, string> = {
      team_statistics: 'Statistiche stagionali',
      standings: 'Classifica',
      head_to_head: 'Scontri diretti',
      injuries: 'Indisponibili',
      lineups: 'Formazioni ufficiali',
      recent_form: data.fallback?.active ? 'Forma recente da risultati (ultime 5/10)' : 'Forma ultime 10 partite',
      xg: 'Expected goals (xG)',
    };
    return Object.entries(labels).map(([key, label]) => ({
      key, label, available: data.coverage?.[key] === true,
    }));
  }, [data]);
  const coverageCount = coverageItems.filter(item => item.available).length;
  const coveragePercent = coverageItems.length ? Math.round(coverageCount / coverageItems.length * 100) : 0;
  const fallbackHomeResults = data?.recent_form?.home?.matches?.length ?? 0;
  const fallbackAwayResults = data?.recent_form?.away?.matches?.length ?? 0;

  const loadDossier = async () => {
    if (!selectedId) return;
    setLoading(true); setElapsedSeconds(0); setError(''); setData(null);
    try {
      const dossierResult = await getPreMatchDossier(Number(selectedId)).then(value => ({ status: 'fulfilled' as const, value }), reason => ({ status: 'rejected' as const, reason }));
      if (dossierResult.status === 'fulfilled') {
        setData(dossierResult.value.data);
      } else {
        const dossierError = dossierResult.reason as any;
        setError((dossierError?.code === 'ECONNABORTED' || dossierError?.code === 'ETIMEDOUT' ? 'La richiesta ha superato il tempo massimo di attesa. Il provider potrebbe essere lento o non rispondere: riprova tra poco. Non è stato generato un dossier parziale.' : dossierError?.response?.status === 401 ? 'Sessione scaduta o non valida. Esci e accedi nuovamente.' : dossierError?.response?.status === 403 ? 'Richiesta bloccata dal controllo di sicurezza del backend. Verifica l’origine autorizzata.' : dossierError?.response?.data?.detail ?? (dossierError?.message === 'Network Error' ? 'Connessione al backend non riuscita: controlla rete, CORS e stato Render.' : dossierError?.message)) ?? 'Dossier sportivo non disponibile.');
      }
    } finally { setLoading(false); }
  };


  useEffect(() => {
    if (!loading) { setElapsedSeconds(0); return; }
    const startedAt = Date.now();
    const timer = window.setInterval(() => setElapsedSeconds(Math.floor((Date.now() - startedAt) / 1000)), 1000);
    return () => window.clearInterval(timer);
  }, [loading]);

  useEffect(() => {
    if (loadingMatches || !validRequestedMatchId || selectedId !== validRequestedMatchId || autoLoadAttempted.current) return;
    if (!matches.some(match => match.id === validRequestedMatchId)) return;
    autoLoadAttempted.current = true;
    void loadDossier();
  }, [loadingMatches, validRequestedMatchId, selectedId, matches]);

  return <div className="space-y-5">
    <div><a href="#/matches" className="text-xs font-semibold text-cyan-300 hover:text-cyan-200">← Torna al centro partite</a></div>
    <header className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
      <div><p className="eyebrow">Analisi partita · su richiesta</p><h1 className="page-title">Analisi della partita</h1><p className="mt-2 max-w-3xl text-sm text-slate-400">Una scheda ordinata per capire forma, rendimento casa/trasferta e copertura delle informazioni disponibili. Classifiche, precedenti, indisponibili e formazioni compaiono solo quando la fonte restituisce dati verificabili.</p></div>
      <div className="rounded-xl border border-emerald-900/60 bg-emerald-950/20 px-4 py-3 text-xs text-emerald-200">Richiesta manuale · cache 6 ore · massimo 7 dossier al giorno per istanza</div>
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
        <button className="btn-primary" onClick={() => void loadDossier()} disabled={!selectedId || loading || loadingMatches}>{loading ? 'Analisi in corso…' : 'Genera dossier prepartita'}</button>
      </div>
      {selected && <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl bg-slate-950/70 p-4"><div><div className="text-xs text-slate-500">{selected.competition ?? 'Competizione'} · {dateTime(selected.kickoff)}</div><div className="mt-1 text-lg font-bold text-white">{selected.home_team} <span className="text-slate-500">vs</span> {selected.away_team}</div></div><div className="text-xs text-slate-500">ID calendario: {selected.id}</div></div>}
    </section>

    {error && <div role="alert" className="rounded-xl border border-amber-800 bg-amber-950/30 p-4 text-sm text-amber-200">{error}</div>}
    <section className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/40 p-4">
      <div><h2 className="text-sm font-semibold text-white">Quote della partita</h2><p className="mt-1 text-xs text-slate-500">Le quotazioni non vengono richieste automaticamente aprendo il dossier, per evitare chiamate duplicate al provider. Consulta il Centro Quote per aggiornare il feed.</p></div>
      <a href="#/quotes?view=board" className="shrink-0 rounded-lg border border-cyan-800/70 px-3 py-2 text-xs font-semibold text-cyan-300 hover:bg-cyan-950/30">Apri Centro Quote →</a>
    </section>

    {!data && !loading && <section className="panel"><h2 className="section-title">Informazioni sportive</h2><p className="mt-2 text-sm text-slate-400">Scegli una partita e premi “Genera dossier”. Per proteggere i piani gratuiti, le fonti vengono interrogate soltanto su richiesta.</p></section>}
    {loading && <section className="panel space-y-4" aria-live="polite">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div><p className="eyebrow">Richiesta al provider</p><h2 className="section-title mt-1">Stiamo preparando il dossier</h2><p className="mt-1 text-sm text-slate-400">Stiamo interrogando le fonti disponibili; se la fonte principale non risponde, proveremo il fallback gratuito.</p></div>
          <div className="rounded-xl border border-cyan-900/60 bg-cyan-950/20 px-4 py-3 text-right"><div className="text-xs text-slate-400">Tempo trascorso</div><div className="font-mono text-2xl font-bold tabular-nums text-cyan-300">{String(Math.floor(elapsedSeconds / 60)).padStart(2, '0')}:{String(elapsedSeconds % 60).padStart(2, '0')}</div></div>
        </div>
        <div className="h-2 overflow-hidden rounded-full bg-slate-800"><div className="h-full animate-pulse rounded-full bg-cyan-400 transition-all" style={{ width: `${Math.min(92, 12 + elapsedSeconds * 1.3)}%` }} /></div>
        <div className="grid gap-2 sm:grid-cols-3">
          <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3"><div className="text-xs text-slate-500">1 · Partita</div><div className="mt-1 text-sm text-white">Verifica fixture</div></div>
          <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3"><div className="text-xs text-slate-500">2 · Squadre</div><div className="mt-1 text-sm text-white">Statistiche e forma</div></div>
          <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3"><div className="text-xs text-slate-500">3 · Contesto</div><div className="mt-1 text-sm text-white">Classifica e disponibilità</div></div>
        </div>
        <p className="text-xs text-slate-500">La barra è un indicatore visivo del tempo, non una percentuale tecnica delle chiamate completate. Il provider restituisce il risultato al termine della richiesta.</p>
        {elapsedSeconds >= 35 && <p className="rounded-lg border border-amber-900/60 bg-amber-950/20 p-3 text-sm text-amber-200">Il recupero sta richiedendo più tempo del normale. Puoi attendere ancora: se il server supera il timeout, mostreremo un messaggio e potrai riprovare.</p>}
      </section>}
    {data && <div className="space-y-4">
      {data.fallback?.active && <section className="panel border-amber-900/50 bg-amber-950/15 space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2"><strong className="text-amber-200">Dossier parziale · modalità di continuità</strong><span className="text-xs text-amber-300">Fonte alternativa: {data.fallback.provider ?? 'football-data.org'}</span></div>
        <p className="text-sm text-slate-300">API-Football non è disponibile. La fonte alternativa ha restituito classifica e risultati conclusi recenti: {selected?.home_team ?? 'Casa'} ({fallbackHomeResults} gare) e {selected?.away_team ?? 'Trasferta'} ({fallbackAwayResults} gare). I risultati disponibili sono consultabili qui sotto, non soltanto come forma W-D-L. Statistiche avanzate, xG, infortuni e formazioni non sono forniti da questa fonte. Nessun dato mancante è stato stimato.</p>
        {data.fallback.reason && <p className="text-xs text-slate-500">Motivo del passaggio: {data.fallback.reason}</p>}
      </section>}
      <section className="panel space-y-3">
        <div><h2 className="section-title">Riepilogo rapido</h2><p className="mt-1 text-xs leading-5 text-slate-500">Prima di leggere i dettagli: la disponibilità delle informazioni non equivale a una previsione. Dati assenti non significano assenza di problemi o rosa completa.</p></div>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <div className="panel"><div className="text-xs text-slate-500">Competizione</div><div className="mt-2 font-semibold text-white">{data.fixture?.league ?? 'n/d'}</div><div className="text-xs text-slate-500">Stagione {data.fixture?.season ?? 'n/d'}</div></div>
        <div className="panel"><div className="text-xs text-slate-500">Precedenti trovati</div><div className="mt-2 text-2xl font-bold text-white">{data.fallback?.active ? 'n/d' : data.head_to_head?.length ?? 0}</div><div className="text-xs text-slate-500">Ultimi incontri diretti restituiti</div></div>
        <div className="panel"><div className="text-xs text-slate-500">Indisponibili / dubbi</div><div className="mt-2 text-lg font-bold text-white">{data.injuries?.status === "reported" ? `${data.injuries.count ?? 0} segnalazioni` : data.injuries?.status === "no_records_returned" ? "Nessun dato restituito" : "Non disponibile"}</div><div className="text-xs text-slate-500">Non equivale a rosa completa</div></div>
        <div className="panel"><div className="text-xs text-slate-500">Formazioni pubblicate</div><div className="mt-2 text-2xl font-bold text-white">{data.lineups?.status === 'available' ? 'Entrambe' : data.lineups?.status === 'partial' ? 'Parziali' : 'Non disponibili'}</div><div className="text-xs text-slate-500">Non sono probabili formazioni</div></div>
      </div></section>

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
        <p className="text-[11px] text-slate-500">Fonte: {data.source ?? 'n/d'} · {data.cache_hit ? 'Risposta da cache' : 'Risposta appena acquisita'} · aggiornato {dateTime(data.fetched_at)}.</p>
      </section>

      <section className="panel space-y-4">
        <h2 className="section-title">Approfondimenti</h2>
      <details className="panel">
        <summary className="cursor-pointer font-semibold text-white">Analisi approfondita · risultati, gol e andamento recente</summary>
        <div className="mt-4 space-y-4">
          <RecentResultsTimeline data={data} homeName={selected?.home_team ?? 'Casa'} awayName={selected?.away_team ?? 'Trasferta'}/>
          <GoalBands data={data} homeName={selected?.home_team ?? 'Casa'} awayName={selected?.away_team ?? 'Trasferta'}/>
          {!data.fallback?.active && <SeasonalVsRecent data={data} homeName={selected?.home_team ?? 'Casa'} awayName={selected?.away_team ?? 'Trasferta'}/>}
        </div>
      </details>
      {!data.fallback?.active && <EvidenceSummary data={data} homeName={selected?.home_team ?? 'Casa'} awayName={selected?.away_team ?? 'Trasferta'}/>} 
      <SourceRegister data={data}/>
      <section className="panel space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div><p className="eyebrow">Ricerca gratuita esterna</p><h2 className="section-title mt-1">Notizie, probabili formazioni e statistiche</h2></div>
          <span className="pill-neutral">{data.editorial_research?.items?.length ?? 0} articoli trovati</span>
        </div>
        <p className="text-xs leading-5 text-slate-400">Feed RSS pubblico di Google News, senza API key, più ricerche mirate su fonti editoriali. Gli articoli non sono formazioni verificate: controlla sempre autore, data e contenuto originale.</p>
        {(data.editorial_research?.items ?? []).length > 0 ? <div className="space-y-2">
          {data.editorial_research!.items!.map((item,index) => <a key={item.url + index} href={item.url} target="_blank" rel="noreferrer" className="block rounded-lg border border-slate-800 bg-slate-950/60 p-3 hover:border-cyan-800">
            <div className="flex flex-wrap items-center justify-between gap-2"><span className="text-[11px] font-semibold text-cyan-300">{item.publisher ?? 'Fonte editoriale'}</span><span className="text-[11px] text-slate-500">{item.published_at ? dateTime(item.published_at ?? undefined) : 'Data non indicata'}</span></div>
            <div className="mt-1 text-sm font-medium text-slate-200">{item.title}</div>
          </a>)}
        </div> : <p className="rounded-lg border border-slate-800 p-3 text-sm text-slate-500">Nessun titolo RSS disponibile in questo momento. Puoi comunque aprire le ricerche mirate qui sotto.</p>}
        <div className="grid gap-2 sm:grid-cols-2">
          {(data.editorial_research?.sources ?? []).map(source => <a key={source.name} href={source.url} target="_blank" rel="noreferrer" className="rounded-lg border border-slate-800 p-3 hover:border-cyan-800">
            <div className="text-sm font-semibold text-slate-200">{source.name} <span className="text-cyan-300">↗</span></div><div className="mt-1 text-xs text-slate-500">{source.topic}</div>
          </a>)}
        </div>
        {data.xg_data?.teams && <div className="rounded-xl border border-cyan-900/50 bg-slate-950/60 p-3">
          <div className="flex flex-wrap items-center justify-between gap-2"><div className="text-sm font-semibold text-slate-100">xG e xGA recenti · {data.xg_data.source ?? 'provider'}</div><span className="text-[11px] text-slate-500">Ultime partite concluse · non è una previsione</span></div>
          <div className="mt-3 grid gap-2 sm:grid-cols-2">
            {(['home','away'] as const).map(side => {
              const team = data.xg_data?.teams?.[side];
              return <div key={side} className="rounded-lg border border-slate-800 p-3">
                <div className="text-sm font-medium text-slate-200">{team?.team ?? (side === 'home' ? selected?.home_team : selected?.away_team)}</div>
                <div className="mt-1 text-[11px] text-slate-500">Campione: {team?.matches_available ?? 0}/{team?.sample_requested ?? 5} partite</div>
                <div className="mt-2 grid grid-cols-2 gap-2">
                  <div><div className="text-[11px] text-slate-500">xG medio creato</div><div className="text-lg font-bold text-cyan-300">{team?.avg_xg_for == null ? '—' : team.avg_xg_for.toFixed(2)}</div></div>
                  <div><div className="text-[11px] text-slate-500">xG medio concesso</div><div className="text-lg font-bold text-slate-200">{team?.avg_xg_against == null ? '—' : team.avg_xg_against.toFixed(2)}</div></div>
                </div>
                {(team?.matches ?? []).length > 0 && <details className="mt-2"><summary className="cursor-pointer text-xs text-cyan-300">Partite del campione</summary><div className="mt-2 space-y-1">{team!.matches!.map((match,index) => <div key={index} className="flex items-center justify-between gap-2 border-b border-slate-800 py-1 text-xs"><span className="truncate text-slate-400">{match.date ? new Date(match.date).toLocaleDateString('it-IT') : '—'} · {match.opponent ?? 'Avversario n/d'}</span><span className="shrink-0 text-slate-200">{match.xg_for?.toFixed(2) ?? '—'} / {match.xg_against?.toFixed(2) ?? '—'}</span></div>)}</div></details>}
              </div>;
            })}
          </div>
          <p className="mt-2 text-[11px] text-slate-500">{data.xg_data.note}</p>
        </div>}
        {data.pitchapi?.status === 'not_configured' && <div className="rounded-lg border border-amber-900/50 bg-amber-950/20 p-3 text-xs text-amber-200">Per attivare xG e formazioni probabili gratuite, configura PITCHAPI_API_KEY nel backend Render. <a className="underline" href="https://pitchapi.dev/free-football-api" target="_blank" rel="noreferrer">Ottieni la chiave gratuita</a> (senza carta di credito).</div>}
        {data.pitchapi?.warning && <p className="text-xs text-amber-300">{data.pitchapi.warning}</p>}
        <div className="border-t border-slate-800 pt-3">
          <div className="text-xs font-semibold text-slate-300">Esplora xG e statistiche avanzate</div>
          <div className="mt-2 flex flex-wrap gap-2">{(data.editorial_research?.statistics_sources ?? []).map(source => <a key={source.name} href={source.url} target="_blank" rel="noreferrer" className="rounded-md border border-slate-700 px-3 py-2 text-xs text-cyan-300 hover:bg-slate-900">{source.name} ↗</a>)}</div>
          <p className="mt-2 text-[11px] text-slate-500">Questi collegamenti consentono la consultazione manuale. Non vengono importati valori xG da endpoint non ufficiali o da servizi con API a pagamento.</p>
        </div>
        {data.editorial_research?.warning && <p className="text-xs text-amber-300">{data.editorial_research.warning}</p>}
        <p className="text-[11px] text-slate-500">{data.editorial_research?.note ?? "Fonti esterne da verificare prima di considerare un'informazione attendibile."}</p>
      </section>
      <section className="panel space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2"><div><p className="eyebrow">Contesto partita</p><h2 className="section-title mt-1">Dettagli dell'incontro</h2></div><span className="pill-neutral">Fonte: {data.source ?? 'n/d'}</span></div>
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
          {[['Stadio', data.fixture?.venue], ['Città', data.fixture?.city], ['Arbitro', data.fixture?.referee], ['Stato provider', data.fixture?.status]].map(([label, value]) => <div key={label} className="rounded-lg border border-slate-800 bg-slate-950/60 p-3"><div className="text-[11px] text-slate-500">{label}</div><div className="mt-1 text-sm font-medium text-slate-200">{value || 'Non comunicato'}</div></div>)}
        </div>
      </section>
      {(data.recent_form?.home?.available || data.recent_form?.away?.available) && <ComparativeAnalysis data={data} homeName={selected?.home_team ?? 'Casa'} awayName={selected?.away_team ?? 'Trasferta'}/>}
      {!data.fallback?.active && <section className="panel space-y-3"><div><h2 className="section-title">Rendimento casa / trasferta</h2><p className="mt-1 text-xs text-slate-500">Confronto descrittivo: rendimento casalingo della squadra di casa e rendimento esterno della squadra ospite. Dati stagionali del provider, non previsioni.</p></div><div className="grid gap-3 lg:grid-cols-2"><VenueSplitGrid title={selected?.home_team ?? 'Squadra di casa'} data={data.team_statistics?.home} venue="home"/><VenueSplitGrid title={selected?.away_team ?? 'Squadra ospite'} data={data.team_statistics?.away} venue="away"/></div></section>}
      <details className="panel">
        <summary className="cursor-pointer list-none font-semibold text-white">Approfondisci · Statistiche stagionali</summary>
        <div className="mt-4"><div className="flex flex-wrap items-center justify-between gap-2"><h2 className="section-title">Statistiche stagionali</h2><span className="text-xs text-slate-500">Fonte: {data.source ?? 'n/d'} · {data.cache_hit ? 'cache' : 'richiesta live'}</span></div><div className="grid gap-3 lg:grid-cols-2"><StatGrid title={selected?.home_team ?? 'Casa'} data={data.team_statistics?.home}/><StatGrid title={selected?.away_team ?? 'Trasferta'} data={data.team_statistics?.away}/></div></div>
      </details>

      <section className="panel space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2"><div><p className="eyebrow">Rendimento recente</p><h2 className="section-title mt-1">{data.fallback?.active ? 'Forma recente ricostruita dai risultati conclusi' : 'Confronto forma ultime 5 e 10 partite'}</h2></div><span className="text-xs text-slate-500">{data.fallback?.active ? 'Risultati conclusi della stessa competizione · dati e punteggi effettivi' : 'Solo gare concluse · API-Football'}</span></div>
        <div className="grid gap-3 lg:grid-cols-2">
          {([['home', selected?.home_team ?? 'Casa'], ['away', selected?.away_team ?? 'Trasferta']] as [string,string][]).map(([side,teamName]) => {
            const form = data.recent_form?.[side];
            const five = form?.last_5;
            const ten = form?.last_10;
            return <div key={side} className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
              <div className="flex flex-wrap items-center justify-between gap-2"><h3 className="font-semibold text-white">{teamName}</h3><span className="text-xs text-slate-500">{ten?.played ?? 'n/d'} gare trovate</span></div>
              {form?.available ? <>
                <div className="mt-3 grid grid-cols-2 gap-2">
                  {([['Ultime 5',five],['Ultime 10',ten]] as [string,any][]).map(([label,stats]) => <div key={label} className="rounded-lg bg-slate-900 p-3">
                    <div className="text-xs text-slate-500">{label} · W-D-L</div>
                    <div className="mt-1 text-lg font-bold text-white">{!stats?.played ? 'n/d' : `${stats?.wins ?? 0}-${stats?.draws ?? 0}-${stats?.losses ?? 0}`}</div>
                    <div className="mt-1 font-mono text-sm tracking-widest text-cyan-300">{stats?.form || '—'}</div>
                    <div className="mt-1 text-[11px] text-slate-500">{stats?.points == null ? 'n/d' : `${stats.points} punti`} · {stats?.goals_for == null ? 'n/d' : stats.goals_for} GF / {stats?.goals_against == null ? 'n/d' : stats.goals_against} GS</div>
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

      <details className="panel">
        <summary className="cursor-pointer list-none font-semibold text-white">Approfondisci · Classifica</summary>
        <div className="mt-4"><div className="flex flex-wrap items-center justify-between gap-2"><h2 className="section-title">Classifica del campionato</h2><span className="text-xs text-slate-500">Stagione {data.fixture?.season ?? 'n/d'} · {data.source ?? 'n/d'}</span></div>{(data.standings ?? []).length ? <div className="mt-3 overflow-x-auto"><table className="w-full min-w-[720px] text-xs"><thead className="border-b border-slate-700 text-slate-500"><tr><th className="px-2 py-2 text-left">#</th><th className="px-2 py-2 text-left">Squadra</th><th className="px-2 py-2">PG</th><th className="px-2 py-2">V</th><th className="px-2 py-2">N</th><th className="px-2 py-2">P</th><th className="px-2 py-2">GF-GS</th><th className="px-2 py-2">DR</th><th className="px-2 py-2">PT</th><th className="px-2 py-2">Forma</th></tr></thead><tbody>{data.standings!.map((row:any,index:number) => <tr key={row.rank ?? index} className={row.team === selected?.home_team || row.team === selected?.away_team ? 'border-b border-slate-800 bg-cyan-950/30' : 'border-b border-slate-800/70'}><td className="px-2 py-2 text-slate-500">{row.rank ?? '—'}</td><td className="px-2 py-2 font-medium text-slate-200">{row.team ?? '—'}</td><td className="px-2 py-2 text-center">{row.played ?? '—'}</td><td className="px-2 py-2 text-center">{row.won ?? '—'}</td><td className="px-2 py-2 text-center">{row.drawn ?? '—'}</td><td className="px-2 py-2 text-center">{row.lost ?? '—'}</td><td className="px-2 py-2 text-center">{row.goals_for ?? '—'}-{row.goals_against ?? '—'}</td><td className="px-2 py-2 text-center">{row.goal_difference ?? '—'}</td><td className="px-2 py-2 text-center font-bold text-white">{row.points ?? '—'}</td><td className="px-2 py-2 font-mono text-cyan-300">{row.form ?? 'n/d'}</td></tr>)}</tbody></table></div> : <p className="mt-2 text-sm text-slate-500">Classifica non restituita per questa competizione o stagione.</p>}</div>
      </details>

      <details className="panel">
        <summary className="cursor-pointer list-none font-semibold text-white">Approfondisci · Indisponibili e dubbi</summary>
        <div className="mt-4"><h2 className="section-title">Indisponibili e giocatori in dubbio</h2>{(data.injuries?.items ?? []).length ? <div className="mt-3 space-y-2">{data.injuries!.items!.map((item:any,index:number) => <div key={index} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 p-3"><div><div className="font-medium text-slate-200">{item.player ?? 'Giocatore n/d'}</div><div className="text-xs text-slate-500">{item.team ?? 'Squadra n/d'} · {item.reason ?? 'Motivazione non specificata'}</div></div><span className="text-xs text-amber-300">{item.status === 'questionable' ? 'In dubbio' : 'Indisponibile'}</span></div>)}</div> : <p className="mt-2 text-sm text-slate-500">{data.injuries?.note ?? 'Il provider non ha restituito segnalazioni verificabili. Non equivale a conferma che entrambe le rose siano al completo.'}</p>}</div>
      </details>

      <details className="panel">
        <summary className="cursor-pointer list-none font-semibold text-white">Approfondisci · Formazioni probabili e ufficiali</summary>
        <div className="mt-4"><div className="flex flex-wrap items-center justify-between gap-2"><h2 className="section-title">Formazioni e moduli</h2><span className="text-xs text-slate-500">{data.lineups?.status === 'available' ? 'Ufficiali per entrambe' : data.lineups?.status === 'predicted' ? 'Probabili · da confermare' : data.lineups?.status === 'mixed' ? 'Una ufficiale · una probabile' : data.lineups?.status === 'partial' ? 'Disponibili per una squadra' : data.lineups?.status === 'unavailable' ? 'Fonte non disponibile' : 'Non restituite dal provider'}</span></div><p className="mt-2 text-xs text-slate-500">{data.lineups?.note}</p><div className="mt-3 grid gap-3 lg:grid-cols-2">{Object.values(data.lineups?.teams ?? {}).map((team:any,index:number) => <div key={index} className="rounded-xl border border-slate-800 bg-slate-950/60 p-4"><div className="flex justify-between gap-2"><strong className="text-white">{team.team}</strong><div className="flex items-center gap-2"><span className="text-cyan-300">{team.formation ?? 'Modulo n/d'}</span>{typeof team.confirmed === 'boolean' && <span className="pill-neutral">{team.confirmed ? 'Ufficiale' : 'Probabile'}</span>}</div></div><div className="mt-1 text-xs text-slate-500">Allenatore: {team.coach ?? 'n/d'}</div><div className="mt-3 grid grid-cols-2 gap-2">{(team.startXI ?? []).map((p:any,i:number) => <div key={i} className="rounded bg-slate-900 px-2 py-1 text-xs text-slate-300">{p.number ?? ''} {p.name ?? 'n/d'} <span className="text-slate-500">{p.position ?? ''}</span></div>)}</div></div>)}</div></div>
      </details>

      <details className="panel">
        <summary className="cursor-pointer list-none font-semibold text-white">Approfondisci · Precedenti diretti</summary>
        <div className="mt-4"><h2 className="section-title">Precedenti diretti</h2>{(data.head_to_head ?? []).length ? <div className="mt-3 overflow-x-auto"><table className="w-full text-sm"><thead className="text-xs text-slate-500"><tr><th className="py-2 text-left">Data</th><th className="py-2 text-left">Partita</th><th className="py-2 text-right">Risultato</th></tr></thead><tbody>{data.head_to_head!.map((item:any,index:number) => <tr key={index} className="border-t border-slate-800"><td className="py-2 text-slate-400">{item.date ? new Date(item.date).toLocaleDateString('it-IT') : '—'}</td><td className="py-2 text-slate-200">{item.home} – {item.away}</td><td className="py-2 text-right font-semibold text-white">{item.home_goals ?? '—'} – {item.away_goals ?? '—'}</td></tr>)}</tbody></table></div> : <p className="mt-2 text-sm text-slate-500">Precedenti non restituiti per questa partita.</p>}</div>
      </details>

      <details className="panel">
        <summary className="cursor-pointer list-none font-semibold text-white">Approfondisci · Dettagli sulle fonti</summary>
        <div className="mt-4"><h2 className="section-title">Note sulla fonte</h2><p className="mt-2 text-xs leading-5 text-slate-400">{data.notice}</p><p className="mt-2 text-xs text-slate-500">La copertura varia in base alla competizione e alla partita. I dati sono descrittivi e non costituiscono pronostici, indicazioni di puntata o garanzie di accuratezza.</p></div>
      </details>
      </section>
    </div>}
  </div>;
};

export default Dossier;
