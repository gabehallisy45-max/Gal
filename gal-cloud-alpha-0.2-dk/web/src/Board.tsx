import { useEffect, useMemo, useRef, useState, type CSSProperties } from 'react';
import { Chess, type Square } from 'chess.js';
import { Crown, X } from 'lucide-react';
import { Chessboard, type ChessboardOptions } from 'react-chessboard';
import { type Color, type Score, colorLabel, scoreText } from './model';
import { MoveMark, type ReviewMove } from './Review';
import { loadAppearance, piecePath, themeFor, type Appearance } from './appearance';

const names: Record<string, string> = { p: 'pawn', n: 'knight', b: 'bishop', r: 'rook', q: 'queen', k: 'king' };
const colors = ['w', 'b'];
const types = ['K', 'Q', 'R', 'B', 'N', 'P'];
function renderPieces(theme: Appearance['pieces']): NonNullable<ChessboardOptions['pieces']> {
  return Object.fromEntries(colors.flatMap(color => types.map(type => {
    const piece = color + type;
    return [piece, () => <img className={`board-piece piece-${type} theme-${theme}`} src={piecePath(theme, piece)} alt="" draggable={false} />];
  })));
}

export function Piece({ color, type = 'K', className = '' }: { color: Color; type?: string; className?: string }) {
  return <img className={className} src={piecePath(loadAppearance().pieces, color[0] + type.toUpperCase())} alt="" draggable={false} />;
}

export function EvaluationBar({ score, latestMove }: { score?: Score | null; latestMove?: boolean }) {
  const white = score?.mate != null ? (score.mate < 0 ? 3 : 97)
    : score?.cp == null ? 50 : 50 + 47 * Math.tanh(score.cp / 510);
  const text = scoreText(score);
  const label = latestMove ? 'Last searched move · White evaluation' : 'White evaluation';
  return <div className="eval-rail" role="img" aria-label={`${label} · ${text}`} title={`${label} · ${text}`}>
    <div className="eval-black" />
    <div className="eval-white" style={{ height: `${white}%` }} />
    <span className={white > 78 ? 'eval-mark dark' : 'eval-mark'}>{text}</span>
  </div>;
}

type BoardProps = {
  fen: string; orientation: Color; last?: string; suggestion?: string; legal?: string[]; blocked: boolean; rating?: ReviewMove; ratingKey?: string; ratingColor?: Color;
  outcome?: { id: string; result: string; player: Color };
  onMove: (uci: string) => void; onPromotion: (moves: string[]) => void;
};

