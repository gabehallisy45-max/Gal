import { Activity, ChevronDown, ChevronFirst, ChevronLast, ChevronLeft, ChevronRight, ClipboardList, Cpu, Crosshair, LoaderCircle, Square, Swords } from 'lucide-react';
import { useState } from 'react';
import { type Candidate, type Color, type Ply, type Profile, type Report, type Score, scoreText } from './model';
import { Piece } from './Board';
import { MoveMark, type ReviewMove } from './Review';

const number = new Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 1 });
const metric = (value: number | null | undefined) => value == null ? '—' : number.format(value);

interface AnalysisProps {
  report: Report | null; profile: Profile; busy: boolean; ready: boolean; initializing: boolean; stale: boolean;
  onAnalyze: () => void; onStop: () => void; usedInGame?: boolean; disabled: boolean;
}

function CandidateRow({ line, selected }: { line: Candidate; selected: boolean }) {
  return <details className={selected ? 'candidate chosen' : 'candidate'}>
    <summary><b>{line.san}</b><span className="pv-preview">{line.pv.slice(1, 4).join('  ') || '—'}</span>
      <strong>{scoreText(line.score)}</strong></summary>
    <div className="candidate-body">
      <div>{line.pv.join('  ')}</div>
      <div>{line.eligible ? 'Eligible' : line.rejection}
        {line.loss_cp != null && ` · ${line.loss_cp} cp objective loss`}
        {line.sacrifice !== 'None' && ` · ${line.sacrifice}`}</div>
      <div>Verification {line.verification}{line.verification_score && ` · ${scoreText(line.verification_score)}`}</div>
      {!!line.reasons.length && <div>{line.reasons.join(' · ')}</div>}
    </div>
  </details>;
}

export function AnalysisPanel({ report, profile, busy, ready, initializing, stale, onAnalyze, onStop, usedInGame, disabled }: AnalysisProps) {
  const line = report?.selected;
  const [collapsed, setCollapsed] = useState(false);
  return <section className="panel engine-panel" aria-label="Engine analysis">
    <div className="panel-header"><h2><Activity size={18} /> Engine analysis</h2><div className="panel-header-actions"><span className="profile-tag">{report?.profile ?? profile}</span>
        <button className="icon-button mobile-collapse" aria-label="Toggle analysis panel" aria-expanded={!collapsed}
          onClick={() => setCollapsed(value => !value)}><ChevronDown size={17} /></button></div></div>
    <div className={collapsed ? 'engine-inner mobile-collapsed' : 'engine-inner'}>
    <div className="evaluation">
      <div><div className="mini-label">White evaluation</div><div className="score" data-testid="score">{scoreText(line?.score ?? report?.objective?.score)}</div></div>
      <button className="button analysis-button" onClick={busy ? onStop : onAnalyze} disabled={!busy && disabled}>
        {busy ? <><Square size={14} /> Stop</> : <><Crosshair size={16} /> Analyze</>}
      </button>
    </div>
    <div className="analysis-metrics">
      <div><span>Depth</span><b>{line?.depth ?? report?.objective?.depth ?? '—'}</b></div>
      <div><span>Nodes</span><b>{metric(report?.nodes)}</b></div>
      <div><span>Nodes/s</span><b>{metric(report?.nps)}</b></div>
      <div><span>Time</span><b>{report?.time_ms == null ? '—' : `${report.time_ms} ms`}</b></div>
    </div>
    {busy && <div className="panel-notice" aria-live="polite"><LoaderCircle className="spin" size={15} /> Gal is calculating</div>}
    {!report && !busy && <div className="panel-notice"><Cpu size={16} /> {initializing ? 'Engine initializing' : ready ? 'No analysis for this position' : 'Calculation engine unavailable'}</div>}
    {report && !busy && <>
      {stale && <div className="panel-notice">Last Gal decision · position before its move</div>}
      <div className="decision-grid">
        <div><span>Objective best</span><b>{report.objective?.san ?? '—'}</b></div>
        <div><span>{usedInGame ? 'Gal played' : 'Gal selects'}</span><b>{report.selected_san ?? '—'}</b></div>
        <div><span>Objective loss</span><b>{report.loss_cp == null ? '—' : `${report.loss_cp} cp`}</b></div>
      </div>
      {!!line?.pv.length && <div className="main-line"><span>Principal variation</span><b>{line.pv.join('  ')}</b></div>}
      <div className="decision-reason">{report.reason}</div>
      {report.candidates.length > 0 && <div className="candidates">
        <div className="candidate-title">Candidate moves <span>White evaluation</span></div>
        {report.candidates.map(line => <CandidateRow key={line.move} line={line} selected={line.san === report.selected_san} />)}
      </div>}
    </>}
    </div>
  </section>;
}

