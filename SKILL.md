---
name: canvas2d-loop-kit
description: Domain-agnostic, zero-dependency, grid-configured Canvas2D deterministic simulation loop toolkit with Set-of-Mark (SoM) bounding-box overlays, virtual-clock action-tape export (0-100 analog frame stability, 70.0 default floor), and RFC 8785 JCS digests.
---

# canvas2d-loop-kit

Scaffold, validate, test, serve, and export deterministic fixed-timestep Canvas2D simulations (`step_collector`, `side_integrator`, `arena_waves`) and Set-of-Mark (`SoM`) virtual-clock action tapes governed by declarative `config/*.json` grids.

## Guardrails
- Keep `kernel.js` free of DOM, `Date.now`, `performance.now`, and `Math.random` so identical seeds and inputs produce identical FNV-1a state hashes in Node and browsers.
- Export Set-of-Mark virtual-clock action tapes via `export_virtual_clock_action_tape()` against the `0-100` analog frame-stability floor (`70.0` default, `85.0` `regime_som_strict`) and verify RFC 8785 JCS hash chains via `verify_virtual_clock_action_tape()`.
- Restrict inline numeric literals in `src/canvas2d_loop_kit/*.py` to `{0, 1, -1, 0.0, 1.0}`; declare tunable parameters in `config/*.json`.
- Enforce `GridLedger` stage ordering (`represented -> applicable -> proposed -> dispatched -> evaluated -> verified -> promoted`); never promote unverified cells.
- Serve scaffolded output strictly on `127.0.0.1` via `serve.mjs` with path-traversal protection.

## Workflow
1. Inspect active grid settings: `PYTHONPATH=src python3 -m canvas2d_loop_kit.cli grid-status`.
2. Scaffold a standalone project: `PYTHONPATH=src python3 -m canvas2d_loop_kit.cli init ./my-loop --mode arena_waves --seed 1337`.
3. Export and verify a Set-of-Mark virtual-clock action tape:
   - `PYTHONPATH=src python3 -m canvas2d_loop_kit.cli export-som-tape frames.json --out /tmp/som_tape.json`
   - `PYTHONPATH=src python3 -m canvas2d_loop_kit.cli verify-som-tape /tmp/som_tape.json`
4. Validate conformance, naming, and bounds: `PYTHONPATH=src python3 -m canvas2d_loop_kit.cli validate ./my-loop`.
5. Run verification tests: `PYTHONPATH=src python3 -m pytest -q` and `node --test tests/test_kernel_determinism.mjs`.
