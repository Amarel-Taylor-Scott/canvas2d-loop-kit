/**
 * Pure deterministic fixed-timestep Canvas2D simulation kernel.
 * Zero browser, clock, storage, network, or random-global dependencies.
 */

import { circleAabbOverlap, circleOverlap, resolveCircleAabb, SpatialHashGrid } from "./collision.js";
import { InputBuffer, normalizeInput } from "./input_buffer.js";
import { generateLayout } from "./layout_gen.js";
import { createPrng, hashTokens, normalizeSeed } from "./prng.js";

function extractParams(gridConfig, modePreset) {
  const params = {};
  if (gridConfig && typeof gridConfig === "object") {
    const source = gridConfig.parameters && typeof gridConfig.parameters === "object"
      ? gridConfig.parameters
      : gridConfig;
    const keys = Object.keys(source);
    for (let i = 0; i < keys.length; i += 1) {
      const key = keys[i];
      const entry = source[key];
      if (entry && typeof entry === "object" && Object.prototype.hasOwnProperty.call(entry, "active")) {
        params[key] = entry.active;
      } else {
        params[key] = entry;
      }
    }
  }
  if (modePreset && modePreset.grid_overrides && typeof modePreset.grid_overrides === "object") {
    const overrideKeys = Object.keys(modePreset.grid_overrides);
    for (let i = 0; i < overrideKeys.length; i += 1) {
      const key = overrideKeys[i];
      params[key] = modePreset.grid_overrides[key];
    }
  }
  return params;
}

function allocHazardPool(capacity) {
  const pool = [];
  for (let i = 0; i < capacity; i += 1) {
    pool.push({
      active: false,
      x: 0,
      y: 0,
      vx: 0,
      vy: 0,
      r: 0,
      axis: "x",
      minBound: 0,
      maxBound: 0,
      dir: 1,
      vitality: 1,
    });
  }
  return pool;
}

function allocProjectilePool(capacity) {
  const pool = [];
  for (let i = 0; i < capacity; i += 1) {
    pool.push({
      active: false,
      x: 0,
      y: 0,
      vx: 0,
      vy: 0,
      r: 0,
      ttl: 0,
    });
  }
  return pool;
}

function allocParticlePool(capacity) {
  const pool = [];
  for (let i = 0; i < capacity; i += 1) {
    pool.push({
      active: false,
      x: 0,
      y: 0,
      vx: 0,
      vy: 0,
      life: 0,
      maxLife: 1,
      hue: "cyan",
    });
  }
  return pool;
}

function spawnParticleBurst(state, x, y, count, hue) {
  let spawned = 0;
  for (let i = 0; i < state.particles.length && spawned < count; i += 1) {
    const p = state.particles[i];
    if (p.active) {
      continue;
    }
    const angle = state.rng.next() * Math.PI * 2;
    const speed = state.rng.nextRange(40, 150);
    p.active = true;
    p.x = x;
    p.y = y;
    p.vx = Math.cos(angle) * speed;
    p.vy = Math.sin(angle) * speed;
    p.maxLife = state.rng.nextRange(0.22, 0.55);
    p.life = p.maxLife;
    p.hue = hue;
    spawned += 1;
  }
}

function spawnHazardFromAnchor(state, anchor, speedScale = 1) {
  for (let i = 0; i < state.hazards.length; i += 1) {
    const h = state.hazards[i];
    if (h.active) {
      continue;
    }
    h.active = true;
    h.x = anchor.x;
    h.y = anchor.y;
    h.vx = anchor.axis === "x" ? state.params.hazard_speed_px_s * speedScale * anchor.dir : 0;
    h.vy = anchor.axis === "y" ? state.params.hazard_speed_px_s * speedScale * anchor.dir : 0;
    h.r = state.params.hazard_radius_px;
    h.axis = anchor.axis;
    h.minBound = anchor.minBound;
    h.maxBound = anchor.maxBound;
    h.dir = anchor.dir;
    h.vitality = 1;
    return true;
  }
  return false;
}

function spawnArenaWave(state, waveNumber) {
  const anchors = state.layout.hazardAnchors;
  const count = Math.min(
    state.hazards.length,
    state.params.hazard_wave_base_count + (waveNumber - 1) * state.params.hazard_wave_growth
  );
  const speedScale = 1 + (waveNumber - 1) * 0.1;
  for (let i = 0; i < count; i += 1) {
    const anchor = anchors[i % anchors.length];
    const jitterX = state.rng.nextRange(-10, 10);
    const jitterY = state.rng.nextRange(-10, 10);
    spawnHazardFromAnchor(
      state,
      {
        x: anchor.x + jitterX,
        y: anchor.y + jitterY,
        axis: "seek",
        minBound: 0,
        maxBound: 0,
        dir: 1,
      },
      speedScale
    );
  }
}

