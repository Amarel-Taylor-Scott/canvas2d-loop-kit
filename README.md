# canvas2d-loop-kit

Domain-agnostic, zero-dependency, grid-configured Canvas2D deterministic simulation loop toolkit with Set-of-Mark (`SoM`) interactive bounding-box overlays, virtual-clock action-tape export (`0-100` analog frame-stability confidence, `70.0` default usable floor), and tamper-evident **RFC 8785 JCS SHA-256** digests.

Every physics, viewport, tick-rate, layout, object pool, input buffer, audio synth, Set-of-Mark tape, and local HTTP port parameter resolves from declarative JSON `NodeGrid` specs (`config/simulation_2d_grid.json`, `config/intro_card_grid.json`, `config/tilemap_atlas_grid.json`, `config/som_action_tape_grid.json`).

## Features (`v0.2.0`)

- **Set-of-Mark (`SoM`) Bounding Boxes & Virtual-Clock Action-Tape Export (`som_action_tape.py`, `jcs.py`, `config/som_action_tape_grid.json`):**
  - Deterministically assigns `1..N` Set-of-Mark bounding boxes (`build_som_bounding_boxes`) sorted by `(y, x, entity_id)` with viewport-bounds verification.
  - Exports RFC 8785 JCS hash-chained virtual-clock action tapes (`export_virtual_clock_action_tape`), scores continuous `0-100` `frame_stability_confidence_0_100` against the `70.0` default usable floor (`85.0` `regime_som_strict`), penalizes dt jitter, out-of-bounds bounding boxes, frozen state-hash stalls, and non-monotonic ticks, and verifies full chain + bundle integrity offline via `verify_virtual_clock_action_tape()`.
- **Pure deterministic kernel** (`kernel.js`): fixed-timestep simulation with zero DOM, `Date.now`, `performance.now`, or `Math.random` dependencies. Identical seed and input frames yield identical FNV-1a state hashes in both Node and the browser.
- **Broad-phase and narrow-phase collision** (`collision.js`): `SpatialHashGrid` broad-phase index paired with AABB-AABB, circle-circle, and circle-AABB intersection and separation helpers.
- **Seeded procedural layout generator** (`layout_gen.js`): builds connected room/corridor grids, side-view platform courses, and bounded multi-wave arenas deterministically from an integer seed.
- **Three playable mode presets**: `step_collector`, `side_integrator`, and `arena_waves`.
- **Deterministic intro card exporter** (`intro_card.py`) and **Tiled-compatible procedural tilemap & sprite-atlas UV exporter** (`tilemap_atlas.py`).
- **Conformance gates** (`gates.py`): AST check enforcing zero hardcoded numeric magic literals in `src/canvas2d_loop_kit/*.py`, domain-agnostic naming checks, and template purity/bounds verification.

## Quick Start

```bash
# Run Python conformance, grid, scaffold, SoM action-tape, and CLI tests
PYTHONPATH=src python3 -m pytest -q

# Run Node deterministic kernel tests across all 3 modes
node --test tests/test_kernel_determinism.mjs

# Export and verify a Set-of-Mark virtual-clock action tape (RFC 8785 JCS)
PYTHONPATH=src python3 -m canvas2d_loop_kit.cli export-som-tape frames.json --out /tmp/som_tape.json
PYTHONPATH=src python3 -m canvas2d_loop_kit.cli verify-som-tape /tmp/som_tape.json

# Inspect the active configuration grid or scaffold a runnable project
PYTHONPATH=src python3 -m canvas2d_loop_kit.cli grid-status
PYTHONPATH=src python3 -m canvas2d_loop_kit.cli init ./my-loop --mode arena_waves --seed 1337
PYTHONPATH=src python3 -m canvas2d_loop_kit.cli validate ./my-loop
PYTHONPATH=src python3 -m canvas2d_loop_kit.cli serve ./my-loop
```

## Configuration Grid Rules

- All Python runtime modules under `src/canvas2d_loop_kit/` restrict inline numeric literals to `{0, 1, -1, 0.0, 1.0}`, enforced mechanically by `ZeroHardcodedValuesAstGate`.
- All tunable parameters declare bounds and active values in declarative `config/*.json` grids.
- Cell lifecycle transitions follow `represented -> applicable -> proposed -> dispatched -> evaluated -> verified -> promoted`; promoting an unverified cell is rejected by `GridLedger`.

## Reference Artifacts & Analog Org Brain Ecosystem

- Agent Skill specification: [SKILL.md](SKILL.md)
- LLM context index: [llms.txt](llms.txt)
- Prior art & clean-room attribution: [ATTRIBUTION_AND_PRIOR_ART.md](ATTRIBUTION_AND_PRIOR_ART.md)
- **Open-Core Analog Org Brain Generator:** [Amarel-Taylor-Scott/org-brain-generator](https://github.com/Amarel-Taylor-Scott/org-brain-generator)
- **Computer-Use Org Brain Overview:** [teleionlabs.com/computer-use](https://teleionlabs.com/computer-use)
- **Interactive Pre-Click Confidence Co-Pilot Playground:** [amarel-taylor-scott.github.io/playgrounds/pre-click-confidence-copilot](https://amarel-taylor-scott.github.io/playgrounds/pre-click-confidence-copilot/)
- [Teleion Labs](https://teleionlabs.com/): Your Org Brain is a combined graph and vector database that supercharges your bots and agents.

## License

MIT License. See [LICENSE](LICENSE).
