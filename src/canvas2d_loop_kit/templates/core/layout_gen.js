/**
 * Seeded procedural layout generator for rooms/corridors, side-view stages,
 * and bounded multi-wave arenas. Pure module with zero DOM or clock usage.
 */

import { createPrng } from "./prng.js";

function carveRect(grid, cols, rows, rx, ry, rw, rh) {
  for (let y = ry; y < ry + rh; y += 1) {
    if (y <= 0 || y >= rows - 1) {
      continue;
    }
    for (let x = rx; x < rx + rw; x += 1) {
      if (x <= 0 || x >= cols - 1) {
        continue;
      }
      grid[y * cols + x] = 0;
    }
  }
}

function mergeSolidRuns(grid, cols, rows, tileSize) {
  const solids = [];
  for (let y = 0; y < rows; y += 1) {
    let runStart = -1;
    for (let x = 0; x <= cols; x += 1) {
      const solid = x < cols && grid[y * cols + x] === 1;
      if (solid && runStart === -1) {
        runStart = x;
      } else if (!solid && runStart !== -1) {
        solids.push({
          x: runStart * tileSize,
          y: y * tileSize,
          w: (x - runStart) * tileSize,
          h: tileSize,
          kind: "wall",
        });
        runStart = -1;
      }
    }
  }
  return solids;
}