function resetStateInPlace(state, nextSeed) {
  const seed = normalizeSeed(nextSeed !== undefined ? nextSeed : state.seed);
  state.seed = seed;
  state.rng = createPrng(seed);
  state.tick = 0;
  state.elapsedSec = 0;
  state.status = "running";
  state.score = 0;
  state.wave = 1;
  state.waveTarget = state.params.wave_target_count;
  state.collectedCount = 0;
  state.goalUnlocked = state.modeId === "arena_waves";
  state.events = [];
  state.layout = generateLayout(state.modeId, state.params, seed);
  state.collectibleTarget = state.layout.collectibles.length;
  state.collectibles = state.layout.collectibles.map((item) => ({ ...item }));

  state.solidHash = new SpatialHashGrid(state.params.spatial_hash_cell_px);
  for (let i = 0; i < state.layout.solids.length; i += 1) {
    state.solidHash.insert(state.layout.solids[i]);
  }
  state.hazardHash = new SpatialHashGrid(state.params.spatial_hash_cell_px);

  state.actor = {
    x: state.layout.spawn.x,
    y: state.layout.spawn.y,
    vx: 0,
    vy: 0,
    r: state.params.actor_radius_px,
    facingX: 1,
    facingY: 0,
    grounded: false,
    coyoteRemaining: 0,
    invulnTicks: 0,
    cooldownTicks: 0,
    vitality: state.params.actor_vitality_max,
    vitalityMax: state.params.actor_vitality_max,
  };

  state.camera = {
    x: Math.max(0, state.actor.x - state.params.viewport_width_px * 0.5),
    y: Math.max(0, state.actor.y - state.params.viewport_height_px * 0.5),
  };

  state.hazards = allocHazardPool(state.params.entity_pool_capacity);
  state.projectiles = allocProjectilePool(state.params.projectile_pool_capacity);
  state.particles = allocParticlePool(state.params.particle_pool_capacity);
  state.inputBuffer = new InputBuffer(state.params.input_buffer_capacity);

  if (state.modeId === "arena_waves") {
    spawnArenaWave(state, 1);
  } else {
    for (let i = 0; i < state.layout.hazardAnchors.length; i += 1) {
      spawnHazardFromAnchor(state, state.layout.hazardAnchors[i], 1);
    }
  }
  return state;
}

export function createKernelState(gridConfig, modePreset, seedOverride) {
  const params = extractParams(gridConfig, modePreset);
  const modeId = (modePreset && modePreset.mode_id) || params.default_mode_id || "step_collector";
  const tickRate = Math.max(1, params.tick_rate_hz);
  const state = {
    modeId,
    params,
    modePreset: modePreset || { mode_id: modeId },
    dt: 1 / tickRate,
    seed: normalizeSeed(seedOverride !== undefined ? seedOverride : params.default_seed),
  };
  return resetStateInPlace(state, state.seed);
}

export function restartKernel(state, nextSeed) {
  resetStateInPlace(state, nextSeed);
  state.events.push("restart");
  return state;
}

export function togglePause(state) {
  if (state.status === "running") {
    state.status = "paused";
    state.events.push("pause");
  } else if (state.status === "paused") {
    state.status = "running";
    state.events.push("pause");
  }
  return state;
}

function applyDamage(state, respawnOnHit) {
  if (state.actor.invulnTicks > 0) {
    return;
  }
  state.actor.vitality = Math.max(0, state.actor.vitality - 1);
  state.actor.invulnTicks = state.params.actor_invulnerable_ticks;
  spawnParticleBurst(state, state.actor.x, state.actor.y, 12, "coral");
  state.events.push("hazard");
  if (state.actor.vitality <= 0) {
    state.status = "failed";
    state.events.push("fail");
    return;
  }
  if (respawnOnHit) {
    state.actor.x = state.layout.spawn.x;
    state.actor.y = state.layout.spawn.y;
    state.actor.vx = 0;
    state.actor.vy = 0;
    state.actor.grounded = false;
  }
}

