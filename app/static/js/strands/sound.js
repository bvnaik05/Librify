// Soft, synthesised sound effects — no audio files to ship. Everything is a
// short WebAudio tone/noise shaped to feel like paper and pencil rather than a
// game console. Fully mutable; the choice persists across sessions.

const KEY = 'strands_muted_v1';

class Sound {
  constructor() {
    this._muted = localStorage.getItem(KEY) === '1';
    this._ctx = null;
  }

  get muted() { return this._muted; }

  toggle() {
    this._muted = !this._muted;
    localStorage.setItem(KEY, this._muted ? '1' : '0');
    if (!this._muted) this._resume();
    return this._muted;
  }

  _ac() {
    if (!this._ctx) {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (AC) this._ctx = new AC();
    }
    return this._ctx;
  }

  _resume() { const c = this._ac(); if (c && c.state === 'suspended') c.resume(); }

  // A single shaped tone.
  _tone(freq, dur = 0.08, { type = 'sine', gain = 0.05, glide = 0 } = {}) {
    if (this._muted) return;
    const ctx = this._ac(); if (!ctx) return;
    this._resume();
    const t = ctx.currentTime;
    const osc = ctx.createOscillator();
    const g = ctx.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(freq, t);
    if (glide) osc.frequency.exponentialRampToValueAtTime(freq * glide, t + dur);
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(gain, t + 0.008);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    osc.connect(g).connect(ctx.destination);
    osc.start(t); osc.stop(t + dur + 0.02);
  }

  // A brief filtered-noise "paper" tick.
  _paper(gain = 0.04, dur = 0.06) {
    if (this._muted) return;
    const ctx = this._ac(); if (!ctx) return;
    this._resume();
    const t = ctx.currentTime;
    const buf = ctx.createBuffer(1, ctx.sampleRate * dur, ctx.sampleRate);
    const d = buf.getChannelData(0);
    for (let i = 0; i < d.length; i++) d[i] = (Math.random() * 2 - 1) * (1 - i / d.length);
    const src = ctx.createBufferSource(); src.buffer = buf;
    const bp = ctx.createBiquadFilter(); bp.type = 'bandpass'; bp.frequency.value = 2600; bp.Q.value = 0.8;
    const g = ctx.createGain(); g.gain.value = gain;
    src.connect(bp).connect(g).connect(ctx.destination);
    src.start(t);
  }

  select(i = 0) { this._tone(320 + Math.min(i, 8) * 26, 0.05, { type: 'sine', gain: 0.035 }); this._paper(0.02); }
  invalid() { this._tone(180, 0.14, { type: 'triangle', gain: 0.05, glide: 0.6 }); }
  correct() { this._tone(523, 0.09, { gain: 0.05 }); setTimeout(() => this._tone(784, 0.12, { gain: 0.05 }), 70); }
  hint() { this._tone(660, 0.10, { type: 'triangle', gain: 0.045 }); }
  spangram() { [523, 659, 784, 1046].forEach((f, i) => setTimeout(() => this._tone(f, 0.16, { gain: 0.05 }), i * 90)); }
  complete() { [523, 659, 784, 1046, 1318].forEach((f, i) => setTimeout(() => this._tone(f, 0.22, { gain: 0.055 }), i * 120)); }
}

export const sound = new Sound();
