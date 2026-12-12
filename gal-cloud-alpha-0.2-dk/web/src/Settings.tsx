import { RotateCcw, Save, SlidersHorizontal, Timer } from 'lucide-react';
import { useState } from 'react';
import { type Preferences, type Profile } from './model';
import { profileElo, readReference, saveReference } from './ratings';
import { boardThemes, pieceThemes, loadAppearance, saveAppearance, defaultAppearance, themeFor, piecePath, type Appearance } from './appearance';

function AppearanceSettings() {
  const [appearance, setAppearance] = useState(loadAppearance);
  const theme = themeFor(appearance);
  function apply(value: Appearance) { setAppearance(value); saveAppearance(value); }
  return <section className="panel settings-panel">
    <div className="panel-header"><h2>Board and pieces</h2></div>
    <div className="appearance-settings">
      <div className="appearance-preview" aria-label="Theme preview">
        {['wK','wQ','bN','bP','bR','wB','wP','bK'].map((piece, i) =>
          <div key={i} style={{ backgroundColor: ((i % 4) + Math.floor(i / 4)) % 2 ? theme.dark : theme.light }}>
            <img className={`board-piece piece-${piece[1]} theme-${appearance.pieces}`} src={piecePath(appearance.pieces, piece)} alt={piece} />
          </div>)}
      </div>
      <div className="appearance-selectors">
        <label>Board theme<select value={appearance.board} onChange={event => apply({ ...appearance, board: event.target.value as Appearance['board'] })}>
          {boardThemes.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
        <label>Piece set<select value={appearance.pieces} onChange={event => apply({ ...appearance, pieces: event.target.value as Appearance['pieces'] })}>
          {pieceThemes.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
        <button className="button secondary" type="button" onClick={() => apply(defaultAppearance)}>Reset appearance</button>
        <small>Saved automatically on this device.</small>
      </div>
    </div>
  </section>;
}

const profiles: { name: Profile; loss: number; description: string }[] = [
  { name: 'Competitive', loss: 15, description: 'Keeps close to the objective leader.' },
  { name: 'Tal', loss: 45, description: 'Flagship attacking mode: strongest aggression, creative sacrifices and tight objective safeguards.' },
  { name: 'Extreme', loss: 90, description: 'Experimental risk-taking with a wider objective loss allowance but lower attack weights than Tal.' },
  { name: 'DK', loss: 0, description: 'Deliberately plays inaccuracies or worse whenever possible, with a preference for throwing away its queen.' },
];
const weights = [
  { key: 'aggression', label: 'Aggression', tip: 'Weight for king pressure and forcing play.' },
  { key: 'creativity', label: 'Creativity', tip: 'Weight for moves that create less obvious threats.' },
  { key: 'sacrifice', label: 'Sacrifice preference', tip: 'Weight for verified or well-supported material concessions.' },
  { key: 'queen_sacrifice', label: 'Queen sacrifice preference', tip: 'Additional weight when a queen sacrifice passes the safety checks.' },
] as const;

function Slider({ label, tip, value, min, max, step = 1, display, onChange }: {
  label: string; tip: string; value: number; min: number; max: number; step?: number; display: string;
  onChange: (value: number) => void;
}) {
  return <label className="slider-row">
    <div><b>{label}</b><output>{display}</output></div>
    <input aria-label={label} type="range" value={value} min={min} max={max} step={step}
      onChange={event => onChange(event.target.valueAsNumber)} />
    <span>{tip}</span>
  </label>;
}

export function SettingsPage({ value, defaults, limits, onSave }: {
  value: Preferences; defaults: Preferences; limits: { max_ms: number; max_depth: number };
  onSave: (value: Preferences) => Promise<boolean>;
}) {
  const [draft, setDraft] = useState(value);
  const [reference, setReference] = useState(readReference);
  const [saving, setSaving] = useState(false);
  const change = <K extends keyof Preferences,>(key: K, value: Preferences[K]) => setDraft(old => ({ ...old, [key]: value }));
  const changed = JSON.stringify(draft) !== JSON.stringify(value);
  return <form className="settings-page" onSubmit={async event => {
    event.preventDefault(); setSaving(true);
    try { await onSave(draft); } finally { setSaving(false); }
  }}>
    <section className="panel settings-panel">
      <div className="panel-header"><h2>Playing profile</h2></div>
      <div className="profiles">{profiles.map(profile =>
        <label className={draft.profile === profile.name ? 'profile-option active' : 'profile-option'} key={profile.name}>
          <input type="radio" name="profile" checked={draft.profile === profile.name}
            onChange={() => change('profile', profile.name)} value={profile.name} />
          <div><b>{profile.name}</b><span>{profile.description}</span><span>Target Elo ~{profileElo[profile.name]} · uncalibrated</span></div><strong>{profile.name === 'DK' ? 'Bad moves' : `${profile.loss} cp`}</strong>
        </label>)}</div>
    </section>
    <section className="panel settings-panel"><div className="panel-header"><h2>Rating reference</h2></div>
      <div className="rating-reference"><label htmlFor="reference-elo">Your Chess.com rating (optional reference)</label>
        <input id="reference-elo" type="number" min={100} max={3000} step={50} value={reference}
          onChange={event => { if (Number.isFinite(event.target.valueAsNumber)) setReference(event.target.valueAsNumber); }}
          onBlur={() => { const next = Math.max(100, Math.min(3000, reference)); setReference(next); saveReference(next); }} />
        <small>Stored on this device. Used to anchor Gal's game estimates, not to update your Chess.com account.</small>
      </div></section>
    <AppearanceSettings />
    <div className="settings-grid">
      <section className="panel settings-panel">
        <div className="panel-header"><h2><SlidersHorizontal size={18} /> Personality</h2></div>
        <div className="slider-list">{draft.profile === 'DK' && <p>These personality controls are ignored in DK mode.</p>}{weights.map(({ key, label, tip }) => <Slider key={key}
          label={label} tip={tip} value={draft[key]} min={0} max={200} display={`${draft[key]}%`}
          onChange={value => change(key, value)} />)}
          <Slider label="Maximum objective loss" tip="Use the profile default or set a ceiling in centipawns."
            value={draft.max_loss} min={-1} max={300} display={draft.max_loss < 0 ? 'Profile default' : `${draft.max_loss} cp`}
            onChange={value => change('max_loss', value)} />
        </div>
      </section>
      <section className="panel settings-panel">
        <div className="panel-header"><h2><Timer size={18} /> Calculation</h2></div>
        <div className="slider-list">
          <Slider label="Search time" tip="Maximum search time per move. The game clock may require less."
            value={draft.time_ms} min={100} max={limits.max_ms} step={50} display={`${draft.time_ms} ms`}
            onChange={value => change('time_ms', value)} />
          <Slider label="Calculation depth" tip="Choose Auto to use the time budget up to the server depth ceiling."
            value={draft.depth} min={0} max={limits.max_depth} display={draft.depth ? String(draft.depth) : 'Auto'}
            onChange={value => change('depth', value)} />
          <Slider label="Candidate count" tip="Maximum principal variations for normal profiles. DK scans all legal moves and prefers negatively rated alternatives."
            value={draft.candidates} min={1} max={8} display={String(draft.candidates)}
            onChange={value => change('candidates', value)} />
        </div>
      </section>
    </div>
    <div className="settings-actions">
      <button className="button secondary" type="button" onClick={() => setDraft(defaults)}><RotateCcw size={16} /> Reset to defaults</button>
      <button className="button primary" disabled={!changed || saving}><Save size={16} /> {saving ? 'Saving' : 'Save settings'}</button>
    </div>
  </form>;
}
