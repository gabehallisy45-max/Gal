import { loadLocal, saveLocal } from './model';

export const boardThemes = [
  { id: 'gal', name: 'Gal Red', light: '#c9b29b', dark: '#733941' },
  { id: 'green', name: 'Green', light: '#ebecd0', dark: '#779556' },
  { id: 'blue', name: 'Blue', light: '#dbe6ed', dark: '#7897b5' },
  { id: 'wood', name: 'Wood', light: '#e8ccaa', dark: '#a87548' },
  { id: 'walnut', name: 'Walnut', light: '#e5c49b', dark: '#785439' },
  { id: 'dark', name: 'Dark', light: '#b0b4ba', dark: '#424850' },
  { id: 'gray', name: 'Gray', light: '#e6e6e6', dark: '#92979f' },
  { id: 'purple', name: 'Purple', light: '#e7d9ed', dark: '#916ca5' },
  { id: 'sand', name: 'Sand', light: '#f4e2bf', dark: '#bd985d' },
  { id: 'ice', name: 'Ice', light: '#e2f2f5', dark: '#6da5b8' },
  { id: 'forest', name: 'Forest', light: '#dce7c7', dark: '#46704d' },
  { id: 'ocean', name: 'Ocean', light: '#d2e9e9', dark: '#287d92' },
  { id: 'rose', name: 'Rose', light: '#f2d8d8', dark: '#b36e80' },
  { id: 'slate', name: 'Slate', light: '#cdd6dc', dark: '#586b80' },
  { id: 'amber', name: 'Amber', light: '#fff0c9', dark: '#c58b36' },
  { id: 'high-contrast', name: 'High Contrast', light: '#ffffff', dark: '#494949' },
] as const;
export const pieceThemes = [
  { id: 'tournament', name: 'Standard' }, { id: 'classic', name: 'Classic' },
  { id: 'flat', name: 'Flat' }, { id: 'ivory', name: 'Ivory' },
  { id: 'slate', name: 'Slate' }, { id: 'gold', name: 'Gold' },
  { id: 'neon', name: 'Neon' },
] as const;
export type Appearance = { board: typeof boardThemes[number]['id']; pieces: typeof pieceThemes[number]['id'] };
export const defaultAppearance: Appearance = { board: 'green', pieces: 'tournament' };
export function loadAppearance(): Appearance {
  const current = loadLocal<Partial<Appearance>>('gal-appearance-v2');
  const old = loadLocal<Partial<Appearance>>('gal-appearance');
  const saved = current ?? (old?.board === 'gal' && old?.pieces === 'tournament' ? null : old);
  return {
    board: boardThemes.find(theme => theme.id === saved?.board)?.id ?? defaultAppearance.board,
    pieces: pieceThemes.find(theme => theme.id === saved?.pieces)?.id ?? defaultAppearance.pieces,
  };
}
export function saveAppearance(value: Appearance) { saveLocal('gal-appearance-v2', value); }
export function themeFor(appearance: Appearance) {
  return boardThemes.find(theme => theme.id === appearance.board) ?? boardThemes[0];
}

