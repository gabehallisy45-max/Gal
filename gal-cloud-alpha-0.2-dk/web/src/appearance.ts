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

const opticalTransform: Record<keyof typeof silhouettes, string> = {
  "K": "matrix(0.93023 0 0 0.99078 3.48837 1.45161)",
  "Q": "matrix(0.89552 0 0 0.94195 5.22388 5.96386)",
  "R": "matrix(1.00275 0 0 1.05398 -0.13736 -4.38817)",
  "B": "matrix(1.04790 0 0 0.97902 -2.39521 2.53846)",
  "N": "matrix(0.98985 0 0 0.95672 3.47716 4.59909)",
  "P": "matrix(1.08844 0 0 1.04520 -4.42177 -3.57627)"
};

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
// Classic: Colin M. L. Burnett (Cburnett), GPL-2.0-or-later. Original artwork
// retained; only its outer canvas is normalized. See public/pieces/NOTICE.txt
// and GPL-2.0.txt for attribution and license.
const classicPieces: Record<string, string> = {
  "wK": "<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"100\" height=\"100\" viewBox=\"0 0 100 100\"><g transform=\"matrix(1.03359 0 0 1.09974 -1.57623 -5.75703)\"><svg width=\"100\" height=\"100\" viewBox=\"0 0 45 45\" style=\"color-scheme:light only\"><g fill=\"none\" fill-rule=\"evenodd\" stroke=\"#000\" stroke-linecap=\"round\" stroke-linejoin=\"round\" stroke-width=\"1.5\"><path stroke-linejoin=\"miter\" d=\"M22.5 11.63V6M20 8h5\"/><path fill=\"#fff\" stroke-linecap=\"butt\" stroke-linejoin=\"miter\" d=\"M22.5 25s4.5-7.5 3-10.5c0 0-1-2.5-3-2.5s-3 2.5-3 2.5c-1.5 3 3 10.5 3 10.5\"/><path fill=\"#fff\" d=\"M11.5 37c5.5 3.5 15.5 3.5 21 0v-7s9-4.5 6-10.5c-4-6.5-13.5-3.5-16 4V27v-3.5c-3.5-7.5-13-10.5-16-4-3 6 5 10 5 10z\"/><path d=\"M11.5 30c5.5-3 15.5-3 21 0m-21 3.5c5.5-3 15.5-3 21 0m-21 3.5c5.5-3 15.5-3 21 0\"/></g></svg></g></svg>",
  "bR": "<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"100\" height=\"100\" viewBox=\"0 0 100 100\"><g transform=\"matrix(1.15142 0 0 1.16976 -7.57098 -10.40656)\"><svg width=\"100\" height=\"100\" viewBox=\"0 0 45 45\" style=\"color-scheme:light only\"><g fill-rule=\"evenodd\" stroke=\"#000\" stroke-linecap=\"round\" stroke-linejoin=\"round\" stroke-width=\"1.5\"><path stroke-linecap=\"butt\" d=\"M9 39h27v-3H9zm3.5-7 1.5-2.5h17l1.5 2.5zm-.5 4v-4h21v4z\"/><path stroke-linecap=\"butt\" stroke-linejoin=\"miter\" d=\"M14 29.5v-13h17v13z\"/><path stroke-linecap=\"butt\" d=\"M14 16.5 11 14h23l-3 2.5zM11 14V9h4v2h5V9h5v2h5V9h4v5z\"/><path fill=\"none\" stroke=\"#ececec\" stroke-linejoin=\"miter\" stroke-width=\"1\" d=\"M12 35.5h21m-20-4h19m-18-2h17m-17-13h17M11 14h23\"/></g></svg></g></svg>",
  "bB": "<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"100\" height=\"100\" viewBox=\"0 0 100 100\"><g transform=\"matrix(0.91146 0 0 1.08387 4.42708 -2.38065)\"><svg width=\"100\" height=\"100\" viewBox=\"0 0 45 45\" style=\"color-scheme:light only\"><g fill=\"none\" fill-rule=\"evenodd\" stroke=\"#000\" stroke-linecap=\"round\" stroke-linejoin=\"round\" stroke-width=\"1.5\"><g fill=\"#000\" stroke-linecap=\"butt\"><path d=\"M9 36c3.4-1 10.1.4 13.5-2 3.4 2.4 10.1 1 13.5 2 0 0 1.6.5 3 2-.7 1-1.6 1-3 .5-3.4-1-10.1.5-13.5-1-3.4 1.5-10.1 0-13.5 1-1.4.5-2.3.5-3-.5 1.4-2 3-2 3-2z\"/><path d=\"M15 32c2.5 2.5 12.5 2.5 15 0 .5-1.5 0-2 0-2 0-2.5-2.5-4-2.5-4 5.5-1.5 6-11.5-5-15.5-11 4-10.5 14-5 15.5 0 0-2.5 1.5-2.5 4 0 0-.5.5 0 2z\"/><path d=\"M25 8a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0z\"/></g><path stroke=\"#ececec\" stroke-linejoin=\"miter\" d=\"M17.5 26h10M15 30h15m-7.5-14.5v5M20 18h5\"/></g></svg></g></svg>",
  "wB": "<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"100\" height=\"100\" viewBox=\"0 0 100 100\"><g transform=\"matrix(0.91146 0 0 1.08387 4.42708 -2.38065)\"><svg width=\"100\" height=\"100\" viewBox=\"0 0 45 45\" style=\"color-scheme:light only\"><g fill=\"none\" fill-rule=\"evenodd\" stroke=\"#000\" stroke-linecap=\"round\" stroke-linejoin=\"round\" stroke-width=\"1.5\"><g fill=\"#fff\" stroke-linecap=\"butt\"><path d=\"M9 36c3.39-.97 10.11.43 13.5-2 3.39 2.43 10.11 1.03 13.5 2 0 0 1.65.54 3 2-.68.97-1.65.99-3 .5-3.39-.97-10.11.46-13.5-1-3.39 1.46-10.11.03-13.5 1-1.35.49-2.32.47-3-.5 1.35-1.94 3-2 3-2z\"/><path d=\"M15 32c2.5 2.5 12.5 2.5 15 0 .5-1.5 0-2 0-2 0-2.5-2.5-4-2.5-4 5.5-1.5 6-11.5-5-15.5-11 4-10.5 14-5 15.5 0 0-2.5 1.5-2.5 4 0 0-.5.5 0 2z\"/><path d=\"M25 8a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0z\"/></g><path stroke-linejoin=\"miter\" d=\"M17.5 26h10M15 30h15m-7.5-14.5v5M20 18h5\"/></g></svg></g></svg>",
  "wP": "<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"100\" height=\"100\" viewBox=\"0 0 100 100\"><g transform=\"matrix(1.17216 0 0 1.03933 -8.60806 -0.01966)\"><svg width=\"100\" height=\"100\" viewBox=\"0 0 45 45\" style=\"color-scheme:light only\"><path fill=\"#fff\" stroke=\"#000\" stroke-linecap=\"round\" stroke-width=\"1.5\" d=\"M22.5 9c-2.21 0-4 1.79-4 4 0 .89.29 1.71.78 2.38C17.33 16.5 16 18.59 16 21c0 2.03.94 3.84 2.41 5.03-3 1.06-7.41 5.55-7.41 13.47h23c0-7.92-4.41-12.41-7.41-13.47 1.47-1.19 2.41-3 2.41-5.03 0-2.41-1.33-4.5-3.28-5.62.49-.67.78-1.49.78-2.38 0-2.21-1.79-4-4-4z\"/></svg></g></svg>",
  "wN": "<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"100\" height=\"100\" viewBox=\"0 0 100 100\"><g transform=\"matrix(1.04558 0 0 1.12601 -1.12869 -6.53887)\"><svg width=\"100\" height=\"100\" viewBox=\"0 0 45 45\" style=\"color-scheme:light only\"><g fill=\"none\" fill-rule=\"evenodd\" stroke=\"#000\" stroke-linecap=\"round\" stroke-linejoin=\"round\" stroke-width=\"1.5\"><path fill=\"#fff\" d=\"M22 10c10.5 1 16.5 8 16 29H15c0-9 10-6.5 8-21\"/><path fill=\"#fff\" d=\"M24 18c.38 2.91-5.55 7.37-8 9-3 2-2.82 4.34-5 4-1.042-.94 1.41-3.04 0-3-1 0 .19 1.23-1 2-1 0-4.003 1-4-4 0-2 6-12 6-12s1.89-1.9 2-3.5c-.73-.994-.5-2-.5-3 1-1 3 2.5 3 2.5h2s.78-1.992 2.5-3c1 0 1 3 1 3\"/><path fill=\"#000\" d=\"M9.5 25.5a.5.5 0 1 1-1 0 .5.5 0 1 1 1 0m5.433-9.75a.5 1.5 30 1 1-.866-.5.5 1.5 30 1 1 .866.5\"/></g></svg></g></svg>",
  "wQ": "<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"100\" height=\"100\" viewBox=\"0 0 100 100\"><g transform=\"matrix(0.98131 0 0 1.09694 0.93458 -4.51786)\"><svg width=\"100\" height=\"100\" viewBox=\"0 0 45 45\" style=\"color-scheme:light only\"><g fill=\"#fff\" fill-rule=\"evenodd\" stroke=\"#000\" stroke-linecap=\"round\" stroke-linejoin=\"round\" stroke-width=\"1.5\"><path d=\"M8 12a2 2 0 1 1-4 0 2 2 0 1 1 4 0m16.5-4.5a2 2 0 1 1-4 0 2 2 0 1 1 4 0M41 12a2 2 0 1 1-4 0 2 2 0 1 1 4 0M16 8.5a2 2 0 1 1-4 0 2 2 0 1 1 4 0M33 9a2 2 0 1 1-4 0 2 2 0 1 1 4 0\"/><path stroke-linecap=\"butt\" d=\"M9 26c8.5-1.5 21-1.5 27 0l2-12-7 11V11l-5.5 13.5-3-15-3 15-5.5-14V25L7 14z\"/><path stroke-linecap=\"butt\" d=\"M9 26c0 2 1.5 2 2.5 4 1 1.5 1 1 .5 3.5-1.5 1-1.5 2.5-1.5 2.5-1.5 1.5.5 2.5.5 2.5 6.5 1 16.5 1 23 0 0 0 1.5-1 0-2.5 0 0 .5-1.5-1-2.5-.5-2.5-.5-2 .5-3.5 1-2 2.5-2 2.5-4-8.5-1.5-18.5-1.5-27 0z\"/><path fill=\"none\" d=\"M11.5 30c3.5-1 18.5-1 22 0M12 33.5c6-1 15-1 21 0\"/></g></svg></g></svg>",
  "wR": "<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"100\" height=\"100\" viewBox=\"0 0 100 100\"><g transform=\"matrix(1.15142 0 0 1.16976 -7.57098 -10.40656)\"><svg width=\"100\" height=\"100\" viewBox=\"0 0 45 45\" style=\"color-scheme:light only\"><g fill=\"#fff\" fill-rule=\"evenodd\" stroke=\"#000\" stroke-linecap=\"round\" stroke-linejoin=\"round\" stroke-width=\"1.5\"><path stroke-linecap=\"butt\" d=\"M9 39h27v-3H9zm3-3v-4h21v4zm-1-22V9h4v2h5V9h5v2h5V9h4v5\"/><path d=\"m34 14-3 3H14l-3-3\"/><path stroke-linecap=\"butt\" stroke-linejoin=\"miter\" d=\"M31 17v12.5H14V17\"/><path d=\"m31 29.5 1.5 2.5h-20l1.5-2.5\"/><path fill=\"none\" stroke-linejoin=\"miter\" d=\"M11 14h23\"/></g></svg></g></svg>",
  "bQ": "<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"100\" height=\"100\" viewBox=\"0 0 100 100\"><g transform=\"matrix(0.98131 0 0 1.07500 0.93458 -5.47000)\"><svg width=\"100\" height=\"100\" viewBox=\"0 0 45 45\" style=\"color-scheme:light only\"><g fill-rule=\"evenodd\" stroke=\"#000\" stroke-linecap=\"round\" stroke-linejoin=\"round\" stroke-width=\"1.5\"><g stroke=\"none\"><circle cx=\"6\" cy=\"12\" r=\"2.75\"/><circle cx=\"14\" cy=\"9\" r=\"2.75\"/><circle cx=\"22.5\" cy=\"8\" r=\"2.75\"/><circle cx=\"31\" cy=\"9\" r=\"2.75\"/><circle cx=\"39\" cy=\"12\" r=\"2.75\"/></g><path stroke-linecap=\"butt\" d=\"M9 26c8.5-1.5 21-1.5 27 0l2.5-12.5L31 25l-.3-14.1-5.2 13.6-3-14.5-3 14.5-5.2-13.6L14 25 6.5 13.5z\"/><path stroke-linecap=\"butt\" d=\"M9 26c0 2 1.5 2 2.5 4 1 1.5 1 1 .5 3.5-1.5 1-1.5 2.5-1.5 2.5-1.5 1.5.5 2.5.5 2.5 6.5 1 16.5 1 23 0 0 0 1.5-1 0-2.5 0 0 .5-1.5-1-2.5-.5-2.5-.5-2 .5-3.5 1-2 2.5-2 2.5-4-8.5-1.5-18.5-1.5-27 0z\"/><path fill=\"none\" stroke-linecap=\"butt\" d=\"M11 38.5a35 35 1 0 0 23 0\"/><path fill=\"none\" stroke=\"#ececec\" d=\"M11 29a35 35 1 0 1 23 0m-21.5 2.5h20m-21 3a35 35 1 0 0 22 0m-23 3a35 35 1 0 0 24 0\"/></g></svg></g></svg>",
  "bP": "<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"100\" height=\"100\" viewBox=\"0 0 100 100\"><g transform=\"matrix(1.17216 0 0 1.03933 -8.60806 -0.01966)\"><svg width=\"100\" height=\"100\" viewBox=\"0 0 45 45\" style=\"color-scheme:light only\"><path stroke=\"#000\" stroke-linecap=\"round\" stroke-width=\"1.5\" d=\"M22.5 9a4 4 0 0 0-3.22 6.38 6.48 6.48 0 0 0-.87 10.65c-3 1.06-7.41 5.55-7.41 13.47h23c0-7.92-4.41-12.41-7.41-13.47a6.46 6.46 0 0 0-.87-10.65A4.01 4.01 0 0 0 22.5 9z\"/></svg></g></svg>",
  "bN": "<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"100\" height=\"100\" viewBox=\"0 0 100 100\"><g transform=\"matrix(1.04558 0 0 1.12601 -1.12869 -6.53887)\"><svg width=\"100\" height=\"100\" viewBox=\"0 0 45 45\" style=\"color-scheme:light only\"><g fill=\"none\" fill-rule=\"evenodd\" stroke=\"#000\" stroke-linecap=\"round\" stroke-linejoin=\"round\" stroke-width=\"1.5\"><path fill=\"#000\" d=\"M22 10c10.5 1 16.5 8 16 29H15c0-9 10-6.5 8-21\"/><path fill=\"#000\" d=\"M24 18c.38 2.91-5.55 7.37-8 9-3 2-2.82 4.34-5 4-1.04-.94 1.41-3.04 0-3-1 0 .19 1.23-1 2-1 0-4 1-4-4 0-2 6-12 6-12s1.89-1.9 2-3.5c-.73-1-.5-2-.5-3 1-1 3 2.5 3 2.5h2s.78-2 2.5-3c1 0 1 3 1 3\"/><path fill=\"#ececec\" stroke=\"#ececec\" d=\"M9.5 25.5a.5.5 0 1 1-1 0 .5.5 0 1 1 1 0m5.43-9.75a.5 1.5 30 1 1-.86-.5.5 1.5 30 1 1 .86.5\"/><path fill=\"#ececec\" stroke=\"none\" d=\"m24.55 10.4-.45 1.45.5.15c3.15 1 5.65 2.49 7.9 6.75S35.75 29.06 35.25 39l-.05.5h2.25l.05-.5c.5-10.06-.88-16.85-3.25-21.34s-5.79-6.64-9.19-7.16z\"/></g></svg></g></svg>",
  "bK": "<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"100\" height=\"100\" viewBox=\"0 0 100 100\"><g transform=\"matrix(1.03359 0 0 1.09974 -1.57623 -5.75703)\"><svg width=\"100\" height=\"100\" viewBox=\"0 0 45 45\" style=\"color-scheme:light only\"><g fill=\"none\" fill-rule=\"evenodd\" stroke=\"#000\" stroke-linecap=\"round\" stroke-linejoin=\"round\" stroke-width=\"1.5\"><path stroke-linejoin=\"miter\" d=\"M22.5 11.6V6\"/><path fill=\"#000\" stroke-linecap=\"butt\" stroke-linejoin=\"miter\" d=\"M22.5 25s4.5-7.5 3-10.5c0 0-1-2.5-3-2.5s-3 2.5-3 2.5c-1.5 3 3 10.5 3 10.5\"/><path fill=\"#000\" d=\"M11.5 37a22.3 22.3 0 0 0 21 0v-7s9-4.5 6-10.5c-4-6.5-13.5-3.5-16 4V27v-3.5c-3.5-7.5-13-10.5-16-4-3 6 5 10 5 10z\"/><path stroke-linejoin=\"miter\" d=\"M20 8h5\"/><path stroke=\"#ececec\" d=\"M32 29.5s8.5-4 6-9.7C34.1 14 25 18 22.5 24.6v2.1-2.1C20 18 9.9 14 7 19.9c-2.5 5.6 4.8 9 4.8 9\"/><path stroke=\"#ececec\" d=\"M11.5 30c5.5-3 15.5-3 21 0m-21 3.5c5.5-3 15.5-3 21 0m-21 3.5c5.5-3 15.5-3 21 0\"/></g></svg></g></svg>"
};
const cache = new Map<string, string>();
export function piecePath(theme: Appearance['pieces'], piece: string): string {
  if (theme === 'classic') {
    const svg = classicPieces[piece];
    return svg ? `data:image/svg+xml,${encodeURIComponent(svg)}` : `/pieces/${piece}.svg?v=4`;
  }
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
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" width="100" height="100"><g fill="${body}" stroke="${outline}" stroke-width="2.7" stroke-linecap="round" stroke-linejoin="round"><g transform="${opticalTransform[type]}">${shape}</g></g></svg>`;
  const uri = `data:image/svg+xml,${encodeURIComponent(svg)}`;
  cache.set(key, uri);
  return uri;
}
