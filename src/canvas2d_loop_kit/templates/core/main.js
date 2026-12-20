/**
 * Browser Canvas2D renderer and fixed-timestep accumulator host.
 */

import { createAudioSynth } from "./audio_synth.js";
import { createHudController, renderDebugOverlay, renderDebugTelemetry } from "./hud.js";
import { attachBrowserInput } from "./input_buffer.js";
import {
  computeStateHash,
  createKernelState,
  getSnapshot,
  restartKernel,
  stepKernel,
  togglePause,
} from "./kernel.js";

function extractActiveParams(gridConfig) {
  const out = {};
  const src = gridConfig && gridConfig.parameters ? gridConfig.parameters : {};
  for (const key of Object.keys(src)) {
    out[key] = src[key].active;
  }
  return out;
}

function getQueryParam(name) {
  const params = new URLSearchParams(window.location.search);
  return params.get(name);
}

async function fetchJson(url) {
  const res = await fetch(url, { cache: "no-store" });
  if (!res.ok) {
    throw new Error(`Failed to fetch ${url}: HTTP ${res.status}`);
  }
  return res.json();
}

function pickPaletteHue(name) {
  if (name === "emerald") return "#34d399";
  if (name === "amber") return "#fbbf24";
  if (name === "coral") return "#fb7185";
  return "#38bdf8";
}