export function GalBoard({ fen, orientation, legal = [], last, suggestion, blocked, onMove, onPromotion, rating, ratingKey, ratingColor, outcome }: BoardProps) {
  const [focus, setFocus] = useState<{ fen: string; square: string } | null>(null);
  const board = useMemo(() => new Chess(fen), [fen]);
  const [reduceMotion, setReduceMotion] = useState(() => window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  useEffect(() => {
    const media = window.matchMedia('(prefers-reduced-motion: reduce)');
    const update = () => setReduceMotion(media.matches);
    media.addEventListener('change', update);
    return () => media.removeEventListener('change', update);
  }, []);
  const winner: Color | null = outcome && board.isCheckmate()
    ? outcome.result === '1-0' && board.turn() === 'b' ? 'white'
      : outcome.result === '0-1' && board.turn() === 'w' ? 'black' : null
    : null;
  const lastOutcome = useRef<{ id: string; result: string } | null>(null);
  const [celebration, setCelebration] = useState<string | null>(null);
  const gameId = outcome?.id;
  const result = outcome?.result;
  const player = outcome?.player;
  useEffect(() => {
    const previous = lastOutcome.current;
    lastOutcome.current = gameId && result ? { id: gameId, result } : null;
    if (gameId && previous?.id === gameId && previous.result === '*' && winner && winner === player && !reduceMotion) {
      setCelebration(gameId);
    } else if (!winner || reduceMotion || previous?.id !== gameId) {
      setCelebration(null);
    }
  }, [gameId, result, winner, player, reduceMotion]);
  useEffect(() => {
    if (!celebration) return;
    const timer = window.setTimeout(() => setCelebration(null), 2200);
    return () => window.clearTimeout(timer);
  }, [celebration]);
  const appearance = loadAppearance();
  const theme = themeFor(appearance);
  const pieceRenderers = useMemo(() => renderPieces(appearance.pieces), [appearance.pieces]);
  const selected = !blocked && focus?.fen === fen ? focus.square : null;
  const checkSquare = board.inCheck() ? board.board().flat().find(piece => piece?.type === 'k' && piece.color === board.turn())?.square : undefined;
  const styles: Record<string, CSSProperties> = {};
  if (last) {
    for (const square of [last.slice(0, 2), last.slice(2, 4)]) {
      styles[square] = { backgroundImage: 'linear-gradient(0deg, #d7df537a, #d7df537a)' };
    }
  }
  if (checkSquare) styles[checkSquare] = { backgroundImage: 'radial-gradient(circle, #ef4444 12%, #a3213270 68%, transparent 99%)' };
  const targets = new Set(legal.filter(move => move.startsWith(selected ?? '!')).map(move => move.slice(2, 4)));
  if (selected) styles[selected] = { ...styles[selected], boxShadow: 'inset 0 0 0 3px #f4c430', backgroundImage: 'linear-gradient(#f4c43052,#f4c43052)' };

  function attempt(from: string, to: string) {
    if (blocked) return false;
    const options = legal.filter(move => move.startsWith(from + to));
    if (options.length === 0) return false;
    // Chess.js checks the client-side preview. The server revalidates the actual move.
    const local = new Chess(fen);
    try { local.move({ from, to, promotion: options[0][4] }); } catch { return false; }
    setFocus(null);
    if (options.length > 1) {
      onPromotion(options);
      return false;
    }
    onMove(options[0]);
    return true;
  }

  function click(square: string) {
    if (blocked) return;
    if (selected === square) { setFocus(null); return; }
    if (selected && targets.has(square)) { attempt(selected, square); return; }
    setFocus(legal.some(move => move.startsWith(square)) ? { fen, square } : null);
  }

  const options: ChessboardOptions = {
    id: 'gal-board', position: fen, boardOrientation: orientation, pieces: pieceRenderers,
    boardStyle: { width: '100%', height: '100%' }, squareStyles: styles, showNotation: true,
    lightSquareStyle: { backgroundColor: theme.light }, darkSquareStyle: { backgroundColor: theme.dark },
    lightSquareNotationStyle: { color: theme.dark }, darkSquareNotationStyle: { color: theme.light },
    numericNotationStyle: { fontSize: 'clamp(9px, 1vw, 12px)', fontWeight: 750 },
    alphaNotationStyle: { fontSize: 'clamp(9px, 1vw, 12px)', fontWeight: 750 },
    showAnimations: !reduceMotion, animationDurationInMs: 200, allowDragging: !blocked, allowAutoScroll: false,
    dragActivationDistance: 4, allowDrawingArrows: false,
    arrows: suggestion ? [{ startSquare: suggestion.slice(0, 2), endSquare: suggestion.slice(2, 4),
      color: '#e8bd47' }] : [],
    canDragPiece: ({ square }) => !!square && legal.some(move => move.startsWith(square)),
    onSquareClick: ({ square }) => click(square),
    onPieceDrag: ({ square }) => { if (square && !blocked) setFocus({ fen, square }); },
    onPieceDrop: ({ sourceSquare, targetSquare }) => !!targetSquare && attempt(sourceSquare, targetSquare),
    squareRenderer: ({ square, children }) => {
      const piece = board.get(square as Square);
      const name = piece ? `${colorLabel(piece.color === 'w' ? 'white' : 'black')} ${names[piece.type]}` : 'empty';
      return <div data-cell={square} className="square-content"
        role="button" tabIndex={blocked ? -1 : 0} aria-disabled={blocked}
        aria-label={`${square} · ${name}${targets.has(square) ? ' · legal move' : ''}`}
        onKeyDown={event => {
          if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); click(square); }
        }}>
        {children}
        {winner && piece?.type === 'k' && <span className={`mate-marker ${piece.color === winner[0] ? 'winner' : 'loser'}`} role="img" aria-label={piece.color === winner[0] ? 'Winning king' : 'Checkmated king'}>{piece.color === winner[0] ? <Crown /> : <X />}</span>}
        {rating && !(winner && piece?.type === 'k') && square === rating.uci.slice(2, 4) && piece &&
          (!ratingColor || piece.color === ratingColor[0]) &&
          <span key={ratingKey} className={`square-rating rating-pop grade-${rating.grade}`}>
            <MoveMark move={rating} />
            {rating.grade === 'genius' && <span className="rating-sparks" aria-hidden="true"><i /><i /><i /><i /></span>}
          </span>}
        {targets.has(square) && <span className={piece ? 'target capture-target' : 'target'} />}
      </div>;
    },
  };

  return <div className="board-frame" aria-label="Chessboard"><Chessboard options={options} />
    {winner && celebration === gameId && !reduceMotion && <div className="gal-mate-confetti" aria-hidden="true">
      {Array.from({ length: 28 }, (_, i) => <i key={i} style={{
        '--x': ((i * 37 + 11) % 100) + '%',
        '--color': ['#f4c430', '#88c95f', '#fff1c0', '#da777f', '#6ecfc0'][i % 5],
        '--drift': ((i * 19 % 100) - 50) + 'px',
        '--delay': (200 + i % 7 * 45) + 'ms',
        '--duration': (1250 + i % 6 * 65) + 'ms',
      } as CSSProperties} />)}
    </div>}
  </div>;
}