function resolveActorSolids(state) {
  const actor = state.actor;
  actor.grounded = false;
  const candidates = state.solidHash.queryCircle(actor.x, actor.y, actor.r + 4);
  for (let i = 0; i < candidates.length; i += 1) {
    const res = resolveCircleAabb(actor, candidates[i]);
    if (!res.hit) {
      continue;
    }
    actor.x += res.dx;
    actor.y += res.dy;
    if (res.nx !== 0 && Math.sign(actor.vx) === -Math.sign(res.nx)) {
      actor.vx = 0;
    }
    if (res.ny !== 0 && Math.sign(actor.vy) === -Math.sign(res.ny)) {
      actor.vy = 0;
    }
    if (res.ny < -0.5) {
      actor.grounded = true;
    }
  }
}

function emitProjectile(state) {
  const actor = state.actor;
  if (actor.cooldownTicks > 0) {
    return;
  }
  for (let i = 0; i < state.projectiles.length; i += 1) {
    const p = state.projectiles[i];
    if (p.active) {
      continue;
    }
    const norm = Math.hypot(actor.facingX, actor.facingY) || 1;
    const fx = actor.facingX / norm;
    const fy = actor.facingY / norm;
    p.active = true;
    p.x = actor.x + fx * (actor.r + state.params.projectile_radius_px + 2);
    p.y = actor.y + fy * (actor.r + state.params.projectile_radius_px + 2);
    p.vx = fx * state.params.projectile_speed_px_s;
    p.vy = fy * state.params.projectile_speed_px_s;
    p.r = state.params.projectile_radius_px;
    p.ttl = state.params.projectile_ttl_ticks;
    actor.cooldownTicks = state.params.projectile_cooldown_ticks;
    state.events.push("projectile");
    return;
  }
}

function updateHazards(state, dt) {
  state.hazardHash.clear();
  let activeCount = 0;
  for (let i = 0; i < state.hazards.length; i += 1) {
    const h = state.hazards[i];
    if (!h.active) {
      continue;
    }
    activeCount += 1;
    if (h.axis === "seek") {
      const dx = state.actor.x - h.x;
      const dy = state.actor.y - h.y;
      const dist = Math.hypot(dx, dy) || 1;
      const speed = state.params.hazard_speed_px_s * (0.85 + (state.wave - 1) * 0.08);
      h.vx = (dx / dist) * speed;
      h.vy = (dy / dist) * speed;
      h.x += h.vx * dt;
      h.y += h.vy * dt;
      const solids = state.solidHash.queryCircle(h.x, h.y, h.r + 2);
      for (let j = 0; j < solids.length; j += 1) {
        const res = resolveCircleAabb(h, solids[j]);
        if (res.hit) {
          h.x += res.dx;
          h.y += res.dy;
        }
      }
    } else if (h.axis === "x") {
      h.x += h.vx * dt;
      if (h.x <= h.minBound) {
        h.x = h.minBound;
        h.dir = 1;
        h.vx = Math.abs(h.vx);
      } else if (h.x >= h.maxBound) {
        h.x = h.maxBound;
        h.dir = -1;
        h.vx = -Math.abs(h.vx);
      }
    } else if (h.axis === "y") {
      h.y += h.vy * dt;
      if (h.y <= h.minBound) {
        h.y = h.minBound;
        h.dir = 1;
        h.vy = Math.abs(h.vy);
      } else if (h.y >= h.maxBound) {
        h.y = h.maxBound;
        h.dir = -1;
        h.vy = -Math.abs(h.vy);
      }
    }
    state.hazardHash.insert({ index: i, x: h.x, y: h.y, r: h.r });
  }
  return activeCount;
}

function updateProjectiles(state, dt) {
  for (let i = 0; i < state.projectiles.length; i += 1) {
    const p = state.projectiles[i];
    if (!p.active) {
      continue;
    }
    p.x += p.vx * dt;
    p.y += p.vy * dt;
    p.ttl -= 1;
    if (p.ttl <= 0) {
      p.active = false;
      continue;
    }
    const solids = state.solidHash.queryCircle(p.x, p.y, p.r + 1);
    let wallHit = false;
    for (let j = 0; j < solids.length; j += 1) {
      if (circleAabbOverlap(p, solids[j])) {
        wallHit = true;
        break;
      }
    }
    if (wallHit) {
      spawnParticleBurst(state, p.x, p.y, 4, "amber");
      p.active = false;
      continue;
    }

    const nearHazards = state.hazardHash.queryCircle(p.x, p.y, p.r + state.params.hazard_radius_px);
    for (let j = 0; j < nearHazards.length; j += 1) {
      const ref = nearHazards[j];
      const h = state.hazards[ref.index];
      if (h.active && circleOverlap(p, h)) {
        p.active = false;
        h.vitality -= 1;
        state.events.push("hit");
        if (h.vitality <= 0) {
          h.active = false;
          state.score += state.params.collectible_score_value;
          spawnParticleBurst(state, h.x, h.y, 8, "emerald");
        }
        break;
      }
    }
  }
}