// Original broad-based, rounded chess silhouettes. One consistent optical
// baseline at y=91; pawns are intentionally shorter than the back rank.
// SVGs are self-contained, so no separate uploads or external assets are needed.
const silhouettes = {
  P: `<path d="M50 23c-8.8 0-15.8 7-15.8 15.7 0 6 3 10.7 8.5 13.8l-9 3.5c-3 1.4-3 6.1 1 7h8.6c-1 8-5.6 13.5-14.3 19.2C24 86 22 88 22 91h56c0-3-2-5-7-8.8C62.3 76.5 57.7 71 56.7 63h8.6c4-0.9 4-5.6 1-7l-9-3.5c5.5-3.1 8.5-7.8 8.5-13.8C65.8 30 58.8 23 50 23Z"/><path class="shade" d="M56 30c5 4 7 8 5 14-1 4-4 7-8 10l8 5h-9c0 12 5 20 14 26H53c-2-9-6-17-6-28 3-5 8-12 9-27Z"/><path class="glint" d="M39 37c1-5 5-9 10-9"/>`,
  R: `<path d="M20 17h15v12h8V16h14v13h8V17h15l-3 21c-1 6-5 8-10 8H33c-5 0-9-2-10-8Z"/><path d="M34 46h32l4 27 7 7c5 3 8 7 8 11H15c0-4 3-8 8-11l7-7Z"/><path class="shade" d="M57 47h7l4 27 9 9H61l-4-36Z"/><path class="detail" d="M24 38h52M30 74h40M23 81h54"/><path class="glint" d="M27 23l2 13M39 51l-3 20"/>`,
  N: `<path d="M17 91c-1-17 4-33 16-44l-7 6-9 1-8-9 15-20 12-10 3-9 11 8c14 0 26 10 31 22 5 12 3 29-3 43l7 12Z"/><path class="shade" d="M54 17c16 8 23 19 23 37 0 11-4 22-8 29H52c11-15 14-30 9-44-2-7-5-14-7-22Z"/><path class="detail" d="M19 80h61M33 47c8-4 13-11 15-19"/><circle cx="34" cy="28" r="3" fill="OUTLINE" stroke="none"/><path class="glint" d="M45 17c9 1 16 5 21 11"/>`,
  B: `<path d="M50 8c-4.4 0-8 3.6-8 8 0 3 1.5 5.5 4 7-7 6-17 17-17 30 0 11 5 17 13 21h16c8-4 13-10 13-21 0-13-10-24-17-30 2.5-1.5 4-4 4-7 0-4.4-3.6-8-8-8Z"/><path d="M42 74h16l11 6c8 1 13 5 13 11H18c0-6 5-10 13-11Z"/><path class="shade" d="M55 26c10 12 14 20 12 29-1 7-4 12-11 17h-9c11-14 14-27 8-46Z"/><path class="detail" d="M57 29c-7 10-11 19-11 28" stroke-width="4.5"/><path class="glint" d="M34 49c1-6 4-13 8-17M27 84h46"/>`,
  Q: `<circle cx="11" cy="29" r="6.5"/><circle cx="30" cy="15" r="6.5"/><circle cx="50" cy="9" r="6.5"/><circle cx="70" cy="15" r="6.5"/><circle cx="89" cy="29" r="6.5"/><path d="M13 35l13 37h48l13-37-16 13-1-26-13 22-7-27-7 27-13-22-1 26Z"/><path d="M26 72h48l4 9c5 1 8 5 8 10H14c0-5 3-9 8-10Z"/><path class="shade" d="M70 34l2 18 11-11-11 29H58Z"/><path class="detail" d="M25 72h50M23 81h54"/><path class="glint" d="M33 76h28"/>`,
  K: `<path d="M44 7h12v10h10v11H56v12H44V28H34V17h10Z"/><path fill-rule="evenodd" d="M50 43c-10-13-26-14-35-6-13 12-5 28 9 36h52c14-8 22-24 9-36-9-8-25-7-35 6ZM29 47c-8 0-9 8-3 14l14 8-2-17c-2-3-5-5-9-5Zm42 0c-4 0-7 2-9 5l-2 17 14-8c6-6 5-14-3-14Z"/><path d="M27 73h46l5 8c6 1 8 5 8 10H14c0-5 2-9 8-10Z"/><path class="shade" d="M70 75h3l5 8c3 1 5 3 6 6H58l5-6Z"/><path class="detail" d="M27 73h46M23 81h54"/><path class="glint" d="M20 40c5-3 10-3 15-1M28 85h45"/>`,
} as const;

type CustomTheme = Exclude<Appearance['pieces'], 'classic'>;
type Palette = readonly [body: string, outline: string, shade: string, highlight: string];
const colors: Record<CustomTheme, Record<'w' | 'b', Palette>> = {
  tournament: { w: ['#fafaf7','#424641','#d9dcd7','#ffffff'], b: ['#525650','#292d29','#363a36','#747972'] },
  flat: { w: ['#fafafa','#35383b','#ededed','#ffffff'], b: ['#30343a','#101217','#24272b','#60656c'] },
  ivory: { w: ['#fff5d6','#684a2f','#dec49b','#fffdf0'], b: ['#8a5e3a','#301c14','#4f2d1e','#bb8b62'] },
  slate: { w: ['#e1edf7','#33475c','#a9c0d1','#eefaff'], b: ['#5a728b','#192a3c','#273b54','#8eacc8'] },
  gold: { w: ['#fff3b9','#72531f','#d6b35a','#fff4c8'], b: ['#805025','#22150c','#442c1c','#b08755'] },
  neon: { w: ['#d6ffff','#146a75','#80d6d8','#f0ffff'], b: ['#594782','#d1a4ff','#302246','#a79bdc'] },
};
const cache = new Map<string, string>();
export function piecePath(theme: Appearance['pieces'], piece: string): string {
  if (theme === 'classic') return `/pieces/${piece}.svg?v=3`;
  const color = piece[0];
  const type = piece[1] as keyof typeof silhouettes;
  if ((color !== 'w' && color !== 'b') || !Object.hasOwn(silhouettes, type)) return `/pieces/${piece}.svg`;
  const key = `${theme}/${piece}`;
  const previous = cache.get(key);
  if (previous) return previous;
  const [body, outline, shade, highlight] = colors[theme][color];
  const shape = silhouettes[type].replaceAll('OUTLINE', outline)
    .replaceAll('class="shade"', `fill="${shade}" stroke="none"`)
    .replaceAll('class="detail"', `fill="none" stroke="${outline}"`)
    .replaceAll('class="glint"', `fill="none" stroke="${highlight}" stroke-width="2.1"`);
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" width="100" height="100"><g fill="${body}" stroke="${outline}" stroke-width="2.7" stroke-linecap="round" stroke-linejoin="round">${shape}</g></svg>`;
  const uri = `data:image/svg+xml,${encodeURIComponent(svg)}`;
  cache.set(key, uri);
  return uri;
}
