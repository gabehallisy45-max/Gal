import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Chess } from 'chess.js';
import {
  Activity, ArrowDownUp, ChevronDown, ChevronFirst, ChevronLast, ChevronLeft, ChevronRight, CircleAlert, ClipboardCopy, Download, Flag, History,
  LoaderCircle, Plus, RotateCcw, ScanLine, Square, SlidersHorizontal, Swords, Timer, Undo2, Upload, Volume2, VolumeX, X, Users,
} from 'lucide-react';
import { EvaluationBar, GalBoard, Piece } from './Board';
import { AnalysisPanel, Captures, HistoryPanel, currentScore } from './Panels';
import { MoveMark, MoveReview, ReviewSummary, type Review, type ReviewMove } from './Review';
import { SettingsPage } from './Settings';
import { profileElo, readReference } from './ratings';
import { moveSound, playMoveSound, unlockSound } from './sounds';
import {
  APIError, api, type Color, type Config, type Game, type Mode, type Position, type Preferences,
  type Preset, type Profile, type Report, colorLabel, defaults, initialFen, loadLocal, other, presetLabel, presets, saveLocal,
  sameBoard, shownFen,
} from './model';

type DialogKind = 'new' | 'restart' | 'resign' | 'fen' | 'pgn' | 'promotion' | 'pgn-export';
type GameSetup = { color: Color | 'random'; preset: Preset };
const emptyPosition: Position = { initial_fen: initialFen, fen: initialFen, history: [] };
const chessAnalysis = 'https://www.chess.com/analysis';
function ratingKey(game: Game, ply: number) {
  return game.id + '/' + game.history.slice(0, ply).map(move => move.uci).join(' ');
}
const nav = [
  { mode: 'play', label: 'Play', icon: Swords, path: '/' },
  { mode: 'analysis', label: 'Analysis', icon: Activity, path: '/analysis' },
  { mode: 'review', label: 'Review', icon: ScanLine, path: '/review' },
  { mode: 'settings', label: 'Settings', icon: SlidersHorizontal, path: '/settings' },
] as const;

function page(): Mode {
  return nav.find(item => item.path === location.pathname)?.mode ?? 'play';
}
function message(error: unknown) {
  return error instanceof APIError ? error.message : 'Could not reach Gal. Check your connection and try again.';
}
function Clock({ milliseconds, running }: { milliseconds?: number; running?: boolean }) {
  const remaining = milliseconds == null ? null : Math.ceil(milliseconds / 1000);
  const text = remaining == null ? '—' : `${Math.floor(remaining / 60)}:${String(remaining % 60).padStart(2, '0')}`;
  return <div className={`clock${running ? ' running' : ''}${remaining != null && remaining < 15 ? ' low' : ''}`}
    aria-label={remaining == null ? 'Untimed' : `${text} remaining`}><Timer size={15} />{text}</div>;
}

function Modal({ title, children, close }: { title: string; children: ReactNode; close: () => void }) {
  const element = useRef<HTMLDialogElement>(null);
  useEffect(() => { element.current?.showModal(); }, []);
  return <dialog ref={element} aria-labelledby="modal-title" onCancel={event => { event.preventDefault(); close(); }}>
    <div className="dialog-header"><h2 id="modal-title">{title}</h2>
      <button className="icon-button" aria-label="Close dialog" onClick={close}><X size={20} /></button></div>
    {children}
  </dialog>;
}