function renderScene(ctx, snapshot, params, debugEnabled, fps, stateHash) {
  const viewW = params.viewport_width_px;
  const viewH = params.viewport_height_px;

  ctx.save();
  ctx.fillStyle = "#0b1120";
  ctx.fillRect(0, 0, viewW, viewH);

  ctx.translate(-snapshot.camera.x, -snapshot.camera.y);

  // Subtle background grid
  ctx.strokeStyle = "rgba(148, 163, 184, 0.08)";
  ctx.lineWidth = 1;
  ctx.beginPath();
  for (let x = 0; x <= snapshot.world.width; x += snapshot.tileSize) {
    ctx.moveTo(x, 0);
    ctx.lineTo(x, snapshot.world.height);
  }
  for (let y = 0; y <= snapshot.world.height; y += snapshot.tileSize) {
    ctx.moveTo(0, y);
    ctx.lineTo(snapshot.world.width, y);
  }
  ctx.stroke();

  // Solid geometry
  for (let i = 0; i < snapshot.solids.length; i += 1) {
    const s = snapshot.solids[i];
    ctx.fillStyle = s.kind === "platform" ? "#1e3a5f" : s.kind === "pillar" ? "#334155" : "#1e293b";
    ctx.fillRect(s.x, s.y, s.w, s.h);
    ctx.strokeStyle = s.kind === "platform" ? "#38bdf8" : "#475569";
    ctx.lineWidth = 1.25;
    ctx.strokeRect(s.x + 0.5, s.y + 0.5, Math.max(0, s.w - 1), Math.max(0, s.h - 1));
  }

  // Goal beacon (for step_collector and side_integrator)
  if (snapshot.modeId !== "arena_waves") {
    const g = snapshot.goal;
    const pulse = 1 + Math.sin(snapshot.tick * 0.1) * 0.1;
    ctx.beginPath();
    ctx.arc(g.x, g.y, g.r * pulse, 0, Math.PI * 2);
    ctx.fillStyle = snapshot.goalUnlocked ? "rgba(52, 211, 153, 0.25)" : "rgba(148, 163, 184, 0.12)";
    ctx.fill();
    ctx.strokeStyle = snapshot.goalUnlocked ? "#34d399" : "#64748b";
    ctx.lineWidth = 2.5;
    ctx.stroke();
  }

  // Collectibles
  for (let i = 0; i < snapshot.collectibles.length; i += 1) {
    const c = snapshot.collectibles[i];
    const bob = Math.sin(snapshot.tick * 0.12 + c.id) * 2;
    ctx.beginPath();
    ctx.arc(c.x, c.y + bob, c.r, 0, Math.PI * 2);
    ctx.fillStyle = "#34d399";
    ctx.fill();
    ctx.strokeStyle = "#d1fae5";
    ctx.lineWidth = 1.5;
    ctx.stroke();
  }

  // Hazards
  for (let i = 0; i < snapshot.hazards.length; i += 1) {
    const h = snapshot.hazards[i];
    ctx.beginPath();
    ctx.arc(h.x, h.y, h.r, 0, Math.PI * 2);
    ctx.fillStyle = "#f43f5e";
    ctx.fill();
    ctx.strokeStyle = "#fecdd3";
    ctx.lineWidth = 1.8;
    ctx.stroke();
  }

  // Projectiles
  for (let i = 0; i < snapshot.projectiles.length; i += 1) {
    const p = snapshot.projectiles[i];
    ctx.beginPath();
    ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
    ctx.fillStyle = "#fbbf24";
    ctx.fill();
  }

  // Particles
  for (let i = 0; i < snapshot.particles.length; i += 1) {
    const p = snapshot.particles[i];
    const alpha = Math.max(0, Math.min(1, p.life / p.maxLife));
    ctx.globalAlpha = alpha;
    ctx.fillStyle = pickPaletteHue(p.hue);
    ctx.fillRect(p.x - 2, p.y - 2, 4, 4);
  }
  ctx.globalAlpha = 1;

  // Actor
  const a = snapshot.actor;
  const blink = a.invulnTicks > 0 && Math.floor(a.invulnTicks / 4) % 2 === 0;
  if (!blink) {
    ctx.beginPath();
    ctx.arc(a.x, a.y, a.r, 0, Math.PI * 2);
    ctx.fillStyle = "#38bdf8";
    ctx.fill();
    ctx.strokeStyle = "#e0f2fe";
    ctx.lineWidth = 2;
    ctx.stroke();

    const dirLen = Math.hypot(a.facingX, a.facingY) || 1;
    const fx = a.facingX / dirLen;
    const fy = a.facingY / dirLen;
    ctx.beginPath();
    ctx.moveTo(a.x, a.y);
    ctx.lineTo(a.x + fx * (a.r + 5), a.y + fy * (a.r + 5));
    ctx.strokeStyle = "#fef08a";
    ctx.lineWidth = 2.4;
    ctx.stroke();
  }

  if (debugEnabled) {
    renderDebugOverlay(ctx, snapshot, snapshot.spatialStats, { fps, stateHash });
    ctx.restore();
    renderDebugTelemetry(ctx, snapshot, snapshot.spatialStats, { fps, stateHash });
  } else {
    ctx.restore();
  }

  if (snapshot.status !== "running") {
    ctx.save();
    ctx.fillStyle = "rgba(2, 6, 23, 0.58)";
    ctx.fillRect(0, 0, viewW, viewH);
    ctx.fillStyle = "#f8fafc";
    ctx.font = "600 28px ui-sans-serif, system-ui, sans-serif";
    ctx.textAlign = "center";
    const title =
      snapshot.status === "paused"
        ? "PAUSED"
        : snapshot.status === "complete"
          ? "STAGE COMPLETE"
          : "SIMULATION FAILED";
    ctx.fillText(title, viewW * 0.5, viewH * 0.46);
    ctx.font = "14px ui-monospace, SFMono-Regular, Menlo, monospace";
    ctx.fillStyle = "#94a3b8";
    const hint =
      snapshot.status === "paused"
        ? "Press P / Escape to resume, or R to restart"
        : "Press R or click Restart to run again";
    ctx.fillText(hint, viewW * 0.5, viewH * 0.54);
    ctx.restore();
  }
}

