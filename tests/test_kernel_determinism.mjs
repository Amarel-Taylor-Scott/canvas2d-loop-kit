import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import { SpatialHashGrid, circleOverlap } from "../src/canvas2d_loop_kit/templates/core/collision.js";
import { InputBuffer } from "../src/canvas2d_loop_kit/templates/core/input_buffer.js";
import {
  computeStateHash,
  createKernelState,
  getSnapshot,
  restartKernel,
  runSimulation,
  stepKernel,
  togglePause,
} from "../src/canvas2d_loop_kit/templates/core/kernel.js";
import { generateLayout } from "../src/canvas2d_loop_kit/templates/core/layout_gen.js";

const TEST_DIR = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(TEST_DIR, "..");
const GRID_CONFIG = JSON.parse(
  fs.readFileSync(path.join(REPO_ROOT, "config", "simulation_2d_grid.json"), "utf8")
);
const MODE_IDS = ["step_collector", "side_integrator", "arena_waves"];

function loadModePreset(modeId) {
  return JSON.parse(
    fs.readFileSync(
      path.join(REPO_ROOT, "src", "canvas2d_loop_kit", "templates", "modes", `${modeId}.json`),
      "utf8"
    )
  );
}

function buildInputSequence(tickCount) {
  const frames = [];
  for (let i = 0; i < tickCount; i += 1) {
    const phase = i % 90;
    let moveX = 0;
    let moveY = 0;
    if (phase < 30) {
      moveX = 1;
      moveY = 0;
    } else if (phase < 50) {
      moveX = 0;
      moveY = 1;
    } else if (phase < 75) {
      moveX = -1;
      moveY = 0;
    } else {
      moveX = 0;
      moveY = -1;
    }
    frames.push({
      moveX,
      moveY,
      action: i % 12 === 0,
      actionPressed: i % 18 === 0,
      pausePressed: false,
      restartPressed: false,
    });
  }
  return frames;
}

function flattenActive(config, preset) {
  const out = {};
  for (const [k, v] of Object.entries(config.parameters)) {
    out[k] = v.active;
  }
  for (const [k, v] of Object.entries(preset.grid_overrides || {})) {
    out[k] = v;
  }
  return out;
}

test("kernel runs purely in Node with identical seed and inputs yielding identical state hash across all 3 modes", () => {
  assert.equal(typeof globalThis.document, "undefined");
  const inputs = buildInputSequence(240);

  for (const modeId of MODE_IDS) {
    const preset = loadModePreset(modeId);
    const runA = runSimulation(GRID_CONFIG, preset, 1337, inputs);
    const runB = runSimulation(GRID_CONFIG, preset, 1337, inputs);

    const hashA = computeStateHash(runA);
    const hashB = computeStateHash(runB);
    assert.equal(hashA, hashB, `Hash mismatch on identical run for ${modeId}`);
    assert.equal(runA.tick, inputs.length);

    const runDiffSeed = runSimulation(GRID_CONFIG, preset, 1338, inputs);
    assert.notEqual(
      hashA,
      computeStateHash(runDiffSeed),
      `Different seed unexpectedly produced identical hash for ${modeId}`
    );

    const altInputs = inputs.map((frame, idx) =>
      idx >= 5 && idx < 30 ? { ...frame, moveX: -1, moveY: -1 } : frame
    );
    const runDiffInputs = runSimulation(GRID_CONFIG, preset, 1337, altInputs);
    assert.notEqual(
      hashA,
      computeStateHash(runDiffInputs),
      `Different inputs unexpectedly produced identical hash for ${modeId}`
    );
  }
});

test("pause freezes state hash and restart restores exact initial seed state", () => {
  for (const modeId of MODE_IDS) {
    const preset = loadModePreset(modeId);
    const state = createKernelState(GRID_CONFIG, preset, 2026);
    const initialHash = computeStateHash(state);

    for (let i = 0; i < 15; i += 1) {
      stepKernel(state, { moveX: 1, moveY: 0, action: i % 5 === 0, actionPressed: i === 0 });
    }
    togglePause(state);
    const pausedHash = computeStateHash(state);
    stepKernel(state, { moveX: -1, moveY: 1, action: true, actionPressed: true });
    assert.equal(computeStateHash(state), pausedHash);
    assert.equal(state.status, "paused");

    restartKernel(state, 2026);
    assert.equal(state.status, "running");
    assert.equal(computeStateHash(state), initialHash);
  }
});

test("arena_waves respects projectile pool cap and produces valid snapshots", () => {
  const preset = loadModePreset("arena_waves");
  const state = createKernelState(GRID_CONFIG, preset, 5150);
  const maxProjectiles = state.params.projectile_pool_capacity;

  for (let i = 0; i < 180; i += 1) {
    stepKernel(state, { moveX: i % 2 === 0 ? 1 : 0, moveY: 0, action: true, actionPressed: true });
  }
  const snap = getSnapshot(state);
  assert.ok(snap.projectiles.length <= maxProjectiles);
  assert.ok(snap.hazards.length <= state.params.entity_pool_capacity);
  assert.ok(snap.particles.length <= state.params.particle_pool_capacity);
  assert.equal(typeof snap.spatialStats.bucketCount, "number");
});

test("spatial hash queries match brute-force circle overlap checks", () => {
  const hash = new SpatialHashGrid(64);
  const items = [];
  for (let i = 0; i < 40; i += 1) {
    const item = { id: i, x: (i * 37) % 400, y: (i * 53) % 300, r: 10 };
    items.push(item);
    hash.insert(item);
  }
  const probe = { x: 180, y: 120, r: 42 };
  const broad = hash.queryCircle(probe.x, probe.y, probe.r).filter((it) => circleOverlap(probe, it));
  const brute = items.filter((it) => circleOverlap(probe, it));
  assert.deepEqual(
    broad.map((it) => it.id).sort((a, b) => a - b),
    brute.map((it) => it.id).sort((a, b) => a - b)
  );
});

test("layout generators stay bounded and deterministic across seeds", () => {
  for (const modeId of MODE_IDS) {
    const preset = loadModePreset(modeId);
    const params = flattenActive(GRID_CONFIG, preset);
    const layoutA = generateLayout(modeId, params, 9001);
    const layoutB = generateLayout(modeId, params, 9001);
    assert.deepEqual(layoutA.spawn, layoutB.spawn);
    assert.deepEqual(layoutA.goal, layoutB.goal);
    assert.equal(layoutA.collectibles.length, params.collectible_target_count);
    assert.ok(layoutA.spawn.x > 0 && layoutA.spawn.x < layoutA.width);
    assert.ok(layoutA.spawn.y > 0 && layoutA.spawn.y < layoutA.height);
  }
});

test("input buffer tracks bounded frame history and recent action window", () => {
  const buffer = new InputBuffer(4);
  buffer.push(1, { actionPressed: true });
  buffer.push(2, { moveX: 1 });
  buffer.push(3, { moveY: -1 });
  buffer.push(4, { moveX: -1 });
  buffer.push(5, { moveY: 1 });
  assert.equal(buffer.entries.length, 4);
  assert.equal(buffer.getAtTick(1), null);
  assert.equal(buffer.hasRecentAction(5, 4), false);
  buffer.push(6, { actionPressed: true });
  assert.equal(buffer.hasRecentAction(8, 3), true);
});