export function Captures({ history, color }: { history: Ply[]; color: Color }) {
  const captured = history.filter(ply => ply.color === color && ply.capture).map(ply => ply.capture!);
  return captured.length ? <span className="captures" aria-label={`Captured pieces ${captured.join(', ')}`}>
    {captured.map((type, i) => <Piece key={i} color={color === 'white' ? 'black' : 'white'} type={type} />)}
  </span> : null;
}

type HistoryProps = { history: Ply[]; index: number; onIndex: (index: number) => void; result?: string; live?: boolean; ratings?: (ReviewMove | undefined)[] };

export function HistoryPanel({ history, index, onIndex, result, live, ratings }: HistoryProps) {
  const grouped = new Map<number, Partial<Record<Color, number>>>();
  history.forEach((ply, i) => {
    const row = grouped.get(ply.number) ?? {};
    row[ply.color] = i; grouped.set(ply.number, row);
  });
  return <section className="panel history-panel" aria-label="Move history">
    <div className="panel-header"><h2><ClipboardList size={17} /> Move history</h2>
      <span className="panel-meta">{result && result !== '*' ? result : `${history.length} ${history.length === 1 ? 'ply' : 'plies'}`}</span></div>
    <div className="history-body">
      {history.length === 0 ? <div className="empty-history"><Swords size={20} /><span>No moves yet</span></div>
        : <table><thead><tr><th scope="col">#</th><th scope="col">White</th><th scope="col">Black</th></tr></thead>
          <tbody>{[...grouped].map(([number, items]) => <tr key={number}><th scope="row">{number}.</th>
            {(['white', 'black'] as Color[]).map(color => {
              const i = items[color];
              const rating = i == null ? undefined : ratings?.[i];
              return <td key={color}>{i == null ? '—' : <button className={i + 1 === index ? 'current-ply' : ''}
                aria-current={i + 1 === index ? 'step' : undefined} onClick={() => onIndex(i + 1)}>{history[i].san}{rating && <MoveMark move={rating} />}</button>}</td>;
            })}
          </tr>)}</tbody></table>}
    </div>
    <div className="history-footer">
      <div className="history-nav">
        <button className="icon-button" title="First position" aria-label="First position" onClick={() => onIndex(0)} disabled={index === 0}><ChevronFirst size={17} /></button>
        <button className="icon-button" title="Previous position" aria-label="Previous position" onClick={() => onIndex(index - 1)} disabled={index === 0}><ChevronLeft size={17} /></button>
        <button className="icon-button" title="Next position" aria-label="Next position" onClick={() => onIndex(index + 1)} disabled={index >= history.length}><ChevronRight size={17} /></button>
        <button className="icon-button" title="Latest position" aria-label="Latest position" onClick={() => onIndex(history.length)} disabled={index >= history.length}><ChevronLast size={17} /></button>
      </div>
      {live && index !== history.length ? <button className="quiet-button" onClick={() => onIndex(history.length)}>Return to game</button>
        : <span className="panel-meta">{history.length ? `${index} / ${history.length}` : 'Start position'}</span>}
    </div>
  </section>;
}

export function currentScore(report: Report | null): Score | null {
  return report?.selected?.score ?? report?.objective?.score ?? null;
}
