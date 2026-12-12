import { loadLocal, saveLocal } from './model';

export const boardThemes = [
  {
    "id": "gal",
    "name": "Gal Red",
    "light": "#c9b29b",
    "dark": "#733941"
  },
  {
    "id": "green",
    "name": "Green",
    "light": "#ebecd0",
    "dark": "#779556"
  },
  {
    "id": "blue",
    "name": "Blue",
    "light": "#dbe6ed",
    "dark": "#7897b5"
  },
  {
    "id": "wood",
    "name": "Wood",
    "light": "#e8ccaa",
    "dark": "#a87548"
  },
  {
    "id": "walnut",
    "name": "Walnut",
    "light": "#e5c49b",
    "dark": "#785439"
  },
  {
    "id": "dark",
    "name": "Dark",
    "light": "#b0b4ba",
    "dark": "#424850"
  },
  {
    "id": "gray",
    "name": "Gray",
    "light": "#e6e6e6",
    "dark": "#92979f"
  },
  {
    "id": "purple",
    "name": "Purple",
    "light": "#e7d9ed",
    "dark": "#916ca5"
  },
  {
    "id": "sand",
    "name": "Sand",
    "light": "#f4e2bf",
    "dark": "#bd985d"
  },
  {
    "id": "ice",
    "name": "Ice",
    "light": "#e2f2f5",
    "dark": "#6da5b8"
  },
  {
    "id": "forest",
    "name": "Forest",
    "light": "#dce7c7",
    "dark": "#46704d"
  },
  {
    "id": "ocean",
    "name": "Ocean",
    "light": "#d2e9e9",
    "dark": "#287d92"
  },
  {
    "id": "rose",
    "name": "Rose",
    "light": "#f2d8d8",
    "dark": "#b36e80"
  },
  {
    "id": "slate",
    "name": "Slate",
    "light": "#cdd6dc",
    "dark": "#586b80"
  },
  {
    "id": "amber",
    "name": "Amber",
    "light": "#fff0c9",
    "dark": "#c58b36"
  },
  {
    "id": "high-contrast",
    "name": "High Contrast",
    "light": "#ffffff",
    "dark": "#494949"
  }
] as const;
export const pieceThemes = [
  {
    "id": "tournament",
    "name": "Standard"
  },
  {
    "id": "classic",
    "name": "Classic"
  },
  {
    "id": "flat",
    "name": "Flat"
  },
  {
    "id": "ivory",
    "name": "Ivory"
  },
  {
    "id": "slate",
    "name": "Slate"
  },
  {
    "id": "gold",
    "name": "Gold"
  },
  {
    "id": "neon",
    "name": "Neon"
  }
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
export function piecePath(theme: Appearance['pieces'], piece: string) {
  return theme === 'classic' ? `/pieces/${piece}.svg?v=3` : `/pieces/${theme}/${piece}.svg?v=3`;
}
export function themeFor(appearance: Appearance) {
  return boardThemes.find(theme => theme.id === appearance.board) ?? boardThemes[0];
}