function updateParticles(state, dt) {
  for (let i = 0; i < state.particles.length; i += 1) {
    const p = state.particles[i];
    if (!p.active) {
      continue;
    }
    p.x += p.vx * dt;
    p.y += p.vy * dt;
    p.vx *= 0.92;
    p.vy *= 0.92;
    p.life -= dt;
    if (p.life <= 0) {
      p.active = false;
    }
  }
}

export function stepKernel(state, rawInput) {
  state.events = [];
  const input = normalizeInput(rawInput);

  if (input.restartPressed) {
    return restartKernel(state, state.seed);
  }
  if (input.pausePressed) {
    return togglePause(state);
  }
  if (state.status !== "running") {
    return state;
  }

  const dt = state.dt;
  const actor = state.actor;
  const params = state.params;

  state.tick += 1;
  state.elapsedSec = state.tick * dt;
  state.inputBuffer.push(state.tick, input);

  if (actor.invulnTicks > 0) {
    actor.invulnTicks -= 1;
  }
  if (actor.cooldownTicks > 0) {
    actor.cooldownTicks -= 1;
  }

  if (state.modeId === "side_integrator") {
    const accel = params.actor_accel_px_s2;
    if (Math.abs(input.moveX) > 0.01) {
      actor.vx += input.moveX * accel * dt;
      actor.facingX = input.moveX >= 0 ? 1 : -1;
      actor.facingY = 0;
    } else {
      actor.vx *= params.actor_friction_ratio;
    }
    actor.vx = Math.max(-params.actor_speed_px_s, Math.min(params.actor_speed_px_s, actor.vx));

    const bufferedJump =
      input.actionPressed ||
      state.inputBuffer.hasRecentAction(state.tick, params.jump_buffer_ticks);
    if (bufferedJump && (actor.grounded || actor.coyoteRemaining > 0)) {
      actor.vy = -params.jump_velocity_px_s;
      actor.grounded = false;
      actor.coyoteRemaining = 0;
      spawnParticleBurst(state, actor.x, actor.y + actor.r, 5, "cyan");
      state.events.push("jump");
    }

    actor.vy += params.gravity_px_s2 * dt;
    actor.x += actor.vx * dt;
    actor.y += actor.vy * dt;
    resolveActorSolids(state);

    if (actor.grounded) {
      actor.coyoteRemaining = params.coyote_ticks;
    } else if (actor.coyoteRemaining > 0) {
      actor.coyoteRemaining -= 1;
    }

    if (actor.y > state.layout.height + state.layout.tileSize) {
      applyDamage(state, true);
    }
  } else {
    const accel = params.actor_accel_px_s2;
    if (Math.abs(input.moveX) > 0.01 || Math.abs(input.moveY) > 0.01) {
      actor.vx += input.moveX * accel * dt;
      actor.vy += input.moveY * accel * dt;
      actor.facingX = input.moveX;
      actor.facingY = input.moveY;
    } else {
      actor.vx *= params.actor_friction_ratio;
      actor.vy *= params.actor_friction_ratio;
    }
    const speed = Math.hypot(actor.vx, actor.vy);
    if (speed > params.actor_speed_px_s) {
      const scale = params.actor_speed_px_s / speed;
      actor.vx *= scale;
      actor.vy *= scale;
    }
    actor.x += actor.vx * dt;
    actor.y += actor.vy * dt;
    resolveActorSolids(state);

    if (state.modeId === "arena_waves" && (input.action || input.actionPressed)) {
      emitProjectile(state);
    }
  }

  for (let i = 0; i < state.collectibles.length; i += 1) {
    const c = state.collectibles[i];
    if (!c.collected && circleOverlap(actor, c)) {
      c.collected = true;
      state.collectedCount += 1;
      state.score += params.collectible_score_value;
      spawnParticleBurst(state, c.x, c.y, 7, "emerald");
      state.events.push("collect");
      if (state.collectedCount >= state.collectibleTarget) {
        state.goalUnlocked = true;
      }
    }
  }

  const activeHazardsBefore = updateHazards(state, dt);
  updateProjectiles(state, dt);
  updateParticles(state, dt);

  const nearHazards = state.hazardHash.queryCircle(actor.x, actor.y, actor.r + params.hazard_radius_px);
  for (let i = 0; i < nearHazards.length; i += 1) {
    const h = state.hazards[nearHazards[i].index];
    if (h.active && circleOverlap(actor, h)) {
      applyDamage(state, state.modeId === "side_integrator");
      break;
    }
  }

  if (state.status === "running") {
    if (state.modeId === "arena_waves") {
      let alive = 0;
      for (let i = 0; i < state.hazards.length; i += 1) {
        if (state.hazards[i].active) {
          alive += 1;
        }
      }
      if (activeHazardsBefore === 0 || alive === 0) {
        if (state.wave >= state.waveTarget) {
          state.status = "complete";
          state.events.push("complete");
        } else {
          state.wave += 1;
          spawnArenaWave(state, state.wave);
          state.events.push("wave");
        }
      }
    } else if (state.goalUnlocked && circleOverlap(actor, state.layout.goal)) {
      state.status = "complete";
      state.score += params.collectible_score_value * 2;
      spawnParticleBurst(state, state.layout.goal.x, state.layout.goal.y, 16, "emerald");
      state.events.push("complete");
    }
  }

  const targetCamX = Math.max(
    0,
    Math.min(
      Math.max(0, state.layout.width - params.viewport_width_px),
      actor.x - params.viewport_width_px * 0.5
    )
  );
  const targetCamY = Math.max(
    0,
    Math.min(
      Math.max(0, state.layout.height - params.viewport_height_px),
      actor.y - params.viewport_height_px * 0.5
    )
  );
  state.camera.x += (targetCamX - state.camera.x) * params.camera_smooth_ratio;
  state.camera.y += (targetCamY - state.camera.y) * params.camera_smooth_ratio;

  return state;
}