async function bootstrap() {
  const canvas = document.getElementById("viewport");
  const ctx = canvas.getContext("2d");

  const gridConfig = await fetchJson("./simulation_2d_grid.json");
  let modePreset = await fetchJson("./mode_config.json");
  const queryMode = getQueryParam("mode");
  if (queryMode && queryMode !== modePreset.mode_id) {
    try {
      modePreset = await fetchJson(`./modes/${queryMode}.json`);
    } catch (_err) {
      // Keep default preset if requested mode file is absent.
    }
  }
  const params = extractActiveParams(gridConfig);
  const querySeedRaw = getQueryParam("seed");
  const seed = querySeedRaw !== null ? Number(querySeedRaw) : modePreset.resolved_seed ?? params.default_seed;

  let state = createKernelState(gridConfig, modePreset, seed);
  let debugEnabled = Boolean(params.debug_overlay_enabled);
  const audio = createAudioSynth(params);

  function resizeCanvas() {
    const dpr = Math.min(params.dpr_max_scale || 2, window.devicePixelRatio || 1);
    const width = params.viewport_width_px;
    const height = params.viewport_height_px;
    canvas.width = Math.round(width * dpr);
    canvas.height = Math.round(height * dpr);
    canvas.style.width = `${width}px`;
    canvas.style.height = `${height}px`;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }
  resizeCanvas();
  window.addEventListener("resize", resizeCanvas);

  const hudElements = {
    scoreVal: document.getElementById("score-val"),
    vitalityVal: document.getElementById("vitality-val"),
    progressVal: document.getElementById("progress-val"),
    tickVal: document.getElementById("tick-val"),
    hashVal: document.getElementById("hash-val"),
    statusVal: document.getElementById("status-val"),
    fpsVal: document.getElementById("fps-val"),
    seedVal: document.getElementById("seed-val"),
    pauseBtn: document.getElementById("pause-btn"),
    restartBtn: document.getElementById("restart-btn"),
    debugBtn: document.getElementById("debug-btn"),
    muteBtn: document.getElementById("mute-btn"),
    modeSelect: document.getElementById("mode-select"),
  };

  async function switchMode(nextModeId) {
    try {
      const nextPreset = await fetchJson(`./modes/${nextModeId}.json`);
      modePreset = nextPreset;
      state = createKernelState(gridConfig, nextPreset, state.seed);
      const url = new URL(window.location.href);
      url.searchParams.set("mode", nextModeId);
      url.searchParams.set("seed", String(state.seed));
      window.history.replaceState({}, "", url);
    } catch (_err) {
      // Ignore unavailable mode files.
    }
  }

  const hud = createHudController(hudElements, params, {
    onPause: () => {
      audio.unlock();
      togglePause(state);
      audio.playEvent("pause");
    },
    onRestart: () => {
      audio.unlock();
      restartKernel(state, state.seed);
    },
    onToggleDebug: () => {
      debugEnabled = !debugEnabled;
    },
    onToggleMute: () => {
      audio.toggleMute();
    },
    onChangeMode: (nextModeId) => {
      audio.unlock();
      switchMode(nextModeId);
    },
  });

  const input = attachBrowserInput(window, document, document.getElementById("touch-controls"), {
    onToggleDebug: () => {
      debugEnabled = !debugEnabled;
    },
    onToggleMute: () => {
      audio.toggleMute();
    },
    onUserGesture: () => {
      audio.unlock();
    },
  });

  const maxFrameDtSec = (params.max_frame_dt_ms || 100) / 1000;
  const maxSubSteps = Math.max(1, params.max_substeps_per_frame || 6);
  let lastTs = performance.now();
  let accumulator = 0;
  let fps = params.tick_rate_hz || 60;

  function frame(now) {
    const rawDt = Math.max(0, (now - lastTs) / 1000);
    lastTs = now;
    if (rawDt > 0) {
      fps = fps * 0.9 + (1 / rawDt) * 0.1;
    }
    accumulator += Math.min(maxFrameDtSec, rawDt);

    let subSteps = 0;
    while (accumulator >= state.dt && subSteps < maxSubSteps) {
      stepKernel(state, input.sampleTickInput());
      for (let i = 0; i < state.events.length; i += 1) {
        audio.playEvent(state.events[i]);
      }
      accumulator -= state.dt;
      subSteps += 1;
    }

    const snapshot = getSnapshot(state);
    const stateHash = computeStateHash(state);
    renderScene(ctx, snapshot, params, debugEnabled, fps, stateHash);
    hud.update(snapshot, { stateHash, fps, debug: debugEnabled, muted: audio.isMuted() });
    requestAnimationFrame(frame);
  }

  requestAnimationFrame(frame);
}

bootstrap().catch((err) => {
  const target = document.getElementById("error-banner");
  if (target) {
    target.hidden = false;
    target.textContent = String(err && err.message ? err.message : err);
  }
});
