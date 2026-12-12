import { useEffect, useRef, useState } from 'react';
import { GalBoard } from './Board';
import { api, APIError, colorLabel, initialFen, type Color, type Position } from './model';
import './friends.css';

type FriendGame = Position & { id: string; color: Color; turn: Color; revision: number; joined: boolean;
  result: string; reason: string; legal: string[]; can_claim: boolean; invite: string | null };
type Seat = { id: string; token: string };
type Enter = { token: string; game: FriendGame };
const storageKey = 'gal-friend-seat';
function readSeat(): Seat | null {
  try { return JSON.parse(sessionStorage.getItem(storageKey) ?? 'null'); } catch { return null; }
}
function storeSeat(value: Seat | null) {
  try { if (value) sessionStorage.setItem(storageKey, JSON.stringify(value)); else sessionStorage.removeItem(storageKey); } catch { /* optional storage */ }
}
const inviteFrom = (value: string) => value.trim().split('#').pop() ?? '';
const errorText = (err: unknown) => err instanceof APIError ? err.message : 'Connection interrupted. Try again.';
export default function Friends() {
  const [seat, setSeat] = useState<Seat | null>(() => location.hash ? null : readSeat());
  const [game, setGame] = useState<FriendGame | null>(null);
  const [code, setCode] = useState(() => inviteFrom(location.hash));
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [promotion, setPromotion] = useState<string[]>([]);
  const [copied, setCopied] = useState(false);
  const mutation = useRef(false);
  const generation = useRef(0);
  const latest = useRef<FriendGame | null>(null);
  function accept(next: FriendGame) {
    if (!latest.current || next.id !== latest.current.id || next.revision >= latest.current.revision) {
      latest.current = next; setGame(next);
    }
  }
  useEffect(() => {
    if (!seat) return;
    const version = generation.current;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      try {
        if (!mutation.current) {
          const next = await api<FriendGame>('/api/friends/' + seat.id + '/state', { token: seat.token });
          if (!stopped && generation.current === version) { accept(next); setError(''); }
        }
      } catch (err) {
        if (!stopped && generation.current === version) {
          setError(errorText(err));
          if (err instanceof APIError && (err.status === 404 || err.status === 403)) {
            storeSeat(null); setSeat(null); latest.current = null; setGame(null); return;
          }
        }
      }
      if (!stopped) timer = setTimeout(poll, 1800);
    };
    void poll();
    return () => { stopped = true; clearTimeout(timer); };
  }, [seat]);

  async function enter(join: boolean) {
    if (mutation.current) return;
    const input = inviteFrom(code);
    if (join && !/^[A-Za-z0-9_-]{43}$/.test(input)) { setError('Paste the full invite link or code.'); return; }
    mutation.current = true; setBusy(true); setError('');
    try {
      const response = await api<Enter>('/api/friends/' + (join ? 'join' : 'create'), join ? { code: input } : {});
      const next = { id: response.game.id, token: response.token };
      generation.current++; latest.current = null;
      storeSeat(next); accept(response.game); setSeat(next); setCode('');
      history.replaceState({}, '', '/friends');
    } catch (err) { setError(errorText(err)); }
    finally { mutation.current = false; setBusy(false); }
  }

  async function act(action: 'move' | 'resign' | 'claim', uci?: string) {
    if (!seat || !game || mutation.current) return;
    mutation.current = true; setBusy(true); setError(''); setPromotion([]);
    try {
      accept(await api<FriendGame>('/api/friends/' + seat.id + '/' + action,
        { token: seat.token, revision: game.revision, ...(uci ? { uci } : {}) }));
    } catch (err) { setError(errorText(err)); }
    finally { mutation.current = false; setBusy(false); }
  }

  function leave() {
    if (busy) return;
    generation.current++; latest.current = null; storeSeat(null); setSeat(null); setGame(null); setError(''); setPromotion([]); setCopied(false);
  }

  const link = game?.invite ? location.origin + '/friends#' + game.invite : '';
  const active = !!game?.joined && game.result === '*';
  const blocked = !active || game?.turn !== game?.color || busy || !!error || promotion.length > 0;
  const last = game?.history.at(-1)?.uci;
  const status = !game ? (seat ? 'Reconnecting to your game…' : 'Create or join a private game.')
    : game.result !== '*' ? game.result + ' · ' + game.reason : !game.joined ? 'Waiting for your friend'
    : game.turn === game.color ? 'Your turn' : "Friend's turn";
  return <>
    <header className="site-header"><div className="header-content">
      <a className="brand" href="/" aria-label="Gal home"><img src="/gal.svg" alt="" /><strong>GAL</strong></a>
      <nav aria-label="Main navigation"><a href="/">Play</a><a href="/friends" aria-current="page">Friends</a>
        <a href="/analysis">Analysis</a><a href="/review">Review</a><a href="/settings">Settings</a></nav>
    </div></header>
    <main className="workspace friend-workspace">
      <section className="friend-board" aria-label="Friend game board">
        <GalBoard fen={game?.fen ?? initialFen} orientation={game?.color ?? 'white'} last={last}
          outcome={game ? { id: game.id, result: game.result, player: game.color } : undefined}
          legal={game?.legal ?? []} blocked={blocked} onMove={uci => void act('move', uci)} onPromotion={setPromotion} />
      </section>
      <section className="panel friend-panel">
        <h1>Play a friend</h1><p>Private, untimed chess for two players. No accounts or matchmaking.</p>
        <strong role="status">{status}</strong>
        {error && <div role="alert" className="alert">{error}</div>}
        {!seat && <>
          <button className="button primary" disabled={busy} onClick={() => void enter(false)}>Create private game</button>
          <label htmlFor="friend-code">Friend invite link or code</label>
          <input id="friend-code" value={code} onChange={e => setCode(e.target.value)} />
          <button className="button secondary" disabled={busy || !code.trim()} onClick={() => void enter(true)}>Join game</button>
        </>}
        {link && <>
          <label htmlFor="friend-invite">Share this private invite with your friend</label>
          <input id="friend-invite" readOnly value={link} onFocus={e => e.target.select()} />
          <button className="button primary" onClick={async () => {
            try { await navigator.clipboard.writeText(link); setCopied(true); } catch { setError('Select and copy the link manually.'); }
          }}>{copied ? 'Copied' : 'Copy invite link'}</button>
        </>}
        {game && <p>You are {colorLabel(game.color)} · {game.history.length} half-moves</p>}
        {promotion.length > 0 && <div className="friend-actions">
          {promotion.map(uci => <button key={uci} className="button secondary" onClick={() => void act('move', uci)}>
            {({q:'Queen',r:'Rook',b:'Bishop',n:'Knight'} as Record<string,string>)[uci[4]]}</button>)}
          <button className="button secondary" onClick={() => setPromotion([])}>Cancel</button>
        </div>}
        {game?.history.length ? <div className="friend-history" aria-label="Move history">
          {game.history.map((move, i) => <span key={i}>{move.color === 'white' ? move.number + '. ' : ''}{move.san} </span>)}
        </div> : null}
        {active && <div className="friend-actions">
          {game?.can_claim && <button className="button secondary" disabled={busy} onClick={() => void act('claim')}>Claim draw</button>}
          <button className="button secondary" disabled={busy} onClick={() => { if (window.confirm('Resign this game?')) void act('resign'); }}>Resign</button>
        </div>}
        {seat && <button className="button secondary" disabled={busy} onClick={() => {
          if (!active || window.confirm('Leave this game? You will lose access to your seat.')) leave();
        }}>Leave game</button>}
        <small>Games are temporary and may disappear when the server restarts. Share the invite only with the person you want to play.</small>
        <a href="/">Back to Gal engine</a>
      </section>
    </main>
  </>;
}