export function generateStepCollectorLayout(params, seed) {
  const rng = createPrng(seed);
  const tileSize = params.tile_size_px;
  const cols = params.layout_cols;
  const rows = params.layout_rows;
  const width = cols * tileSize;
  const height = rows * tileSize;
  const grid = new Uint8Array(cols * rows);
  grid.fill(1);

  const minSize = params.layout_room_min_size;
  const maxSize = Math.max(minSize, params.layout_room_max_size);
  const targetRooms = params.layout_room_count;
  const corridorWidth = params.layout_corridor_width;
  const rooms = [];

  const maxAttempts = targetRooms * 16;
  for (let attempt = 0; attempt < maxAttempts && rooms.length < targetRooms; attempt += 1) {
    const rw = rng.nextInt(minSize, Math.min(maxSize, cols - 4));
    const rh = rng.nextInt(minSize, Math.min(maxSize, rows - 4));
    const rx = rng.nextInt(1, Math.max(1, cols - rw - 2));
    const ry = rng.nextInt(1, Math.max(1, rows - rh - 2));
    const candidate = { x: rx, y: ry, w: rw, h: rh };

    let overlaps = false;
    for (let i = 0; i < rooms.length; i += 1) {
      const other = rooms[i];
      if (
        candidate.x <= other.x + other.w &&
        candidate.x + candidate.w >= other.x &&
        candidate.y <= other.y + other.h &&
        candidate.y + candidate.h >= other.y
      ) {
        overlaps = true;
        break;
      }
    }
    if (!overlaps || rooms.length === 0) {
      carveRect(grid, cols, rows, rx, ry, rw, rh);
      rooms.push({
        id: rooms.length,
        x: rx,
        y: ry,
        w: rw,
        h: rh,
        cx: rx + Math.floor(rw / 2),
        cy: ry + Math.floor(rh / 2),
      });
    }
  }

  if (rooms.length < 2) {
    const fallbackA = { id: 0, x: 2, y: 2, w: minSize, h: minSize, cx: 2 + Math.floor(minSize / 2), cy: 2 + Math.floor(minSize / 2) };
    const fx = Math.max(2, cols - minSize - 2);
    const fy = Math.max(2, rows - minSize - 2);
    const fallbackB = { id: 1, x: fx, y: fy, w: minSize, h: minSize, cx: fx + Math.floor(minSize / 2), cy: fy + Math.floor(minSize / 2) };
    carveRect(grid, cols, rows, fallbackA.x, fallbackA.y, fallbackA.w, fallbackA.h);
    carveRect(grid, cols, rows, fallbackB.x, fallbackB.y, fallbackB.w, fallbackB.h);
    rooms.push(fallbackA, fallbackB);
  }

  const corridors = [];
  for (let i = 1; i < rooms.length; i += 1) {
    const prev = rooms[i - 1];
    const curr = rooms[i];
    const xStart = Math.min(prev.cx, curr.cx);
    const xSpan = Math.abs(prev.cx - curr.cx) + corridorWidth;
    const hy = Math.max(1, Math.min(rows - corridorWidth - 1, prev.cy));
    carveRect(grid, cols, rows, xStart, hy, xSpan, corridorWidth);
    corridors.push({ x: xStart, y: hy, w: xSpan, h: corridorWidth });

    const yStart = Math.min(prev.cy, curr.cy);
    const ySpan = Math.abs(prev.cy - curr.cy) + corridorWidth;
    const vx = Math.max(1, Math.min(cols - corridorWidth - 1, curr.cx));
    carveRect(grid, cols, rows, vx, yStart, corridorWidth, ySpan);
    corridors.push({ x: vx, y: yStart, w: corridorWidth, h: ySpan });
  }

  const solids = mergeSolidRuns(grid, cols, rows, tileSize);
  const firstRoom = rooms[0];
  const lastRoom = rooms[rooms.length - 1];
  const spawn = {
    x: (firstRoom.cx + 0.5) * tileSize,
    y: (firstRoom.cy + 0.5) * tileSize,
  };
  const goal = {
    x: (lastRoom.cx + 0.5) * tileSize,
    y: (lastRoom.cy + 0.5) * tileSize,
    r: params.collectible_radius_px * 1.8,
  };

  const walkable = [];
  for (let y = 1; y < rows - 1; y += 1) {
    for (let x = 1; x < cols - 1; x += 1) {
      if (grid[y * cols + x] === 0) {
        const wx = (x + 0.5) * tileSize;
        const wy = (y + 0.5) * tileSize;
        const distSpawn = Math.hypot(wx - spawn.x, wy - spawn.y);
        const distGoal = Math.hypot(wx - goal.x, wy - goal.y);
        if (distSpawn > tileSize * 1.2 && distGoal > tileSize * 0.9) {
          walkable.push({ tx: x, ty: y, x: wx, y: wy });
        }
      }
    }
  }

  const collectibles = [];
  const used = new Set();
  const targetCollectibles = Math.min(params.collectible_target_count, walkable.length);
  for (let i = 0; i < targetCollectibles; i += 1) {
    let pickIdx = rng.nextInt(0, walkable.length - 1);
    let guard = 0;
    while (used.has(pickIdx) && guard < walkable.length) {
      pickIdx = (pickIdx + 1) % walkable.length;
      guard += 1;
    }
    used.add(pickIdx);
    const cell = walkable[pickIdx];
    collectibles.push({
      id: i,
      x: cell.x,
      y: cell.y,
      r: params.collectible_radius_px,
      collected: false,
    });
  }

  const hazardAnchors = [];
  const hazardCount = Math.min(params.hazard_wave_base_count, Math.max(1, rooms.length - 1));
  for (let i = 0; i < hazardCount; i += 1) {
    const room = rooms[(i + 1) % rooms.length];
    const horizontal = i % 2 === 0;
    const minX = (room.x + 0.6) * tileSize;
    const maxX = (room.x + room.w - 0.6) * tileSize;
    const minY = (room.y + 0.6) * tileSize;
    const maxY = (room.y + room.h - 0.6) * tileSize;
    hazardAnchors.push({
      x: horizontal ? minX : (minX + maxX) * 0.5,
      y: horizontal ? (minY + maxY) * 0.5 : minY,
      axis: horizontal ? "x" : "y",
      minBound: horizontal ? minX : minY,
      maxBound: horizontal ? maxX : maxY,
      dir: i % 2 === 0 ? 1 : -1,
    });
  }

  return {
    modeId: "step_collector",
    width,
    height,
    tileSize,
    cols,
    rows,
    rooms,
    corridors,
    solids,
    gridCells: Array.from(grid),
    spawn,
    goal,
    collectibles,
    hazardAnchors,
  };
}

