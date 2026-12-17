import React, { FormEvent, useCallback, useEffect, useState } from 'react';
import {
  matchFixtureEvidence, getAvailableResearchFixtures, getPredictionArchive, archivePredictionSnapshot, archiveResearchEvaluation,
  recordPredictionOutcome, getDataQualityOverview, getValidationComparisons,
  runIntelligenceWalkForward, getPerformanceOverview,
} from '../services/api';

const localDateTime = (date: Date) => {
  const offset = date.getTimezoneOffset();
  return new Date(date.getTime() - offset * 60000).toISOString().slice(0, 16);
};
const pct = (value: any) => value == null || !Number.isFinite(Number(value)) ? '—' : Number(value).toFixed(2) + '%';
const num = (value: any) => value == null || !Number.isFinite(Number(value)) ? '—' : Number(value).toLocaleString('it-IT');

const IntelligenceCenter = () => {
  const [quality, setQuality] = useState<any>(null);
  const [performance, setPerformance] = useState<any>(null);
  const [validations, setValidations] = useState<any[]>([]);
  const [predictions, setPredictions] = useState<any[]>([]);
  const [validationCompetition, setValidationCompetition] = useState('SA');
  const [runningValidation, setRunningValidation] = useState(false);
  const [availableFixtures, setAvailableFixtures] = useState<any[]>([]);
  const [fixtureCompetition, setFixtureCompetition] = useState('ALL');
  const [selectedFixtureId, setSelectedFixtureId] = useState('');
  const [lastValidationResult, setLastValidationResult] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const [competition, setCompetition] = useState('SA');
  const [home, setHome] = useState('');
  const [away, setAway] = useState('');
  const [kickoff, setKickoff] = useState(localDateTime(new Date(Date.now() + 86400000)));
  const [matching, setMatching] = useState(false);
  const [matchResult, setMatchResult] = useState<any>(null);

  const [eventId, setEventId] = useState('');
  const [archiveHome, setArchiveHome] = useState('');
  const [archiveAway, setArchiveAway] = useState('');
  const [archiveKickoff, setArchiveKickoff] = useState('');
  const [pHome, setPHome] = useState('0.45');
  const [pDraw, setPDraw] = useState('0.28');
  const [pAway, setPAway] = useState('0.27');
  const [modelName, setModelName] = useState('Dixon-Coles');
  const [modelVersion, setModelVersion] = useState('');
  const [provenance, setProvenance] = useState('');
  const [inputHash, setInputHash] = useState('');
  const [saving, setSaving] = useState(false);
  const [archivingEvaluation, setArchivingEvaluation] = useState(false);
  const [outcomeSource, setOutcomeSource] = useState('football-data.org');
  const [outcomeReference, setOutcomeReference] = useState('');

  const refresh = useCallback(async () => {
    setLoading(true); setError('');
    const results = await Promise.allSettled([
      getDataQualityOverview(), getPerformanceOverview(),
      getValidationComparisons(undefined, 100), getPredictionArchive(undefined, 100),
      getAvailableResearchFixtures(undefined, 21, 150),
    ]);
    const labels = ['qualità dati', 'performance', 'validazioni', 'archivio previsioni', 'fixture disponibili'];
    const failures: string[] = [];
    results.forEach((result, index) => {
      if (result.status === 'fulfilled') {
        if (index === 0) setQuality(result.value.data);
        if (index === 1) setPerformance(result.value.data);
        if (index === 2) setValidations(result.value.data.items || []);
        if (index === 3) setPredictions(result.value.data.items || []);
        if (index === 4) {
          const fixtures = result.value.data.items || [];
          setAvailableFixtures(fixtures);
          setSelectedFixtureId(current => current && fixtures.some((item:any) => String(item.match_id) === current)
            ? current
            : String(fixtures.find((item:any) => item.evaluation_status === 'READY_FOR_RESEARCH')?.match_id || fixtures[0]?.match_id || ''));
        }
      } else failures.push(labels[index]);
    });
    if (failures.length) setError('Sezioni non raggiungibili: ' + failures.join(', ') + '. Le altre informazioni restano disponibili.');
    setLoading(false);
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);

  const runMatch = async (event: FormEvent) => {
    event.preventDefault(); setMatching(true); setMatchResult(null); setError('');
    try {
      const result = await matchFixtureEvidence({
        competition, home_team: home, away_team: away,
        kickoff: new Date(kickoff).toISOString(), window_minutes: 180, limit: 10,
      });
      setMatchResult(result.data);
    } catch (err: any) { setError(err?.response?.data?.detail || 'Matching non disponibile.'); }
    finally { setMatching(false); }
  };

  const savePrediction = async (event: FormEvent) => {
    event.preventDefault(); setSaving(true); setError(''); setNotice('');
    const probabilities = { HOME: Number(pHome), DRAW: Number(pDraw), AWAY: Number(pAway) };
    if (Object.values(probabilities).some(value => !Number.isFinite(value) || value < 0 || value > 1) || Math.abs(probabilities.HOME + probabilities.DRAW + probabilities.AWAY - 1) > 0.001) {
      setError('Le tre probabilità devono essere comprese tra 0 e 1 e sommare a 100%.');
      setSaving(false); return;
    }
    try {
      await archivePredictionSnapshot({
        event_id: eventId, competition, home_team: archiveHome, away_team: archiveAway,
        kickoff: archiveKickoff ? new Date(archiveKickoff).toISOString() : undefined,
        market: '1X2', probabilities, model_name: modelName, model_version: modelVersion,
        data_provenance: provenance.split(',').map(value => value.trim()).filter(Boolean),
        input_hash: inputHash,
      });
      setNotice('Snapshot archiviato. Il record non può essere sovrascritto.');
      await refresh();
    } catch (err: any) { setError(err?.response?.data?.detail || 'Impossibile archiviare la previsione.'); }
    finally { setSaving(false); }
  };

  const archiveLatestEvaluation = async () => {
    const id = Number(selectedFixtureId);
    if (!Number.isInteger(id) || id <= 0) { setError('Seleziona una fixture reale disponibile.'); return; }
    setArchivingEvaluation(true); setError(''); setNotice('');
    try {
      const result = await archiveResearchEvaluation(id);
      setNotice(result.data?.created ? 'Valutazione reale del modello archiviata con provenienza.' : 'La stessa valutazione era già presente: nessun duplicato creato.');
      await refresh();
    } catch (err: any) { setError(err?.response?.data?.detail?.message || err?.response?.data?.detail || 'Valutazione del modello non archiviabile.'); }
    finally { setArchivingEvaluation(false); }
  };

  const runWalkForward = async () => {
    setRunningValidation(true); setError(''); setNotice('');
    try {
      const result = await runIntelligenceWalkForward(validationCompetition, 'all', 4);
      const data = result.data || {};
      setLastValidationResult(data);
      setNotice('Validazione completata e salvata · ' + (data.test_matches_evaluated ?? 0) + ' partite valutate · ' + (data.folds_completed ?? data.fold_results?.length ?? 0) + ' fold. Controlla le metriche e confrontale solo con run omogenee.');
      await refresh();
    } catch (err:any) {
      setError(err?.response?.data?.detail || 'Validazione non eseguibile: verifica prima la copertura storica del campionato selezionato.');
    } finally { setRunningValidation(false); }
  };

  const settlePrediction = async (id: number, actual: string) => {
    if (!outcomeReference.trim()) { setError('Inserisci prima il riferimento verificabile della fonte del risultato.'); return; }
    setError(''); setNotice('');
    try {
      await recordPredictionOutcome(id, { actual_outcome: actual, source: outcomeSource, source_reference: outcomeReference.trim() });
      setNotice('Esito registrato in modo append-only.');
      await refresh();
    } catch (err: any) { setError(err?.response?.data?.detail || 'Impossibile registrare l’esito.'); }
  };

  return <div className="space-y-6">
    <header className="flex flex-wrap items-end justify-between gap-3">
      <div><p className="eyebrow">Research integrity · evidence first</p><h1 className="page-title">Intelligence Center</h1><p className="mt-2 max-w-3xl text-sm leading-6 text-slate-400">Matching delle fixture, archivio predittivo immutabile, qualità delle fonti e misurazione quantitativa. Le metriche compaiono solo quando esistono osservazioni verificabili.</p></div>
      <button className="btn-secondary" onClick={() => void refresh()} disabled={loading}>{loading ? 'Aggiornamento…' : 'Aggiorna dati'}</button>
    </header>
    {error && <div role="alert" className="notice-warning">{error}</div>}
    {notice && <div role="status" className="notice-success">{notice}</div>}

    <nav className="dossier-section-nav" aria-label="Sezioni intelligence"><a href="#intelligence-matching">Matching</a><a href="#intelligence-quality">Qualità dati</a><a href="#intelligence-archive">Archivio</a><a href="#intelligence-validation">Validazione</a><a href="#intelligence-performance">Performance</a></nav>
    <section id="intelligence-matching" className="panel space-y-4">
      <div><h2 className="section-title">1. Fixture Matching Engine</h2><p className="mt-1 text-xs text-slate-500">Confronta campionato, ordine casa/trasferta, identità canoniche e kickoff. Nessuna associazione viene salvata automaticamente.</p></div>
      <form onSubmit={runMatch} className="grid gap-3 md:grid-cols-5">
        <label className="field-label">Campionato<select className="field-input" value={competition} onChange={e=>setCompetition(e.target.value)}>{[['SA','Serie A'],['PL','Premier League'],['BL1','Bundesliga'],['PD','La Liga'],['FL1','Ligue 1']].map(([v,l])=><option value={v} key={v}>{l}</option>)}</select></label>
        <label className="field-label">Casa<input required className="field-input" value={home} onChange={e=>setHome(e.target.value)} placeholder="Inter"/></label>
        <label className="field-label">Trasferta<input required className="field-input" value={away} onChange={e=>setAway(e.target.value)} placeholder="Milan"/></label>
        <label className="field-label">Calcio d'inizio<input required type="datetime-local" className="field-input" value={kickoff} onChange={e=>setKickoff(e.target.value)}/></label>
        <div className="flex items-end"><button className="btn-primary w-full" disabled={matching}>{matching ? 'Verifica…' : 'Verifica fixture'}</button></div>
      </form>
      {matchResult && <div className="rounded-lg border border-slate-700 bg-slate-950/50 p-3">
        <div className="flex flex-wrap items-center justify-between gap-2"><strong className="text-sm text-white">{matchResult.status === 'MATCHED_HIGH_CONFIDENCE' ? 'Corrispondenza univoca' : matchResult.status === 'REVIEW_REQUIRED' ? 'Revisione necessaria' : 'Nessuna corrispondenza'}</strong><span className="text-xs text-slate-400">{matchResult.candidate_count} candidati</span></div>
        {matchResult.candidates?.map((candidate:any)=><div key={candidate.match_id} className="mt-3 border-t border-slate-800 pt-3"><div className="flex flex-wrap justify-between gap-2 text-sm"><span>{candidate.home_team} – {candidate.away_team}</span><strong>{candidate.score}/100</strong></div><p className="mt-1 text-xs text-slate-500">{candidate.competition} · {new Date(candidate.kickoff).toLocaleString('it-IT')} · ID fixture {candidate.match_id}</p><p className="mt-2 text-xs text-slate-400">{candidate.evidence.map((item:any)=>item.field+': '+item.status).join(' · ')}</p></div>)}
        <p className="mt-3 text-xs text-slate-500">{matchResult.policy}</p>
      </div>}
    </section>

    <section id="intelligence-quality" className="panel space-y-4">
      <div><h2 className="section-title">2. Data Quality Center</h2><p className="mt-1 text-xs text-slate-500">Controlli separati per calendario, archivio storico e quote. “Non disponibile” non viene trattato come un dato valido.</p></div>
      {quality ? <>
        {quality.overall_status === 'PARTIAL' && <div role="status" className="rounded-lg border border-amber-800 bg-amber-950/30 p-3 text-sm text-amber-200">Valutazione parziale: alcune dimensioni non dispongono ancora di dati sufficienti. L’assenza di dati non equivale a un controllo superato.</div>}
        {quality.overall_status === 'WARNINGS' && <div role="status" className="rounded-lg border border-amber-800 bg-amber-950/30 p-3 text-sm text-amber-200">Sono presenti anomalie di qualità o aggiornamento. Consulta le singole dimensioni prima di utilizzare i dati.</div>}
        <div className="grid gap-3 sm:grid-cols-3">
          {Object.entries(quality.counts || {}).map(([key,value])=><div key={key} className="metric-card"><span>{key === 'fixtures' ? 'Fixture' : key === 'historical_results' ? 'Risultati storici' : 'Snapshot quote'}</span><strong>{num(value)}</strong></div>)}
        </div>
        <div className="grid gap-2 md:grid-cols-2">
          {quality.dimensions?.map((item:any)=><div key={item.id} className="flex items-center justify-between gap-3 rounded-lg border border-slate-800 bg-slate-950/40 p-3"><div><p className="text-sm text-slate-200">{item.label}</p><p className="mt-1 text-xs text-slate-500">{item.observed == null ? 'Non disponibile' : item.observed + ' / ' + item.total + ' · mancanti/obsoleti: ' + item.missing}</p></div><span className={item.status === 'pass' ? 'text-xs text-emerald-300' : item.status === 'warning' ? 'text-xs text-amber-300' : 'text-xs text-slate-500'}>{item.status === 'pass' ? 'OK' : item.status === 'warning' ? 'Attenzione' : 'N/D'}</span></div>)}
        </div>
        <p className="text-xs text-slate-500">{quality.policy}</p>
      </> : <p className="empty-state">Qualità dati non disponibile.</p>}
    </section>

    <section id="intelligence-archive" className="panel space-y-4">
      <div><h2 className="section-title">3. Prediction Archive</h2><p className="mt-1 text-xs text-slate-500">Snapshot append-only con versione del modello, hash degli input e provenienza. Per l'archiviazione manuale, inserisci esclusivamente probabilità effettivamente prodotte dal modello.</p></div>
      <div className="rounded-lg border border-cyan-900/60 bg-cyan-950/10 p-3">
        <p className="text-sm font-semibold text-slate-100">Acquisizione diretta dal modello</p>
        <p className="mt-1 text-xs text-slate-500">Scegli una partita reale già presente nel calendario. Il backend richiama la valutazione Dixon-Coles effettiva e acquisisce probabilità, run del modello, hash e provenienza: non devi inserire ID o ricopiare probabilità.</p>
        <div className="mt-3 flex flex-wrap items-end gap-2">
          <label className="field-label">Campionato
            <select className="field-input mt-1 min-w-36" value={fixtureCompetition} onChange={e=>{setFixtureCompetition(e.target.value);setSelectedFixtureId('');}}>
              <option value="ALL">Tutti</option><option value="SA">Serie A</option><option value="PL">Premier League</option><option value="BL1">Bundesliga</option><option value="PD">La Liga</option><option value="FL1">Ligue 1</option>
            </select>
          </label>
          <label className="field-label min-w-0 flex-1">Partita reale nel calendario
            <select className="field-input mt-1 w-full" value={selectedFixtureId} onChange={e=>setSelectedFixtureId(e.target.value)}>
              <option value="">Seleziona una fixture…</option>
              {availableFixtures.filter((item:any)=>fixtureCompetition==='ALL'||item.competition===fixtureCompetition).map((item:any)=><option key={item.match_id} value={item.match_id}>{item.competition_label} · {item.home_team} – {item.away_team} · {item.kickoff ? new Date(item.kickoff).toLocaleString('it-IT') : 'orario N/D'} · {item.evaluation_status === 'READY_FOR_RESEARCH' ? 'modello disponibile' : item.evaluation_status === 'MODEL_NOT_TRAINED' ? 'modello non addestrato' : item.evaluation_status === 'MODEL_INVALID' ? 'modello non valido' : 'mappatura da verificare'}</option>)}
            </select>
          </label>
          <button type="button" className="btn-secondary" disabled={archivingEvaluation || !selectedFixtureId || availableFixtures.find((item:any)=>String(item.match_id)===selectedFixtureId)?.evaluation_status !== 'READY_FOR_RESEARCH'} onClick={()=>void archiveLatestEvaluation()}>{archivingEvaluation ? 'Acquisizione…' : 'Archivia valutazione reale'}</button>
        </div>
        <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500">
          <span>{availableFixtures.filter((item:any)=>fixtureCompetition==='ALL'||item.competition===fixtureCompetition).length} fixture nel calendario</span>
          <span>{availableFixtures.filter((item:any)=>(fixtureCompetition==='ALL'||item.competition===fixtureCompetition)&&item.evaluation_status==='READY_FOR_RESEARCH').length} valutabili</span>
          <span>{availableFixtures.filter((item:any)=>(fixtureCompetition==='ALL'||item.competition===fixtureCompetition)&&item.evaluation_status==='MODEL_NOT_TRAINED').length} senza modello dedicato</span>
        </div>
        <p className="mt-1 text-xs text-slate-500">Finestra: prossimi 21 giorni. I modelli sono isolati per campionato; le partite non verificabili restano disabilitate.</p>
      </div>
      <details className="rounded-lg border border-slate-800 p-3"><summary className="cursor-pointer text-xs font-semibold text-slate-300">Archivia uno snapshot manuale (solo se hai già una previsione documentata)</summary>
      <form onSubmit={savePrediction} className="mt-3 grid gap-3 md:grid-cols-3">
        <label className="field-label">ID evento<input required className="field-input" value={eventId} onChange={e=>setEventId(e.target.value)} placeholder="provider-event-id"/></label>
        <label className="field-label">Squadra casa<input required className="field-input" value={archiveHome} onChange={e=>setArchiveHome(e.target.value)}/></label>
        <label className="field-label">Squadra trasferta<input required className="field-input" value={archiveAway} onChange={e=>setArchiveAway(e.target.value)}/></label>
        <label className="field-label">Kickoff<input type="datetime-local" className="field-input" value={archiveKickoff} onChange={e=>setArchiveKickoff(e.target.value)}/></label>
        <label className="field-label">Modello<input required className="field-input" value={modelName} onChange={e=>setModelName(e.target.value)}/></label>
        <label className="field-label">Versione modello<input required className="field-input" value={modelVersion} onChange={e=>setModelVersion(e.target.value)} placeholder="commit / versione"/></label>
        <label className="field-label">Probabilità 1 (casa)<input required type="number" min="0" max="1" step="0.001" className="field-input" value={pHome} onChange={e=>setPHome(e.target.value)}/></label>
        <label className="field-label">Probabilità X (pareggio)<input required type="number" min="0" max="1" step="0.001" className="field-input" value={pDraw} onChange={e=>setPDraw(e.target.value)}/></label>
        <label className="field-label">Probabilità 2 (trasferta)<input required type="number" min="0" max="1" step="0.001" className="field-input" value={pAway} onChange={e=>setPAway(e.target.value)}/></label>
        <label className="field-label md:col-span-2">Provenienza dati (separa con virgole)<input required className="field-input" value={provenance} onChange={e=>setProvenance(e.target.value)} placeholder="historical_model_run:12, fixture_feed:football-data.org"/></label>
        <label className="field-label">Hash input SHA-256<input required minLength={64} maxLength={64} className="field-input" value={inputHash} onChange={e=>setInputHash(e.target.value)} placeholder="hash del dataset usato"/></label>
        <div className="md:col-span-3 flex flex-wrap items-center justify-between gap-2"><p className="text-xs text-slate-500">Somma probabilità: {(Number(pHome)+Number(pDraw)+Number(pAway)).toFixed(3)} · 1X2 only</p><button className="btn-primary" disabled={saving}>{saving ? 'Archiviazione…' : 'Archivia snapshot'}</button></div>
      </form></details>
      <div className="overflow-x-auto"><table className="min-w-full text-left text-xs"><thead className="text-slate-500"><tr><th className="p-2">Evento</th><th className="p-2">Modello</th><th className="p-2">1 / X / 2</th><th className="p-2">Data archivio</th><th className="p-2">Esito</th></tr></thead><tbody>{predictions.map((item:any)=><tr key={item.id} className="border-t border-slate-800"><td className="p-2">{item.home_team} – {item.away_team}<small className="block text-slate-500">{item.competition} · {item.event_id}</small></td><td className="p-2">{item.model.name}<small className="block text-slate-500">{item.model.version}</small></td><td className="p-2 tabular-nums">{(item.probabilities.HOME*100).toFixed(1)} / {(item.probabilities.DRAW*100).toFixed(1)} / {(item.probabilities.AWAY*100).toFixed(1)}%</td><td className="p-2">{item.created_at ? new Date(item.created_at).toLocaleDateString('it-IT') : '—'}</td><td className="p-2">{item.outcome ? <span className="text-emerald-300">{item.outcome.actual_outcome}<small className="block text-slate-500">{item.outcome.source}</small></span> : <div className="flex flex-wrap gap-1">{['HOME','DRAW','AWAY'].map(value=><button key={value} className="rounded border border-slate-700 px-2 py-1 hover:border-cyan-500" onClick={()=>void settlePrediction(item.id,value)} title="Registra esito con fonte verificabile">{value === 'HOME' ? '1' : value === 'DRAW' ? 'X' : '2'}</button>)}</div>}</td></tr>)}</tbody></table></div>
      {predictions.length === 0 && <p className="empty-state">Nessuno snapshot archiviato.</p>}
      <div className="grid gap-3 md:grid-cols-2"><label className="field-label">Fonte esito<input className="field-input" value={outcomeSource} onChange={e=>setOutcomeSource(e.target.value)}/></label><label className="field-label">Riferimento fonte esito<input className="field-input" value={outcomeReference} onChange={e=>setOutcomeReference(e.target.value)} placeholder="URL o riferimento verificabile"/></label></div>
    </section>

    <section id="intelligence-validation" className="panel space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div><h2 className="section-title">4. Walk-forward validation</h2><p className="mt-1 text-xs text-slate-500">Avvia una nuova validazione cronologica sui dati storici reali del campionato selezionato oppure confronta le run già salvate.</p></div>
        <div className="flex flex-wrap items-end gap-2">
          <label className="field-label">Campionato<select className="field-input mt-1 min-w-40" value={validationCompetition} onChange={e=>setValidationCompetition(e.target.value)}>{[['SA','Serie A'],['PL','Premier League'],['BL1','Bundesliga'],['PD','La Liga'],['FL1','Ligue 1']].map(([v,l])=><option key={v} value={v}>{l}</option>)}</select></label>
          <button type="button" className="btn-primary" onClick={()=>void runWalkForward()} disabled={runningValidation}>{runningValidation ? 'Calcolo walk-forward…' : 'Esegui validazione'}</button>
        </div>
      </div>
      {lastValidationResult && <div className="grid gap-2 rounded-lg border border-cyan-900/50 bg-cyan-950/10 p-3 sm:grid-cols-4">
        <div><p className="text-xs text-slate-500">Ultima run · test</p><p className="text-lg font-semibold tabular-nums">{num(lastValidationResult.test_matches_evaluated)}</p></div>
        <div><p className="text-xs text-slate-500">Fold completati</p><p className="text-lg font-semibold tabular-nums">{num(lastValidationResult.folds_completed ?? lastValidationResult.fold_results?.length)}</p></div>
        <div><p className="text-xs text-slate-500">Log Loss</p><p className="text-lg font-semibold tabular-nums">{num(lastValidationResult.aggregate_metrics?.log_loss ?? lastValidationResult.metrics?.log_loss)}</p></div>
        <div><p className="text-xs text-slate-500">Brier Score</p><p className="text-lg font-semibold tabular-nums">{num(lastValidationResult.aggregate_metrics?.brier_score ?? lastValidationResult.metrics?.brier_score)}</p></div>
      </div>}
      <div className="overflow-x-auto"><table className="min-w-full text-left text-xs"><thead className="text-slate-500"><tr><th className="p-2">Campionato</th><th className="p-2">Run</th><th className="p-2">Fold</th><th className="p-2">Test</th><th className="p-2">Log Loss</th><th className="p-2">Brier</th><th className="p-2">Brier Skill</th></tr></thead><tbody>{validations.map((item:any)=><tr key={item.run_id} className="border-t border-slate-800"><td className="p-2">{item.competition} · {item.season}</td><td className="p-2">#{item.run_id}<small className="block text-slate-500">{item.status}</small></td><td className="p-2">{item.folds_completed ?? '—'}</td><td className="p-2">{item.test_matches_evaluated}</td><td className="p-2">{num(item.metrics?.log_loss)}</td><td className="p-2">{num(item.metrics?.brier_score)}</td><td className="p-2">{num(item.metrics?.brier_skill_vs_uniform)}</td></tr>)}</tbody></table></div>
      {!validations.length && <p className="empty-state">Nessuna validazione salvata.</p>}
    </section>

    <section id="intelligence-performance" className="panel space-y-4">
      <div><h2 className="section-title">5. Performance Center</h2><p className="mt-1 text-xs text-slate-500">Separazione tra rendimento delle giocate effettive e qualità delle previsioni archiviate.</p></div>
      {performance ? <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <div className="metric-card"><span>ROI giocate regolate</span><strong>{pct(performance.bets?.roi_percent)}</strong><small>{performance.bets?.settled ?? 0} regolate</small></div>
        <div className="metric-card"><span>Profitto netto</span><strong>{performance.bets?.net_profit == null ? '—' : Number(performance.bets.net_profit).toFixed(2)+' €'}</strong><small>Solo registro manuale</small></div>
        <div className="metric-card"><span>Drawdown massimo</span><strong>{performance.bets?.max_drawdown_currency == null ? '—' : Number(performance.bets.max_drawdown_currency).toFixed(2)+' €'}</strong><small>Picco-valle cumulato</small></div>
        <div className="metric-card"><span>CLV medio</span><strong>{pct(performance.clv?.average_percent)}</strong><small>{performance.clv?.observations ?? 0} osservazioni</small></div>
        <div className="metric-card"><span>Brier Score</span><strong>{num(performance.prediction_quality?.brier_score)}</strong><small>{performance.prediction_quality?.settled_predictions ?? 0} previsioni valutate</small></div>
        <div className="metric-card"><span>Log Loss</span><strong>{num(performance.prediction_quality?.log_loss)}</strong><small>Esiti con fonte registrata</small></div>
        <div className="metric-card"><span>Copertura CLV</span><strong>{pct(performance.clv?.coverage_percent)}</strong><small>Rispetto alle giocate registrate</small></div>
        <div className="metric-card"><span>Esiti previsione</span><strong>{performance.prediction_quality?.status === 'available' ? 'Disponibili' : 'Non disponibili'}</strong><small>Nessuna metrica imputata</small></div>
      </div> : <p className="empty-state">Metriche di performance non disponibili.</p>}
      <p className="text-xs leading-5 text-slate-500">{performance?.methodology || 'ROI/CLV e metriche probabilistiche vengono calcolati separatamente. Le metriche senza osservazioni reali restano non disponibili.'}</p>
    </section>
  </div>;
};

export default IntelligenceCenter;
