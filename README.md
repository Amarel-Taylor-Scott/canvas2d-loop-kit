# canvas2d-loop-kit

Domain-agnostic, zero-dependency, grid-configured Canvas2D deterministic simulation loop toolkit.

Every physics, viewport, tick-rate, layout, object pool, input buffer, audio synth, and local HTTP port parameter resolves from `config/simulation_2d_grid.json` (a validated multi-dimensional `NodeGrid` with explicit bounds, cross-parameter constraints, regime presets, and `GridLedger` lifecycle states).

## Features

- **Pure deterministic kernel** (`kernel.js`): fixed-timestep simulation with zero DOM, `Date.now`, `performance.now`, or `Math.random` dependencies. Identical seed and input frames yield identical FNV-1a state hashes in both Node and the browser.
- **Broad-phase and narrow-phase collision** (`collision.js`): `SpatialHashGrid` broad-phase index paired with AABB-AABB, circle-circle, and circle-AABB intersection and separation helpers.
- **Seeded procedural layout generator** (`layout_gen.js`): builds connected room/corridor grids, side-view platform courses, and bounded multi-wave arenas deterministically from an integer seed.
- **Input buffering** (`input_buffer.js`): keyboard and touch controls plus frame-indexed replay queue and directional normalization.
- **Procedural WebAudio synth** (`audio_synth.js`): zero-asset synthesized sound cues with mute toggle and safe headless no-op behavior.
- **HUD and debug overlay** (`hud.js`): pause, restart, audio mute, mode switch, debug telemetry, and canvas overlay vectors.
- **Three playable mode presets**:
  - `step_collector`: top-down room/corridor traversal with moving hazards, collectible nodes, and extraction goal.
  - `side_integrator`: side-view kinematic integrator with gravity, jump buffering, coyote time, platforms, sweeps, and goal beacon.
  - `arena_waves`: bounded arena with directional projectile emission, pooled hazard waves, and energy node collection.
- **Zero-dependency static server** (`serve.mjs`): localhost HTTP server bound to `127.0.0.1` with path traversal protection.
- **Deterministic intro card exporter** (`intro_card.py`, `templates/intro_card.html`): exports a self-contained single-file HTML5 Canvas2D looping card (`draft_only`) with zero external assets, embedded Mulberry32 PRNG, customizable title/subtitle/palette/FPS/duration/dimensions, and seamless periodic looping.
- **Tiled-compatible procedural tilemap and sprite-atlas UV exporter** (`tilemap_atlas.py`, `config/tilemap_atlas_grid.json`): exports deterministic orthogonal Tiled 1.10 JSON maps (`.tmj`/`.json`) with guaranteed spawn-to-goal corridors and paired sprite-atlas pixel/UV manifests with fail-closed validation.
- **Conformance gates** (`gates.py`): AST check enforcing zero hardcoded numeric magic literals in `src/canvas2d_loop_kit/*.py`, domain-agnostic naming checks, and template purity/bounds verification.

## Quick Start

```bash
# Run Python conformance, grid, scaffold, and CLI tests
PYTHONPATH=src python3 -m pytest -q

# Run Node deterministic kernel tests across all 3 modes
node --test tests/test_kernel_determinism.mjs

# Inspect the active configuration grid
PYTHONPATH=src python3 -m canvas2d_loop_kit.cli grid-status

# Scaffold a standalone runnable project
PYTHONPATH=src python3 -m canvas2d_loop_kit.cli init ./my-loop --mode arena_waves --seed 1337

# Validate kit or scaffolded project
PYTHONPATH=src python3 -m canvas2d_loop_kit.cli validate ./my-loop

# Serve the scaffolded project locally on 127.0.0.1
PYTHONPATH=src python3 -m canvas2d_loop_kit.cli serve ./my-loop

# Export a self-contained single-file looping intro card (draft_only)
PYTHONPATH=src python3 -m canvas2d_loop_kit.cli intro-card ./intro.html \
  --title "Signal Bench" \
  --subtitle "Seeded deterministic preview" \
  --palette obsidian_amber \
  --fps 30 \
  --duration 6 \
  --seed 2026 \
  --manifest-out ./intro_manifest.json

# Export a Tiled 1.10 procedural tilemap and paired sprite-atlas UV manifest
PYTHONPATH=src python3 -m canvas2d_loop_kit.cli export-tilemap ./arena_map.tmj \
  --seed 1337 \
  --width 24 \
  --height 16 \
  --tile-size 32 \
  --atlas-out ./sprite_atlas_uv.json

# Export a standalone sprite-atlas pixel and normalized UV manifest
PYTHONPATH=src python3 -m canvas2d_loop_kit.cli export-atlas ./sprite_atlas_uv.json \
  --tile-size 32 \
  --columns 4 \
  --rows 4
```

Or run a scaffolded project directly with Node:

```bash
cd ./my-loop
node serve.mjs
```

## Browser Controls

- Move: `Arrow` keys or `WASD` (or on-screen touch pad)
- Action / Jump / Emit projectile: `Space` or `J` / `Enter`
- Pause / Resume: `P` or `Escape`
- Restart current seed: `R`
- Toggle debug overlay: `G` or `F3`
- Toggle synth audio: `M`
- Query overrides: `?mode=side_integrator&seed=42`

## Configuration Grid Rules

- All Python runtime modules under `src/canvas2d_loop_kit/` restrict inline numeric literals to `{0, 1, -1, 0.0, 1.0}`.
- All tunable parameters declare bounds and active values in `config/simulation_2d_grid.json`.
- Cell lifecycle transitions follow `represented -> applicable -> proposed -> dispatched -> evaluated -> verified -> promoted`; promoting an unverified cell is rejected by `GridLedger`.
- Boundary saturation triggers explicit `NodeGrid` generation expansion rather than silent clipping.

## License

MIT