export function runSimulation(gridConfig, modePreset, seed, inputFrames) {
  const state = createKernelState(gridConfig, modePreset, seed);
  for (let i = 0; i < inputFrames.length; i += 1) {
    stepKernel(state, inputFrames[i]);
  }
  return state;
}

function quantize(value, scale) {
  return Math.round(value * scale);
}

export function computeStateHash(state) {
  const scale = state.params.hash_quantize_scale || 100;
  const tokens = [
    state.modeId,
    state.seed,
    state.tick,
    state.status,
    state.score,
    state.wave,
    state.collectedCount,
    state.goalUnlocked ? 1 : 0,
    state.rng.getState(),
    quantize(state.actor.x, scale),
    quantize(state.actor.y, scale),
    quantize(state.actor.vx, scale),
    quantize(state.actor.vy, scale),
    state.actor.vitality,
    state.actor.invulnTicks,
    state.actor.cooldownTicks,
    state.actor.grounded ? 1 : 0,
    quantize(state.actor.facingX, scale),
    quantize(state.actor.facingY, scale),
  ];

  for (let i = 0; i < state.collectibles.length; i += 1) {
    tokens.push(state.collectibles[i].collected ? 1 : 0);
  }
  for (let i = 0; i < state.hazards.length; i += 1) {
    const h = state.hazards[i];
    if (h.active) {
      tokens.push("H", i, quantize(h.x, scale), quantize(h.y, scale), h.vitality);
    }
  }
  for (let i = 0; i < state.projectiles.length; i += 1) {
    const p = state.projectiles[i];
    if (p.active) {
      tokens.push("P", i, quantize(p.x, scale), quantize(p.y, scale), p.ttl);
    }
  }
  return hashTokens(tokens);
}

export function getSnapshot(state) {
  return {
    modeId: state.modeId,
    seed: state.seed,
    tick: state.tick,
    dt: state.dt,
    elapsedSec: state.elapsedSec,
    status: state.status,
    score: state.score,
    wave: state.wave,
    waveTarget: state.waveTarget,
    collectedCount: state.collectedCount,
    collectibleTarget: state.collectibleTarget,
    goalUnlocked: state.goalUnlocked,
    tileSize: state.layout.tileSize,
    world: { width: state.layout.width, height: state.layout.height },
    camera: { x: state.camera.x, y: state.camera.y },
    solids: state.layout.solids,
    goal: state.layout.goal,
    actor: { ...state.actor },
    collectibles: state.collectibles.filter((c) => !c.collected),
    hazards: state.hazards.filter((h) => h.active),
    projectiles: state.projectiles.filter((p) => p.active),
    particles: state.particles.filter((p) => p.active),
    spatialStats: state.hazardHash.stats(),
    events: state.events.slice(),
  };
}
