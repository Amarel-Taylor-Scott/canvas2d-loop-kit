/**
 * Zero-dependency WebAudio procedural synthesizer with headless fallback.
 */

const EVENT_RECIPES = {
  collect: { type: "triangle", ratio: 1.5, sweep: 1.35, gainScale: 0.9 },
  jump: { type: "sine", ratio: 1.0, sweep: 1.6, gainScale: 0.65 },
  projectile: { type: "square", ratio: 1.8, sweep: 0.72, gainScale: 0.35 },
  hazard: { type: "sawtooth", ratio: 0.55, sweep: 0.5, gainScale: 0.9 },
  hit: { type: "square", ratio: 2.1, sweep: 1.2, gainScale: 0.55 },
  wave: { type: "triangle", ratio: 1.25, sweep: 1.5, gainScale: 0.85 },
  complete: { type: "triangle", ratio: 2.0, sweep: 1.25, gainScale: 1.0 },
  fail: { type: "sawtooth", ratio: 0.45, sweep: 0.35, gainScale: 0.95 },
  pause: { type: "sine", ratio: 0.85, sweep: 0.85, gainScale: 0.45 },
};

export function createAudioSynth(params) {
  let ctx = null;
  let muted = !params.audio_enabled;
  const masterGain = Math.max(0, Math.min(params.audio_max_gain, params.audio_master_gain));
  const baseFreq = params.audio_base_freq_hz;
  const envelopeSec = Math.max(0.02, params.audio_envelope_ms / 1000);

  function getContextCtor() {
    if (typeof globalThis === "undefined") {
      return null;
    }
    return globalThis.AudioContext || globalThis.webkitAudioContext || null;
  }

  function unlock() {
    if (muted) {
      return false;
    }
    const Ctor = getContextCtor();
    if (!Ctor) {
      return false;
    }
    if (!ctx) {
      ctx = new Ctor();
    }
    if (ctx.state === "suspended" && typeof ctx.resume === "function") {
      ctx.resume().catch(() => {});
    }
    return true;
  }

  function playEvent(name) {
    if (muted || masterGain <= 0) {
      return false;
    }
    const recipe = EVENT_RECIPES[name];
    if (!recipe) {
      return false;
    }
    if (!ctx) {
      unlock();
    }
    if (!ctx || typeof ctx.createOscillator !== "function") {
      return false;
    }
    const now = ctx.currentTime;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    const startFreq = baseFreq * recipe.ratio;
    const endFreq = Math.max(40, startFreq * recipe.sweep);

    osc.type = recipe.type;
    osc.frequency.setValueAtTime(startFreq, now);
    osc.frequency.exponentialRampToValueAtTime(endFreq, now + envelopeSec);

    gain.gain.setValueAtTime(0.0001, now);
    gain.gain.linearRampToValueAtTime(masterGain * recipe.gainScale, now + 0.012);
    gain.gain.exponentialRampToValueAtTime(0.0001, now + envelopeSec);

    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(now);
    osc.stop(now + envelopeSec + 0.02);
    return true;
  }

  return {
    unlock,
    playEvent,
    isMuted: () => muted,
    setMuted: (next) => {
      muted = Boolean(next);
    },
    toggleMute: () => {
      muted = !muted;
      if (!muted) {
        unlock();
      }
      return muted;
    },
  };
}
