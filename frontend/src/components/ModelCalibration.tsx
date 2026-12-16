import React, { useCallback, useEffect, useState } from 'react';
import { getTopFiveModelCalibration } from '../services/api';

const ModelCalibration = () => {
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(async () => {
    setBusy(true); setError('');
    try { const response = await getTopFiveModelCalibration(); setData(response.data); }
    catch (err: any) { setError(err?.response?.data?.detail || 'Metriche di calibrazione non disponibili.'); }
    finally { setBusy(false); }
  }, []);

  useEffect(() => { refresh(); }, [refresh]);
  const fmt = (value: any, digits = 4) => value == null ? '—' : Number(value).toFixed(digits);
  const statusLabel = (status: string) => status === 'evaluated' ? 'Validazione disponibile' : status === 'not_prepared' ? 'Non preparato' : 'Da verificare';

  return <section className="panel space-y-4">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div><p className="eyebrow">Model monitoring</p><h2 className="section-title">Calibrazione per campionato</h2><p className="mt-1 text-xs text-slate-500">Ultima validazione cronologica salvata per ogni lega. Metriche di ricerca, non segnali automatici di scommessa.</p></div>
      <button className="btn-secondary" disabled={busy} onClick={refresh}>{busy ? 'Aggiornamento…' : 'Aggiorna metriche'}</button>
    </div>
    {error && <div role="alert" className="notice-warning">{error}</div>}
    {!data && !error && <div className="empty-state">Caricamento delle metriche…</div>}
    {data && <>
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="metric-card"><span>Campionati valutati</span><strong>{data.evaluated_leagues}/5</strong></div>
        <div className="metric-card"><span>Value Scanner</span><strong>Disabilitato</strong><small>Gate di sicurezza indipendente dalla calibrazione</small></div>
      </div>
      <div className="overflow-x-auto">
        <table className="min-w-full text-left text-sm">
          <thead><tr className="border-b border-slate-700 text-xs text-slate-500"><th className="p-3">Campionato</th><th className="p-3">Test</th><th className="p-3">Log Loss</th><th className="p-3">Brier</th><th className="p-3">Brier Skill</th><th className="p-3">Errore calibrazione</th><th className="p-3">Stato</th></tr></thead>
          <tbody>{(data.leagues || []).map((league:any) => <tr key={league.competition} className="border-b border-slate-800/80">
            <td className="p-3"><strong>{league.name}</strong><small className="block text-xs text-slate-500">{league.competition}</small></td>
            <td className="p-3 tabular-nums">{league.validation?.test_matches_evaluated ?? '—'}</td>
            <td className="p-3 tabular-nums">{fmt(league.validation?.log_loss)}<small className="block text-[10px] text-slate-500">95% CI {fmt(league.validation?.confidence_intervals_95?.log_loss?.lower)}–{fmt(league.validation?.confidence_intervals_95?.log_loss?.upper)}</small></td>
            <td className="p-3 tabular-nums">{fmt(league.validation?.brier_score)}<small className="block text-[10px] text-slate-500">95% CI {fmt(league.validation?.confidence_intervals_95?.brier_score?.lower)}–{fmt(league.validation?.confidence_intervals_95?.brier_score?.upper)}</small></td>
            <td className="p-3 tabular-nums">{fmt(league.validation?.brier_skill_vs_uniform)}</td>
            <td className="p-3 tabular-nums">{fmt(league.validation?.calibration_error)}</td>
            <td className="p-3"><span className="rounded-full border border-slate-700 px-2 py-1 text-xs text-slate-300">{statusLabel(league.status)}</span><small className="mt-1 block text-xs text-slate-500">{league.validation?.cutoff_date || 'Nessuna validazione'}</small></td>
          </tr>)}</tbody>
        </table>
      </div>
      <p className="text-xs leading-5 text-slate-500">{data.leagues?.find((item: any) => item.validation?.uncertainty_note)?.validation?.uncertainty_note}</p>
      <p className="text-xs leading-5 text-slate-500">{data.policy}</p>
    </>}
  </section>;
};

export default ModelCalibration;
