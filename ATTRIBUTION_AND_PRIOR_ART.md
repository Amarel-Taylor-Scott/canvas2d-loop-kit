# Attribution, Prior Art, and Originality Notice

This repository contains **original, clean-room zero-dependency JavaScript implementations** released under the MIT License (`LICENSE`). No third-party game assets, audio samples, or physics libraries are bundled.

| Concept Used | Foundational Author(s) / Reference | Our Implementation |
| :--- | :--- | :--- |
| Fixed-Timestep Deterministic Loops | G. Fiedler (2004), *Fix Your Timestep* pattern | Pure headless `kernel.js` with zero `Date.now`, `performance.now`, or `Math.random`. |
| Spatial Hash Broad-Phase | M. Teschner et al. (2003), *Optimized Spatial Hashing for Collision Detection* | `SpatialHashGrid` paired with AABB/circle narrow-phase helpers in `collision.js`. |
| FNV-1a State Hashing | G. Fowler, L. C. Noll, K.-P. Vo | Deterministic cross-runtime simulation state digesting. |
| Procedural Web Audio | W3C Web Audio API specification | Optional runtime-synthesized SFX with zero bundled audio files. |

Please report any missing attribution or license notice issue via the repository tracker.