export function generateSideIntegratorLayout(params, seed) {
  const rng = createPrng(seed);
  const tileSize = params.tile_size_px;
  const cols = Math.max(params.layout_cols, 36);
  const rows = Math.max(params.layout_rows, 14);
  const width = cols * tileSize;
  const height = rows * tileSize;
  const solids = [
    { x: 0, y: 0, w: tileSize, h: height, kind: "wall" },
    { x: width - tileSize, y: 0, w: tileSize, h: height, kind: "wall" },
  ];

  const minGap = params.platform_gap_min_tiles;
  const maxGap = Math.max(minGap, params.platform_gap_max_tiles);
  const maxJumpHeightPx =
    params.gravity_px_s2 > 0
      ? (params.jump_velocity_px_s * params.jump_velocity_px_s) / (2 * params.gravity_px_s2)
      : tileSize * 3;
  const maxStepTiles = Math.max(1, Math.min(2, Math.floor((maxJumpHeightPx * 0.65) / tileSize)));

  const platforms = [];
  let cursorX = 1;
  let elevationRow = rows - 3;

  const startWidth = 7;
  const startPlatform = {
    x: cursorX * tileSize,
    y: elevationRow * tileSize,
    w: startWidth * tileSize,
    h: tileSize,
    kind: "platform",
  };
  platforms.push(startPlatform);
  solids.push(startPlatform);
  cursorX += startWidth;

  const collectibles = [];
  const hazardAnchors = [];

  while (cursorX < cols - 7) {
    const gap = rng.nextInt(minGap, maxGap);
    const stepDelta = rng.nextInt(-maxStepTiles, maxStepTiles);
    elevationRow = Math.max(5, Math.min(rows - 2, elevationRow + stepDelta));
    cursorX += gap;
    const span = rng.nextInt(4, 7);
    const clampedSpan = Math.min(span, cols - cursorX - 2);
    if (clampedSpan < 3) {
      break;
    }
    const plat = {
      x: cursorX * tileSize,
      y: elevationRow * tileSize,
      w: clampedSpan * tileSize,
      h: tileSize,
      kind: "platform",
    };
    platforms.push(plat);
    solids.push(plat);

    if (collectibles.length < params.collectible_target_count) {
      collectibles.push({
        id: collectibles.length,
        x: plat.x + plat.w * 0.5,
        y: plat.y - tileSize * 1.1,
        r: params.collectible_radius_px,
        collected: false,
      });
    }

    if (clampedSpan >= 5 && hazardAnchors.length < params.hazard_wave_base_count) {
      hazardAnchors.push({
        x: plat.x + params.hazard_radius_px * 1.5,
        y: plat.y - params.hazard_radius_px - 2,
        axis: "x",
        minBound: plat.x + params.hazard_radius_px * 1.2,
        maxBound: plat.x + plat.w - params.hazard_radius_px * 1.2,
        dir: hazardAnchors.length % 2 === 0 ? 1 : -1,
      });
    }

    cursorX += clampedSpan;
  }

  const lastPlatform = platforms[platforms.length - 1];
  const spawn = {
    x: startPlatform.x + tileSize * 2,
    y: startPlatform.y - params.actor_radius_px - 2,
  };
  const goal = {
    x: lastPlatform.x + lastPlatform.w - tileSize * 1.5,
    y: lastPlatform.y - tileSize * 0.9,
    r: params.collectible_radius_px * 1.9,
  };

  while (collectibles.length < params.collectible_target_count && platforms.length > 0) {
    const plat = platforms[collectibles.length % platforms.length];
    collectibles.push({
      id: collectibles.length,
      x: plat.x + plat.w * rng.nextRange(0.25, 0.75),
      y: plat.y - tileSize * rng.nextRange(1.0, 2.0),
      r: params.collectible_radius_px,
      collected: false,
    });
  }

  return {
    modeId: "side_integrator",
    width,
    height,
    tileSize,
    cols,
    rows,
    rooms: [],
    corridors: [],
    platforms,
    solids,
    gridCells: [],
    spawn,
    goal,
    collectibles,
    hazardAnchors,
  };
}

