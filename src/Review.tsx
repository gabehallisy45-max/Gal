import { ClipboardList, Flag, ListChecks, ScanLine } from 'lucide-react';
import { type Line, type Position, scoreText } from './model';

const gradeNames = {
  genius: 'Genius', amazing: 'Amazing', top: 'Top', superb: 'Consummate', solid: 'Solid',
  theory: 'Theory', only: 'Only Move', imprecise: 'Imprecise', error: 'Error',
  overlooked: 'Overlooked', horrible: 'Horrible', unrated: 'Unrated',
} as const;

export type Grade = keyof typeof gradeNames;
export type ReviewMove = {
  grade: Grade; label: string; symbol: string; san: string; uci: string; reason: string;
  played: Line | null; best: Line | null; loss_cp: number | null;
};
export type Review = {
  id: string; state: 'running' | 'complete' | 'stopped' | 'error'; detail: string;
  moves: ReviewMove[]; total: number; position?: Position;
};

export function MoveMark({ move }: { move: ReviewMove }) {
  return <span className={`move-mark grade-${move.grade}`} title={move.label} aria-label={move.label}>{move.symbol}</span>;
}

export function MoveReview({ move, position, index, reviewing, suggestion, onSuggestion }: {
  move?: ReviewMove; position: Position; index: number; reviewing: boolean; suggestion: boolean;
  onSuggestion: () => void;
}) {
  const ply = position.history[index - 1];
  return <section className="panel review-detail" aria-label="Move review">
    <div className="panel-header"><h2><ScanLine size={18} /> Move review</h2>
      <span className="panel-meta">{ply ? `${ply.number}${ply.color === 'white' ? '.' : '…'}` : 'Starting position'}</span></div>
    {move ? <>
      <div className="review-judgment">
        <MoveMark move={move} />
        <div><span>{move.label}</span><strong>{move.san}</strong></div>
        {move.loss_cp !== null && <span className="review-loss">{move.loss_cp} cp
          <small>Objective loss</small></span>}
      </div>
      <p className="review-reason">{move.reason}</p>
      <div className="review-lines">
        <div><span>As played</span><b>{move.san}</b><strong>{scoreText(move.played?.score)}</strong></div>
        <div><span>Engine top</span><b>{move.best?.san ?? '—'}</b><strong>{scoreText(move.best?.score)}</strong></div>
      </div>
      <div className="review-continuation">
        <div className="mini-label">Engine continuation · White evaluation</div>
        {move.best?.pv.length ? <p>{move.best.pv.join('  ')}</p> : <p>—</p>}
        {move.best && move.best.move !== move.uci && <button type="button" className="button secondary"
          onClick={onSuggestion} aria-pressed={suggestion}>
          <Flag size={15} /> {suggestion ? 'Show played move' : 'Show engine move'}</button>}
      </div>
    </> : <div className="panel-notice"><ClipboardList size={17} /> {
      index === 0 && position.history.length ? 'Select a move to see its rating.'
        : reviewing ? 'This move is waiting for analysis.' : 'Review a game to see its move ratings.'
    }</div>}
  </section>;
}

export function ReviewSummary({ review, position }: { review: Review | null; position: Position }) {
  const counts = Object.keys(gradeNames).map(key => {
    const grade = key as Grade;
    const moves = review?.moves.filter(move => move.grade === grade) ?? [];
    const white = (review?.moves ?? []).filter((move, i) =>
      move.grade === grade && position.history[i]?.color === 'white').length;
    return { grade, white, black: moves.length - white, icon: moves[0] };
  });
  return <section className="panel review-summary" aria-label="Review summary">
    <div className="panel-header"><h2><ListChecks size={17} /> Review summary</h2>
      <span className="panel-meta">{review ? `${review.moves.length} / ${review.total} analyzed` : 'No review yet'}</span></div>
    {review?.state === 'running' && <progress className="review-progress" value={review.moves.length}
      max={review.total} aria-label="Moves analyzed" />}
    {review?.detail && <div className="panel-notice" role="status">{review.detail}</div>}
    {review?.state === 'stopped' && <div className="panel-notice" role="status">Review stopped. Completed ratings are still available.</div>}
    {review && !!review.moves.length && <table className="grade-counts">
      <thead><tr><th scope="col">Move type</th><th scope="col">White</th><th scope="col">Black</th></tr></thead>
      <tbody>{counts.filter(item => item.icon).map(({ grade, white, black, icon }) => <tr key={grade}>
        <th scope="row">{icon && <MoveMark move={icon} />}{gradeNames[grade]}</th><td>{white}</td><td>{black}</td>
      </tr>)}</tbody>
    </table>}
  </section>;
}
