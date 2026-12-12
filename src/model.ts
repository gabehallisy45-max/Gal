import { Chess } from 'chess.js';

export type Color = 'white' | 'black';
export type Profile = 'Competitive' | 'Tal' | 'Extreme' | 'DK';
export type Mode = 'play' | 'analysis' | 'review' | 'settings';
export type Preset = 'untimed' | '1+0' | '1+1' | '2+1' | '3+0' | '3+2' | '5+0' | '5+5' | '10+0' | '10+5' | '15+10' | '30+0';
export type Preferences = {
  profile: Profile; aggression: number; creativity: number; sacrifice: number;
  queen_sacrifice: number; max_loss: number; candidates: number; depth: number; time_ms: number;
};

export const defaults: Preferences = {
  profile: 'Tal', aggression: 100, creativity: 100, sacrifice: 100, queen_sacrifice: 100,
  max_loss: -1, candidates: 6, depth: 0, time_ms: 1200,
};
export const initialFen = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1';
export const presets: Preset[] = ['untimed', '1+0', '1+1', '2+1', '3+0', '3+2', '5+0', '5+5', '10+0', '10+5', '15+10', '30+0'];
export const other = (color: Color): Color => color === 'white' ? 'black' : 'white';
export const colorLabel = (color: Color) => color === 'white' ? 'White' : 'Black';
export const presetLabel = (preset: Preset) => preset === 'untimed' ? 'Untimed' : preset;

export type Ply = { uci: string; san: string; number: number; color: Color; capture: string | null; fen: string };
export type Position = { initial_fen: string; fen: string; history: Ply[]; pgn?: string };
export type Score = { cp: number | null; mate: number | null };
export type Line = { move: string; san: string; pv: string[]; score: Score; depth: number };
export type Candidate = Line & {
  loss_cp: number | null; sacrifice: string; personality: number; verification: string;
  verification_score: Score | null; eligible: boolean; rejection: string; reasons: string[];
};
export type Report = {
  root_fen: string; turn: Color; reason: string; profile: Profile; selected_san: string | null;
  selected: Line | null; objective: Line | null; loss_cp: number | null; candidates: Candidate[];
  time_ms: number; nps: number | null; nodes: number | null;
};
export type Game = Position & {
  id: string; revision: number; player: Color; turn: Color; result: string; reason: string;
  preset: Preset; clock: { white: number; black: number; running: Color | null } | null;
  legal: string[]; can_claim: boolean; last_analysis: Report | null; pgn: string;
};
export type Config = {
  preferences: Preferences; defaults: Preferences; limits: { max_ms: number; max_depth: number };
  engine_ready: boolean; game: Game | null;
};

export class APIError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

export async function api<T>(path: string, payload?: unknown, method = 'POST', signal?: AbortSignal): Promise<T> {
  const response = await fetch(path, payload === undefined ? { signal } : {
    method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload), signal,
  });
  if (!response.ok) {
    let error = response.status === 503 ? 'Gal is temporarily unavailable.' : 'The request could not be completed.';
    try {
      const result = await response.json();
      if (typeof result.detail === 'string') error = result.detail;
    } catch { /* A proxy can return a non-JSON error. */ }
    throw new APIError(response.status, error);
  }
  return response.status === 204 ? undefined as T : response.json();
}

export function shownFen(position: Position, index: number) {
  return index <= 0 ? position.initial_fen : position.history[index - 1]?.fen ?? position.fen;
}
export function sameBoard(a: string, b: string) {
  const first = a.split(' '), second = b.split(' ');
  if (first.slice(0, 3).join(' ') !== second.slice(0, 3).join(' ')) return false;
  if (first[3] === second[3]) return true;
  return new Chess(a).fen().split(' ')[3] === new Chess(b).fen().split(' ')[3];
}

export function scoreText(score?: Score | null) {
  if (score?.mate != null) return `${score.mate < 0 ? '−' : '+'}M${Math.abs(score.mate)}`;
  if (score?.cp == null) return '—';
  return `${score.cp < 0 ? '−' : score.cp > 0 ? '+' : ''}${(Math.abs(score.cp) / 100).toFixed(2)}`;
}

export function saveLocal(key: string, value: unknown) {
  try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* Storage is optional. */ }
}
export function loadLocal<T>(key: string): T | null {
  try { return JSON.parse(localStorage.getItem(key) ?? 'null') as T | null; } catch { return null; }
}
