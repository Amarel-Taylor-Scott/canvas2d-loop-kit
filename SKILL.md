---
name: canvas2d-loop-kit
description: Domain-agnostic, zero-dependency, grid-configured Canvas2D deterministic simulation loop toolkit with spatial-hash collision, procedural layouts, and three runnable modes.
---

# canvas2d-loop-kit

Scaffold, validate, test, and serve deterministic fixed-timestep Canvas2D simulations (`step_collector`, `side_integrator`, `arena_waves`) governed by `config/simulation_2d_grid.json`.

## Guardrails
- Keep `kernel.js` free of DOM, `Date.now`, `performance.now`, and `Math.random` so identical seeds and inputs produce identical FNV-1a state hashes in Node and browsers.
- Restrict inline numeric literals in `src/canvas2d_loop_kit/*.py` to `{0, 1, -1, 0.0, 1.0}`; declare tunable parameters in `config/simulation_2d_grid.json`.
- Enforce `GridLedger` stage ordering (`represented -> applicable -> proposed -> dispatched -> evaluated -> verified -> promoted`); never promote unverified cells.
- Serve scaffolded output strictly on `127.0.0.1` via `serve.mjs` with path-traversal protection.

## Workflow
1. Inspect active grid settings: `PYTHONPATH=src python3 -m canvas2d_loop_kit.cli grid-status`.
2. Scaffold a standalone project: `PYTHONPATH=src python3 -m canvas2d_loop_kit.cli init ./my-loop --mode arena_waves --seed 1337` (or `step_collector`, `side_integrator`).
3. Validate conformance, naming, and bounds: `PYTHONPATH=src python3 -m canvas2d_loop_kit.cli validate ./my-loop`.
4. Serve locally: `PYTHONPATH=src python3 -m canvas2d_loop_kit.cli serve ./my-loop` (or `node serve.mjs` inside `./my-loop`).
5. Export a self-contained `draft_only` looping Canvas2D intro card: `PYTHONPATH=src python3 -m canvas2d_loop_kit.cli intro-card ./intro.html --title "Title" --subtitle "Subtitle" --palette slate_cyan --fps 30 --duration 6 --seed 1337`.
6. Run verification tests: `PYTHONPATH=src python3 -m pytest -q` and `npm test` (`node --test tests/test_kernel_determinism.mjs`).