export function generateArenaWavesLayout(params, seed) {
  const rng = createPrng(seed);
  const tileSize = params.tile_size_px;
  const cols = params.layout_cols;
  const rows = params.layout_rows;
  const width = cols * tileSize;
  const height = rows * tileSize;

  const solids = [
    { x: 0, y: 0, w: width, h: tileSize, kind: "wall" },
    { x: 0, y: height - tileSize, w: width, h: tileSize, kind: "wall" },
    { x: 0, y: tileSize, w: tileSize, h: height - tileSize * 2, kind: "wall" },
    { x: width - tileSize, y: tileSize, w: tileSize, h: height - tileSize * 2, kind: "wall" },
  ];

  const centerX = width * 0.5;
  const centerY = height * 0.5;
  const pillarOffsetX = Math.max(tileSize * 3, width * 0.24);
  const pillarOffsetY = Math.max(tileSize * 2.5, height * 0.24);
  const pillarW = tileSize * 1.4;
  const pillarH = tileSize * 1.4;

  const symmetrySigns = [
    [-1, -1],
    [1, -1],
    [-1, 1],
    [1, 1],
  ];
  const jitter = rng.nextRange(-tileSize * 0.3, tileSize * 0.3);
  for (let i = 0; i < symmetrySigns.length; i += 1) {
    const [sx, sy] = symmetrySigns[i];
    solids.push({
      x: centerX + sx * pillarOffsetX + sx * jitter - pillarW * 0.5,
      y: centerY + sy * pillarOffsetY - pillarH * 0.5,
      w: pillarW,
      h: pillarH,
      kind: "pillar",
    });
  }

  const spawn = { x: centerX, y: centerY };
  const goal = { x: centerX, y: tileSize * 2.4, r: params.collectible_radius_px * 1.7 };

  const collectibles = [];
  for (let i = 0; i < params.collectible_target_count; i += 1) {
    const angle = (i / Math.max(1, params.collectible_target_count)) * Math.PI * 2 + rng.nextRange(-0.15, 0.15);
    const radiusX = width * 0.34;
    const radiusY = height * 0.32;
    collectibles.push({
      id: i,
      x: Math.max(tileSize * 2, Math.min(width - tileSize * 2, centerX + Math.cos(angle) * radiusX)),
      y: Math.max(tileSize * 2, Math.min(height - tileSize * 2, centerY + Math.sin(angle) * radiusY)),
      r: params.collectible_radius_px,
      collected: false,
    });
  }

  const margin = tileSize * 1.8;
  const hazardAnchors = [
    { x: margin, y: margin, axis: "seek", minBound: 0, maxBound: 0, dir: 1 },
    { x: width - margin, y: margin, axis: "seek", minBound: 0, maxBound: 0, dir: -1 },
    { x: margin, y: height - margin, axis: "seek", minBound: 0, maxBound: 0, dir: 1 },
    { x: width - margin, y: height - margin, axis: "seek", minBound: 0, maxBound: 0, dir: -1 },
    { x: centerX, y: margin, axis: "seek", minBound: 0, maxBound: 0, dir: 1 },
    { x: centerX, y: height - margin, axis: "seek", minBound: 0, maxBound: 0, dir: -1 },
  ];

  return {
    modeId: "arena_waves",
    width,
    height,
    tileSize,
    cols,
    rows,
    rooms: [],
    corridors: [],
    solids,
    gridCells: [],
    spawn,
    goal,
    collectibles,
    hazardAnchors,
  };
}

export function generateLayout(modeId, params, seed) {
  if (modeId === "side_integrator") {
    return generateSideIntegratorLayout(params, seed);
  }
  if (modeId === "arena_waves") {
    return generateArenaWavesLayout(params, seed);
  }
  return generateStepCollectorLayout(params, seed);
}
