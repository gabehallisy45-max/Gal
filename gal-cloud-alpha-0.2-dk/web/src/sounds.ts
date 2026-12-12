// Original synthesized chess cues. No network requests or third-party audio files.
import type { Ply } from './model';

export type MoveSound = 'move' | 'capture' | 'check' | 'checkmate';
export function moveSound(ply: Pick<Ply, 'san' | 'capture'>): MoveSound {
  if (ply.san.endsWith('#')) return 'checkmate';
  if (ply.san.endsWith('+')) return 'check';
  if (ply.capture || ply.san.includes('x')) return 'capture';
  return 'move';
}

let context: AudioContext | undefined;
export function unlockSound() {
  try {
    context ??= new AudioContext();
    if (context.state === 'suspended') void context.resume().catch(() => {});
  } catch { /* Unsupported or blocked audio must never interrupt chess. */ }
}

function tap(ctx: AudioContext, time: number, pitch: number, volume: number, duration: number) {
  const oscillator = ctx.createOscillator();
  const envelope = ctx.createGain();
  oscillator.type = 'sine';
  oscillator.frequency.setValueAtTime(pitch, time);
  oscillator.frequency.exponentialRampToValueAtTime(pitch * .43, time + duration);
  envelope.gain.setValueAtTime(.001, time);
  envelope.gain.exponentialRampToValueAtTime(volume, time + .004);
  envelope.gain.exponentialRampToValueAtTime(.001, time + duration);
  oscillator.connect(envelope).connect(ctx.destination);
  oscillator.start(time); oscillator.stop(time + duration + .01);
}

function knock(ctx: AudioContext, time: number, pitch: number, volume: number, duration: number) {
  const length = Math.max(1, Math.round(ctx.sampleRate * duration));
  const buffer = ctx.createBuffer(1, length, ctx.sampleRate);
  const samples = buffer.getChannelData(0);
  for (let i = 0; i < length; i++) samples[i] = (Math.random() * 2 - 1) * Math.exp(-7 * i / length);
  const source = ctx.createBufferSource(), filter = ctx.createBiquadFilter(), gain = ctx.createGain();
  source.buffer = buffer;
  filter.type = 'bandpass'; filter.frequency.value = pitch; filter.Q.value = .7;
  gain.gain.value = volume;
  source.connect(filter).connect(gain).connect(ctx.destination);
  source.start(time);
}

export function playMoveSound(sound: MoveSound) {
  try {
    if (!context || context.state !== 'running') return;
    const ctx = context, time = ctx.currentTime + .006;
    if (sound === 'move') {
      knock(ctx, time, 1250, .23, .075);
      tap(ctx, time, 520, .13, .075);
    } else if (sound === 'capture') {
      knock(ctx, time, 760, .33, .12);
      tap(ctx, time, 330, .18, .11);
      knock(ctx, time + .042, 1800, .13, .055);
    } else if (sound === 'check') {
      knock(ctx, time, 1200, .20, .065);
      tap(ctx, time, 740, .13, .12);
      tap(ctx, time + .065, 990, .11, .14);
    } else {
      knock(ctx, time, 620, .25, .13);
      tap(ctx, time, 523, .14, .17);
      tap(ctx, time + .09, 659, .13, .18);
      tap(ctx, time + .18, 784, .12, .24);
    }
  } catch { /* Audio failure is non-fatal. */ }
}