export default function App() {
  const [mode, setMode] = useState<Mode>(page);
  const [config, setConfig] = useState<Config | null>(null);
  const [ready, setReady] = useState(false);
  const [online, setOnline] = useState(navigator.onLine);
  const [game, setGame] = useState<Game | null>(null);
  const [analysis, setAnalysis] = useState<Position>(emptyPosition);
  const [studyPly, setStudyPly] = useState(0);
  const [review, setReview] = useState<number | null>(null);
  const [liveRating, setLiveRating] = useState(() => loadLocal<boolean>('gal-live-rating') ?? false);
  const [soundEnabled, setSoundEnabled] = useState(() => loadLocal<boolean>('gal-sounds') ?? true);
  const soundRef = useRef(soundEnabled);
  const [liveMarks, setLiveMarks] = useState<Record<string, ReviewMove>>({});
  const [ratingBusy, setRatingBusy] = useState(false);
  const [ratingError, setRatingError] = useState('');
  const [reviewSource, setReviewSource] = useState<Position | null>(null);
  const [reviewRun, setReviewRun] = useState<Review | null>(null);
  const [reviewPly, setReviewPly] = useState(1);
  const [reviewLoading, setReviewLoading] = useState(false);
  const [suggestion, setSuggestion] = useState(false);
  const seenReview = useRef(false);
  const [flipped, setFlipped] = useState(false);
  const [setup, setSetup] = useState<GameSetup>(loadLocal<GameSetup>('gal-setup') ?? { color: 'white', preset: 'untimed' });
  const [dialog, setDialog] = useState<DialogKind | null>(null);
  const [input, setInput] = useState('');
  const [promotion, setPromotion] = useState<string[]>([]);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [working, setWorking] = useState(false);
  const [engineBusy, setEngineBusy] = useState(false);
  const [analysisBusy, setAnalysisBusy] = useState(false);
  const [engineRetry, retryEngine] = useState(0);
  const [report, setReport] = useState<{ key: string; value: Report } | null>(null);
  const [stamp, setStamp] = useState(performance.now());
  const [now, setNow] = useState(performance.now());
  const engineAttempt = useRef('');
  const gameEpoch = useRef(0);
  const studyEpoch = useRef(0);
  const activeAnalysis = useRef<{ controller: AbortController; id: string } | null>(null);
  const activeEngine = useRef<string | null>(null);
  const clockRefresh = useRef('');
  const startup = useRef(false);
  const initialGame = useRef(false);
  const gameRef = useRef<Game | null>(null);

  const prefs = config?.preferences ?? defaults;
  const inPlay = mode === 'play';
  const inReview = mode === 'review';
  const position = inPlay ? game ?? emptyPosition : inReview
    ? reviewRun?.position ?? reviewSource ?? (analysis.history.length ? analysis : game ?? emptyPosition)
    : analysis;
  const index = inPlay ? review ?? position.history.length : inReview
    ? Math.min(reviewPly, position.history.length) : studyPly;
  const ratings = game && inPlay && liveRating
    ? game.history.map((_, i) => liveMarks[ratingKey(game, i + 1)]) : undefined;
  const latestRating = ratings?.slice(0, index).reverse().find(value => value !== undefined);
  // Keep the last human marker visible through the immediate engine reply,
  // unless that reply captured the rated piece. Historical positions use their own grade.
  const previousRating = inPlay && review === null ? ratings?.[index - 2] : undefined;
  const boardRating = inReview ? reviewRun?.moves[index - 1]
    : ratings?.[index - 1] ?? previousRating;
  const ratingAnimationKey = `${inPlay ? game?.id : 'review'}/${index}/${boardRating?.uci ?? ''}/${boardRating?.grade ?? ''}`;
  const ratedMove = inReview ? reviewRun?.moves[index - 1] : undefined;
  const engineSuggestion = suggestion && ratedMove?.best?.move !== ratedMove?.uci ? ratedMove?.best?.move : undefined;
  const fen = shownFen(position, engineSuggestion ? index - 1 : index);
  const key = `${mode}/${inPlay ? game?.id : 'study'}/${fen}/${index}`;
  const beforeMove = engineSuggestion ? undefined : position.history[index - 1]?.uci;
  const canMove = !!(inPlay && game && game.result === '*' && game.player === game.turn && review === null
    && !working && !engineBusy && online);
  const player = inPlay ? game?.player ?? 'white' : 'white';
  const orientation = flipped ? other(player) : player;
  const searching = engineBusy || analysisBusy;
  const reviewing = reviewRun?.state === 'running';
  const activeReport = report?.key === key ? report.value : inPlay && review === null ? game?.last_analysis ?? null : null;
  const stale = !!activeReport && !sameBoard(activeReport.root_fen, fen);
  let latestMove = false;
  if (stale && activeReport?.selected && beforeMove === activeReport.selected.move) {
    const root = new Chess(activeReport.root_fen);
    const uci = activeReport.selected.move;
    root.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] });
    latestMove = sameBoard(root.fen(), fen);
  }
  const elapsed = Math.max(0, now - stamp);
  const clockFor = (color: Color) => game?.clock
    ? Math.max(0, game.clock[color] - (game.clock.running === color ? elapsed : 0)) : undefined;

  function accept(value: Game) {
    const previous = gameRef.current;
    if (soundRef.current && previous?.id === value.id &&
        value.history.length === previous.history.length + 1 &&
        previous.history.every((ply, i) => ply.uci === value.history[i]?.uci)) {
      const ply = value.history[value.history.length - 1];
      if (ply) playMoveSound(moveSound(ply));
    }
    gameRef.current = value;
    setGame(value);
    const time = performance.now();
    setStamp(time);
    setNow(time);
    if (value.last_analysis) setReady(true);
  }

  function handle(error: unknown) {
    if (error instanceof DOMException && error.name === 'AbortError') return;
    if (error instanceof APIError && error.status === 401) setConfig(null);
    if (error instanceof APIError && error.status === 503 && error.message.includes('unavailable')) setReady(false);
    setError(message(error));
  }

  async function initialize() {
    if (startup.current) return;
    startup.current = true;
    setError('');
    try {
      const fresh = await api<Config>('/api/config');
      const saved = loadLocal<Preferences>('gal-preferences');
      if (saved) {
        try { fresh.preferences = await api<Preferences>('/api/config', saved, 'PUT'); }
        catch (error) { if (!(error instanceof APIError && error.status === 422)) throw error; }
      }
      setConfig(fresh);
      setReady(fresh.engine_ready);
      if (fresh.game) accept(fresh.game);
      else {
        gameRef.current = null;
        setGame(null);
        initialGame.current = false;
      }
    } catch (error) { handle(error); }
    finally { startup.current = false; }
  }

  useEffect(() => {
    void initialize();
    const connection = () => setOnline(navigator.onLine);
    window.addEventListener('online', connection);
    window.addEventListener('offline', connection);
    const back = () => changeMode(page(), false);
    window.addEventListener('popstate', back);
    const unlock = () => { if (soundRef.current) unlockSound(); };
    window.addEventListener('pointerdown', unlock, { passive: true });
    window.addEventListener('keydown', unlock);
    return () => {
      window.removeEventListener('pointerdown', unlock);
      window.removeEventListener('keydown', unlock);
      window.removeEventListener('online', connection);
      window.removeEventListener('offline', connection);
      window.removeEventListener('popstate', back);
    };
  }, []);

  useEffect(() => {
    if (mode !== 'play' || !config || game || initialGame.current) return;
    initialGame.current = true;
    void startGame(setup);
  }, [mode, config, game]);

  useEffect(() => {
    if (!game?.clock?.running) return;
    const timer = window.setInterval(() => setNow(performance.now()), 180);
    return () => window.clearInterval(timer);
  }, [game?.id, game?.clock?.running]);

  useEffect(() => {
    const running = game?.clock?.running;
    if (!running || !game || clockFor(running) !== 0) return;
    const tag = `${game.id}/${game.revision}`;
    if (clockRefresh.current === tag) return;
    const epoch = gameEpoch.current;
    clockRefresh.current = tag;
    void api<Game>(`/api/games/${game.id}`).then(value => {
      if (epoch === gameEpoch.current && value.revision >= (gameRef.current?.revision ?? 0)) accept(value);
    }).catch(error => { clockRefresh.current = ''; handle(error); });
  }, [now, game?.id, game?.revision]);

  useEffect(() => {
    if (!game || mode !== 'play' || !online || game.result !== '*' || game.player === game.turn || working || analysisBusy) return;
    const tag = `${game.id}/${game.revision}/${engineRetry}`;
    if (engineAttempt.current === tag) return;
    engineAttempt.current = tag;
    const epoch = gameEpoch.current;
    const id = crypto.randomUUID();
    activeEngine.current = id;
    setEngineBusy(true);
    setError('');
    void api<Game>(`/api/games/${game.id}/engine`, { revision: game.revision, search_id: id }).then(value => {
      if (gameEpoch.current === epoch && gameRef.current?.revision === game.revision) accept(value);
    }).catch(error => {
      if (gameEpoch.current !== epoch) return;
      if (error instanceof APIError && error.status === 409) {
        const updateEpoch = gameEpoch.current;
        void api<Game>(`/api/games/${game.id}`).then(value => {
          if (gameEpoch.current === updateEpoch && value.revision >= (gameRef.current?.revision ?? 0)) accept(value);
        }).catch(handle);
      }
      handle(error);
    }).finally(() => {
      if (activeEngine.current === id) activeEngine.current = null;
      if (gameEpoch.current === epoch) setEngineBusy(false);
    });
  }, [game?.id, game?.revision, mode, online, engineRetry, working, analysisBusy]);

  async function stopAnalysis() {
    if (!activeAnalysis.current) return;
    studyEpoch.current += 1;
    const { controller, id } = activeAnalysis.current;
    activeAnalysis.current = null;
    controller.abort();
    try { await api<void>('/api/cancel', { search_id: id }); }
    catch (error) { handle(error); }
    finally { setAnalysisBusy(false); }
  }

  async function analyzePosition() {
    if (searching || working || !config) return;
    const controller = new AbortController();
    const id = crypto.randomUUID();
    activeAnalysis.current = { controller, id };
    const epoch = ++studyEpoch.current;
    setAnalysisBusy(true); setError('');
    try {
      const value = await api<Report>('/api/analysis', {
        search_id: id, fen: position.initial_fen, moves: position.history.slice(0, index).map(ply => ply.uci),
      }, 'POST', controller.signal);
      if (studyEpoch.current === epoch) { setReport({ key, value }); setReady(true); }
    } catch (error) { if (studyEpoch.current === epoch) handle(error); }
    finally {
      if (studyEpoch.current === epoch) { setAnalysisBusy(false); activeAnalysis.current = null; }
    }
  }

  useEffect(() => {
    if (!inReview || !config || seenReview.current || reviewLoading) return;
    seenReview.current = true;
    let current = true;
    void api<Review | null>('/api/reviews/current').then(value => {
      if (current && value) setReviewRun(value);
    }).catch(error => { if (current) handle(error); });
    return () => { current = false; };
  }, [inReview, config, reviewLoading]);

  useEffect(() => {
    if (!reviewing || !online) return;
    const id = reviewRun.id;
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    async function update() {
      try {
        const next = await api<Review>(`/api/reviews/${id}`);
        if (!active) return;
        setReviewRun(previous => previous?.id === id && previous.state === 'running'
          ? { ...next, position: previous.position } : previous);
        if (next.state === 'running') timer = setTimeout(update, 450);
      } catch (error) {
        if (active) {
          setReviewRun(previous => previous?.id === id ? { ...previous, state: 'error', detail: message(error) } : previous);
        }
      }
    }
    timer = setTimeout(update, 300);
    return () => { active = false; clearTimeout(timer); };
  }, [reviewRun?.id, reviewing, online]);

  async function startReview(source: Position) {
    if (reviewLoading || !source.history.length) return;
    seenReview.current = true;
    setReviewLoading(true); setReviewSource(source); setReviewPly(1); setSuggestion(false);
    changeMode('review', !inReview);
    const result = source.pgn?.match(/^\[Result "(1-0|0-1|1\/2-1\/2|\*)"\]/m)?.[1];
    try {
      const next = await api<Review>('/api/reviews', {
        fen: source.initial_fen, moves: source.history.map(move => move.uci), result,
      });
      setReviewRun(next);
    } catch (error) { handle(error); }
    finally { setReviewLoading(false); }
  }

  async function stopReview() {
    if (!reviewRun) return;
    try {
      const stopped = await api<Review>(`/api/reviews/${reviewRun.id}/stop`, {});
      setReviewRun(previous => previous?.id === stopped.id ? { ...stopped, position: previous.position } : previous);
    } catch (error) { handle(error); }
  }

  function changeMode(value: Mode, push = true) {
    if (activeAnalysis.current) void stopAnalysis();
    setMode(value); setDialog(null); setError(''); setNotice(''); setFlipped(false);
    if (push) history.pushState({}, '', nav.find(item => item.mode === value)?.path ?? '/');
  }

  function choosePly(value: number) {
    if (activeAnalysis.current) void stopAnalysis();
    setError('');
    if (inPlay) setReview(value === position.history.length ? null : value);
    else if (inReview) { setReviewPly(value); setSuggestion(false); }
    else setStudyPly(value);
  }

  async function switchProfile(profile: Profile) {
    if (!config || working || engineBusy || analysisBusy || profile === prefs.profile) return;
    setWorking(true);
    try {
      // Use the flagship's longer default search when switching from another profile;
      // retain explicit user adjustments.
      const time_ms = prefs.time_ms === 700 || prefs.time_ms === 1200
        ? (profile === 'Tal' ? 1200 : 700) : prefs.time_ms;
      if (await savePreferences({ ...prefs, profile, time_ms })) setReport(null);
    } finally { setWorking(false); }
  }

  function gameActionStart() {
    gameEpoch.current += 1;
    setEngineBusy(false);
    if (activeAnalysis.current) void stopAnalysis();
    setWorking(true); setError(''); setNotice('');
  }

  async function startGame(options: GameSetup, fen?: string) {
    gameActionStart();
    try {
      const value = await api<Game>('/api/games', { ...options, ...(fen ? { fen } : {}) });
      accept(value); setReview(null); setFlipped(false); setReport(null); setDialog(null);
      setLiveMarks({}); setRatingError('');
      setSetup(options); saveLocal('gal-setup', options);
    } catch (error) { handle(error); if (gameRef.current) retryEngine(value => value + 1); }
    finally { setWorking(false); }
  }

  async function move(uci: string) {
    if (!game || working) return;
    setWorking(true); setError(''); setDialog(null);
    if (activeAnalysis.current) await stopAnalysis();
    const epoch = gameEpoch.current;
    try {
      const value = await api<Game>(`/api/games/${game.id}/moves`, { revision: game.revision, uci });
      if (gameEpoch.current === epoch) {
        accept(value); setReview(null); setRatingError('');
        if (liveRating) {
          setRatingBusy(true);
          try {
            const rating = await api<ReviewMove>(`/api/games/${value.id}/live-rating`, {
              revision: value.revision, search_id: crypto.randomUUID(),
            });
            if (gameEpoch.current === epoch && gameRef.current?.id === value.id) {
              setLiveMarks(previous => ({ ...previous, [ratingKey(value, value.history.length)]: rating }));
            }
          } catch {
            if (gameEpoch.current === epoch) setRatingError('Rating unavailable for this move. Play continues normally.');
          } finally { setRatingBusy(false); }
        }
      }
    } catch (error) {
      handle(error);
      if (error instanceof APIError && error.status === 409) {
        try { const value = await api<Game>(`/api/games/${game.id}`); if (gameEpoch.current === epoch) accept(value); }
        catch (error) { handle(error); }
      }
    } finally { setWorking(false); }
  }

  async function changeGame(action: 'undo' | 'resign' | 'claim') {
    if (!game || working) return;
    gameActionStart();
    try {
      const value = await api<Game>(`/api/games/${game.id}/${action === 'undo' ? 'undo' : 'end'}`, {
        revision: game.revision, ...(action === 'undo' ? {} : { action }),
      });
      accept(value); setReview(null); setReport(null); setDialog(null); setRatingError('');
      if (action === 'undo') {
        setLiveMarks(previous => Object.fromEntries(value.history.map((_, i) => {
          const key = ratingKey(value, i + 1);
          return [key, previous[key]] as const;
        }).filter(([, mark]) => mark !== undefined)));
      }
    } catch (error) { handle(error); retryEngine(value => value + 1); }
    finally { setWorking(false); }
  }

  function open(kind: DialogKind) {
    setInput(''); setError(''); setDialog(kind);
  }

  async function loadPosition() {
    if (working || !input.trim()) return;
    if (inPlay && dialog === 'fen') {
      await startGame(game ? { color: game.player, preset: game.preset } : setup, input.trim());
      return;
    }
    const raw = input.trim();
    if (activeAnalysis.current) await stopAnalysis();
    setWorking(true); setError('');
    try {
      const value = await api<Position>('/api/positions', dialog === 'pgn' ? { pgn: raw } : { fen: raw });
      if (inReview) {
        setReviewSource(value); setReviewRun(null); setReviewPly(1); setSuggestion(false);
      } else {
        setAnalysis(value); setStudyPly(value.history.length); setReport(null);
      }
      setDialog(null);
    } catch (error) { handle(error); }
    finally { setWorking(false); }
  }

  async function savePreferences(value: Preferences) {
    try {
      const next = await api<Preferences>('/api/config', value, 'PUT');
      setConfig(old => old && { ...old, preferences: next });
      saveLocal('gal-preferences', next); setNotice('Settings saved.'); setError('');
      return true;
    } catch (error) { handle(error); return false; }
  }

  async function copyPgn(text: string) {
    try {
      await navigator.clipboard.writeText(text);
      setNotice('PGN copied.');
      setDialog(null);
    } catch {
      setInput(text); setDialog('pgn-export');
    }
  }

  function downloadFile(text: string, filename: string, type: string) {
    const url = URL.createObjectURL(new Blob([text], { type }));
    const link = document.createElement('a');
    link.href = url; link.download = filename; link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  const alert = !online ? 'You’re offline. The game clock continues on the server.' : error;
  const stateText = !online ? 'Offline' : !config ? 'Connecting' : !ready ? 'Engine unavailable' : searching ? 'Calculating' : 'Engine connected';
  const undo = !!game?.history.some(ply => ply.color === game.player);
  const canAnalyze = !!config && !working && online && !engineBusy && !(inPlay && game && game.result === '*' && game.player !== game.turn);
  const heading = mode === 'analysis' ? 'Position analysis' : inReview ? 'Game review'
    : mode === 'settings' ? 'Engine settings' : 'Play against Gal';

  function playerBand(color: Color) {
    const mine = color === player;
    const name = mine ? 'You' : 'Gal';
    return <div className={`player-band ${mine ? 'human' : 'opponent'}`}>
      <div className="player-avatar"><Piece color={color} /></div>
      <div className="player-text"><strong>{name}</strong><span>{colorLabel(color)}{!mine ? ` · ${prefs.profile} profile` : ''}</span>
        <span className="elo-caption" title={mine ? 'Your manually entered reference rating, not a live Chess.com account rating.' : 'Provisional difficulty target; not a measured Chess.com Elo.'}>{mine ? `Reference Elo ${readReference()}` : `Target Elo ~${profileElo[prefs.profile]}`}</span></div>
      <Captures history={position.history.slice(0, index)} color={color} />
      <Clock milliseconds={clockFor(color)} running={game?.clock?.running === color} />
    </div>;
  }

  return <>
    <header className="site-header"><div className="header-content">
      <a className="brand" href="/" aria-label="Gal home" onClick={event => { event.preventDefault(); changeMode('play'); }}>
        <img src="/gal.svg" alt="" /><strong>GAL</strong>
      </a>
      <nav aria-label="Main navigation">{nav.map(({ mode: value, label, icon: Icon, path }) =>
        <a key={value} href={path} aria-current={value === mode ? 'page' : undefined}
          onClick={event => { event.preventDefault(); changeMode(value); }}><Icon size={17} /> {label}</a>)}<a href="/friends"><Users size={17} /> Friends</a></nav>
      <div className={`connection ${online && ready && config ? 'connected' : 'disconnected'}`} title={stateText} aria-label={stateText}>
        <span /><b>{stateText}</b>
      </div>
    </div></header>
    <main className="workspace">
      <div className="page-title"><div>
        <h1>{heading}</h1>
        <p>{inPlay ? 'Single-player chess against the Gal engine' : mode === 'analysis' ? 'Explore engine evaluations, candidate moves, and positions.' : inReview ? 'See how each move compares with Stockfish.' : 'Set how Gal searches and chooses moves.'}
          {inPlay && <><span className="separator" /><span>{presetLabel(game?.preset ?? setup.preset)}</span></>}</p>
      </div>
      {inPlay && <div className="title-actions play-options">
        <label className="quick-profile"><span>Engine mode</span><select aria-label="Engine mode" value={prefs.profile}
          disabled={!config || working || engineBusy || analysisBusy}
          onChange={event => void switchProfile(event.target.value as Profile)}>
          <option value="Tal">Tal</option>
          <option value="Competitive">Competitive</option>
          <option value="Extreme">Extreme</option>
          <option value="DK">DK</option>
        </select></label>
        <label className="live-rating-toggle" title="Rate your moves before Gal replies. Clocks continue in timed games.">
          <input type="checkbox" checked={liveRating} disabled={working || engineBusy || analysisBusy}
            onChange={event => {
              setLiveRating(event.target.checked); saveLocal('gal-live-rating', event.target.checked); setRatingError('');
            }} />
          <span>Live move ratings</span>
        </label>
        <button className="button primary" onClick={() => open('new')} disabled={working || !config}><Plus size={19} /> New game</button>
      </div>}
      {mode === 'analysis' && <div className="title-actions">
        <button className="button secondary" onClick={() => open('fen')} disabled={!config}><Upload size={16} /> Import FEN</button>
        <button className="button primary" onClick={() => open('pgn')} disabled={!config}><Plus size={17} /> Load PGN</button>
      </div>}
      {inReview && <div className="title-actions">
        <button className="button secondary" onClick={() => open('pgn')} disabled={!config || reviewing}><Upload size={16} /> Load PGN</button>
        {reviewing ? <button className="button secondary" onClick={stopReview}><Square size={15} /> Stop review</button>
          : <button className="button primary" onClick={() => startReview(position)}
            disabled={!config || !position.history.length || reviewLoading || reviewRun?.state === 'complete'}>
            {reviewLoading ? <LoaderCircle size={15} className="spin" /> : <ScanLine size={16} />} {reviewLoading ? 'Starting review' : 'Review game'}</button>}
      </div>}</div>

      {alert && !dialog && <div className="alert" role="alert"><CircleAlert size={18} /><span>{alert}</span>
        {!config ? <button className="quiet-button" onClick={() => void initialize()}>Reconnect</button>
          : inPlay && game && game.turn !== game.player && game.result === '*' && !engineBusy && online
          ? <button className="quiet-button" onClick={() => retryEngine(value => value + 1)}>Retry Gal’s move</button>
          : <button className="icon-button" aria-label="Dismiss error" onClick={() => setError('')}><X size={16} /></button>}</div>}
      {notice && <div className="notice" role="status"><span>{notice}
        {notice === 'PGN copied.' && ' Paste it under Load PGN.'}</span>
        {notice === 'PGN copied.' && <a className="quiet-button" href={chessAnalysis} target="_blank"
          rel="noopener noreferrer">Open Chess.com Analysis</a>}
        <button className="icon-button" aria-label="Dismiss notice" onClick={() => setNotice('')}><X size={16} /></button></div>}

      {mode === 'settings' ? <SettingsPage key={JSON.stringify(prefs)} value={prefs} defaults={config?.defaults ?? defaults}
        limits={config?.limits ?? { max_depth: 18, max_ms: 1500 }} onSave={savePreferences} />
        : <div className="game-layout">
          <section className="board-column" aria-label={inPlay ? 'Game board' : inReview ? 'Review board' : 'Analysis board'}>
            {inPlay ? playerBand(other(orientation)) : <div className="study-banner"><History size={18} />
              <span>{engineSuggestion ? `Engine recommends ${ratedMove?.best?.san}`
                : index ? `After ${position.history[index - 1].san}` : 'Start position'}</span></div>}
            <div className="board-row">
              <EvaluationBar score={inReview ? (engineSuggestion ? ratedMove?.best?.score : ratedMove?.played?.score)
                : !stale || latestMove ? currentScore(activeReport) : null} latestMove={latestMove} />
              <GalBoard fen={fen} orientation={orientation} last={beforeMove} suggestion={engineSuggestion} legal={game?.legal} rating={boardRating} ratingKey={ratingAnimationKey} ratingColor={boardRating === previousRating && previousRating ? position.history[index - 2]?.color : position.history[index - 1]?.color}
                outcome={inPlay && game && index === game.history.length && !engineSuggestion ? { id: game.id, result: game.result, player: game.player } : undefined}
                blocked={!canMove} onMove={move} onPromotion={moves => { setPromotion(moves); open('promotion'); }} />
            </div>
            {inPlay && playerBand(orientation)}
            {inPlay && liveRating && <section className="live-rating-panel" aria-label="Live move rating" role="status" aria-live="polite">
              {ratingBusy ? <><LoaderCircle size={18} className="spin" /><div><strong>Rating your move…</strong><span>Checking against Stockfish.</span></div></>
                : ratingError ? <><CircleAlert size={18} /><div><strong>Live move rating</strong><span>{ratingError}</span></div></>
                : latestRating ? <div className={`rating-reveal grade-${latestRating.grade}`} key={`${game?.id}/${position.history.slice(0, index).map(p => p.uci).join(' ')}/${latestRating.grade}`}>
                  <MoveMark move={latestRating} /><div><strong>{latestRating.san} · {latestRating.label}</strong><span>{latestRating.reason}</span></div></div>
                : <><ScanLine size={18} /><div><strong>Live move ratings on</strong><span>Play a move to see its rating. This adds a short calculation before Gal replies.</span></div></>}
            </section>}
            {inPlay && game?.result !== '*' && game?.reason && <div className="game-result" role="status"><Flag size={17} /><b>{game.result}</b> {game.reason}</div>}
            <div className="board-history" aria-label="Board history navigation">
              <button className="icon-button" aria-label="Go to start" title="Go to start" disabled={index <= 0} onClick={() => choosePly(0)}><ChevronFirst size={22} /></button>
              <button className="icon-button" aria-label="Go back one move" title="Go back one move" disabled={index <= 0} onClick={() => choosePly(Math.max(0, index - 1))}><ChevronLeft size={22} /></button>
              <span className="panel-meta">{index} / {position.history.length}</span>
              <button className="icon-button" aria-label="Go forward one move" title="Go forward one move" disabled={index >= position.history.length} onClick={() => choosePly(Math.min(position.history.length, index + 1))}><ChevronRight size={22} /></button>
              <button className="icon-button" aria-label="Go to latest move" title="Go to latest move" disabled={index >= position.history.length} onClick={() => choosePly(position.history.length)}><ChevronLast size={22} /></button>
            </div>
            <div className="board-controls">
              <button className="control" type="button" aria-pressed={soundEnabled}
                aria-label={soundEnabled ? 'Mute move sounds' : 'Enable move sounds'}
                title={soundEnabled ? 'Mute move sounds' : 'Enable move sounds'}
                onClick={() => {
                  const next = !soundRef.current;
                  soundRef.current = next; setSoundEnabled(next); saveLocal('gal-sounds', next);
                  if (next) unlockSound();
                }}>{soundEnabled ? <Volume2 size={17} /> : <VolumeX size={17} />}{soundEnabled ? 'Sound on' : 'Sound off'}</button>
              {inPlay && <button className="control" disabled={!undo || working} onClick={() => void changeGame('undo')}><Undo2 size={17} /> Undo</button>}
              <button className="control" onClick={() => setFlipped(value => !value)} aria-pressed={flipped}><ArrowDownUp size={17} /> Flip board</button>
              {inPlay && <button className="control" disabled={!game || working} onClick={() => open('restart')}><RotateCcw size={16} /> Restart</button>}
              <button className="control" onClick={() => downloadFile(fen, 'gal-position.fen', 'text/plain')}><Download size={16} /> Export FEN</button>
              {inPlay && <button className="control danger" disabled={!game || game.result !== '*' || working} onClick={() => open('resign')}><Flag size={16} /> Resign</button>}
              {inPlay && game?.can_claim && <button className="control" onClick={() => void changeGame('claim')}>Claim draw</button>}
            </div>
          </section>
          <aside className="side-column">
            {inReview ? <MoveReview position={position} move={ratedMove} index={index} reviewing={reviewing}
              suggestion={!!engineSuggestion} onSuggestion={() => setSuggestion(value => !value)} /> : <AnalysisPanel report={activeReport} profile={prefs.profile} busy={searching} ready={ready} initializing={!config && !error}
              stale={stale} onAnalyze={analyzePosition} onStop={() => {
                if (analysisBusy) void stopAnalysis();
                else {
                  gameEpoch.current += 1; setEngineBusy(false);
                  const id = activeEngine.current;
                  if (id) void api<void>('/api/cancel', { search_id: id }).then(() => setError('Gal’s move was paused.')).catch(handle);
                }
              }} usedInGame={inPlay && stale} disabled={!canAnalyze} />}
            <HistoryPanel history={position.history} index={index} onIndex={choosePly} live={inPlay}
              result={inPlay ? game?.result : undefined} ratings={inReview ? reviewRun?.moves : ratings} />
            <div className="panel game-tools" aria-label="Game notation">
              {inPlay && <button className="control" onClick={() => open('fen')} disabled={!config}><Upload size={16} /> Import FEN</button>}
              {!inReview && <button className="control" onClick={() => startReview(position)} disabled={!position.history.length || reviewLoading}>
                <ScanLine size={16} /> Review game</button>}
              <button className="control" onClick={() => position.pgn && downloadFile(position.pgn, 'gal-game.pgn', 'application/x-chess-pgn')}
                disabled={!position.pgn}><Download size={16} /> Export PGN</button>
              <button className="control" onClick={() => position.pgn && void copyPgn(position.pgn)}
                disabled={!position.pgn}><ClipboardCopy size={16} /> Copy PGN</button>
            </div>
            {inReview && <ReviewSummary review={reviewRun} position={position} referenceWhite={game?.player === 'black' ? profileElo[prefs.profile] : readReference()} referenceBlack={game?.player === 'black' ? readReference() : profileElo[prefs.profile]} />}
          </aside>
        </div>}
    </main>
    {dialog && <Modal title={{ new: 'New game', restart: 'Restart game', resign: 'Resign game', fen: 'Import FEN',
      pgn: 'Load PGN', promotion: 'Promote pawn', 'pgn-export': 'Copy PGN' }[dialog]} close={() => setDialog(null)}>
      {error && <div className="dialog-error" role="alert"><CircleAlert size={17} /> {error}</div>}
      {dialog === 'new' && <form onSubmit={event => { event.preventDefault(); void startGame(setup); }}>
        {game?.result === '*' && game.history.length > 0 && <p>Starting a new game ends the current game.</p>}
        <label className="field-label">Play as</label>
        <div className="color-options">
          {(['white', 'black', 'random'] as const).map(color => <button key={color} type="button"
            className={setup.color === color ? 'active' : ''} aria-pressed={setup.color === color}
            onClick={() => setSetup(old => ({ ...old, color }))}>
            {color === 'random' ? <Swords size={21} /> : <Piece color={color} />}
            {color === 'random' ? 'Random' : colorLabel(color)}</button>)}
        </div>
        <label className="field-label" htmlFor="time-control">Time control</label>
        <div className="select-wrap"><select id="time-control" value={setup.preset}
          onChange={event => setSetup(old => ({ ...old, preset: event.target.value as Preset }))}>
          {presets.map(preset => <option value={preset} key={preset}>{presetLabel(preset)}</option>)}
        </select><ChevronDown size={15} /></div>
        <div className="dialog-actions"><button type="button" className="button secondary" onClick={() => setDialog(null)}>Cancel</button>
          <button className="button primary" disabled={working}>{working && <LoaderCircle size={16} className="spin" />} Start game</button></div>
      </form>}
      {(dialog === 'restart' || dialog === 'resign') && <form onSubmit={event => {
        event.preventDefault();
        if (dialog === 'resign') void changeGame('resign');
        else if (game) void startGame({ color: game.player, preset: game.preset }, game.initial_fen);
      }}>
        <p>{dialog === 'restart' ? 'Return to the starting position and reset the clocks?' : 'Give Gal the win and end this game?'}</p>
        <div className="dialog-actions"><button type="button" className="button secondary" onClick={() => setDialog(null)}>Cancel</button>
          <button className="button primary" disabled={working}>{dialog === 'resign' ? 'Resign' : 'Restart'}</button></div>
      </form>}
      {(dialog === 'fen' || dialog === 'pgn') && <form onSubmit={event => { event.preventDefault(); void loadPosition(); }}>
        {dialog === 'fen' && inPlay && game?.result === '*' && game.history.length > 0 && <p>Importing this position starts a new game.</p>}
        <label className="field-label" htmlFor="position-input">{dialog === 'fen' ? 'Position FEN' : 'Game PGN'}</label>
        <textarea id="position-input" value={input} onChange={event => setInput(event.target.value)} rows={dialog === 'fen' ? 3 : 7}
          maxLength={dialog === 'fen' ? 128 : 48000} placeholder={dialog === 'fen' ? 'Paste a six-field FEN' : 'Paste one PGN game'} autoFocus />
        {dialog === 'pgn' && <input className="pgn-file" type="file" aria-label="Open PGN file" accept=".pgn,application/x-chess-pgn,text/plain"
          onChange={async event => {
            const file = event.target.files?.[0];
            if (!file) return;
            if (file.size > 48000) { setError('Choose a PGN file under 48 KB.'); return; }
            try { setInput(await file.text()); setError(''); }
            catch { setError('This PGN file could not be read.'); }
          }} />}
        <div className="dialog-actions"><button type="button" className="button secondary" onClick={() => setDialog(null)}>Cancel</button>
          <button className="button primary" disabled={!input.trim() || working}>{dialog === 'fen' ? 'Load position' : 'Load game'}</button></div>
      </form>}
      {dialog === 'promotion' && <div className="promotion-options">
        {['q', 'r', 'b', 'n'].map(type => {
          const selected = promotion.find(uci => uci.endsWith(type));
          const label = { q: 'Queen', r: 'Rook', b: 'Bishop', n: 'Knight' }[type];
          return <button key={type} disabled={!selected} onClick={() => selected && void move(selected)}>
            <Piece type={type} color={player} />{label}</button>;
        })}
      </div>}
      {dialog === 'pgn-export' && <>
        <p>Copy the selected PGN and paste it under Load PGN in Chess.com Analysis.</p>
        <textarea aria-label="PGN to copy" rows={6} readOnly value={input}
          onFocus={event => event.target.select()} autoFocus />
        <div className="dialog-actions"><a className="button primary" href={chessAnalysis}
          target="_blank" rel="noopener noreferrer">Open Chess.com Analysis</a></div>
      </>}
    </Modal>}
  </>;
}
