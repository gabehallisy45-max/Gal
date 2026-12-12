import { loadLocal, saveLocal, type Color, type Position, type Profile } from './model';
import type { Grade, ReviewMove } from './Review';

// Display targets only: no claim of human-ladder calibration or measured strength.
export const profileElo: Record<Profile, number> = {
  DK: 100, Competitive: 1800, Extreme: 1600, Tal: 2000,
};
export const defaultReference = 800;
export function readReference(): number {
  const value = loadLocal<number>('gal-reference-elo');
  return typeof value === 'number' && Number.isFinite(value)
    ? Math.max(100, Math.min(3000, Math.round(value))) : defaultReference;
}
export function saveReference(value: number) {
  saveLocal('gal-reference-elo', Math.max(100, Math.min(3000, Math.round(value))));
}

const quality: Record<Grade, number | null> = {
  genius: 1, amazing: 1, top: 1, superb: .90, solid: .75,
  theory: null, only: null, imprecise: .45, error: .25,
  overlooked: .15, horrible: 0, unrated: null,
};

export function performanceEstimate(moves: ReviewMove[], position: Position, side: Color, reference: number) {
  const values = moves.flatMap((move, i) => {
    if (position.history[i]?.color !== side) return [];
    const value = quality[move.grade];
    return value == null ? [] : [value];
  });
  // Exclude theory, forced and unrated moves. Avoid ratings for tiny samples.
  if (values.length < 8) return null;
  const mean = values.reduce((a, b) => a + b, 0) / values.length;
  // Transparent local heuristic: ±600 from the supplied reference at most,
  // 0.70 average is the neutral anchor. This is not Chess.com's formula.
  const offset = mean >= .70 ? (mean - .70) / .30 * 600 : (mean - .70) / .70 * 600;
  return { elo: Math.max(100, Math.min(3200, Math.round((reference + offset) / 50) * 50)),
           count: values.length };
}
