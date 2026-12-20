/**
 * Broad-phase SpatialHashGrid and narrow-phase AABB/circle collision helpers.
 * Pure module with deterministic ordering.
 */

export function aabbOverlap(a, b) {
  return (
    a.x < b.x + b.w &&
    a.x + a.w > b.x &&
    a.y < b.y + b.h &&
    a.y + a.h > b.y
  );
}

export function circleOverlap(a, b) {
  const dx = a.x - b.x;
  const dy = a.y - b.y;
  const sumR = a.r + b.r;
  return dx * dx + dy * dy <= sumR * sumR;
}

export function circleAabbOverlap(circle, rect) {
  const closestX = Math.max(rect.x, Math.min(circle.x, rect.x + rect.w));
  const closestY = Math.max(rect.y, Math.min(circle.y, rect.y + rect.h));
  const dx = circle.x - closestX;
  const dy = circle.y - closestY;
  return dx * dx + dy * dy < circle.r * circle.r;
}

export function resolveCircleAabb(circle, rect) {
  const closestX = Math.max(rect.x, Math.min(circle.x, rect.x + rect.w));
  const closestY = Math.max(rect.y, Math.min(circle.y, rect.y + rect.h));
  const dx = circle.x - closestX;
  const dy = circle.y - closestY;
  const distSq = dx * dx + dy * dy;
  if (distSq >= circle.r * circle.r) {
    return { hit: false, nx: 0, ny: 0, dx: 0, dy: 0 };
  }

  if (distSq > 0) {
    const dist = Math.sqrt(distSq);
    const nx = dx / dist;
    const ny = dy / dist;
    const push = circle.r - dist;
    return { hit: true, nx, ny, dx: nx * push, dy: ny * push };
  }

  const leftPen = circle.x - rect.x;
  const rightPen = rect.x + rect.w - circle.x;
  const topPen = circle.y - rect.y;
  const bottomPen = rect.y + rect.h - circle.y;
  const minPen = Math.min(leftPen, rightPen, topPen, bottomPen);
  if (minPen === leftPen) {
    return { hit: true, nx: -1, ny: 0, dx: -(leftPen + circle.r), dy: 0 };
  }
  if (minPen === rightPen) {
    return { hit: true, nx: 1, ny: 0, dx: rightPen + circle.r, dy: 0 };
  }
  if (minPen === topPen) {
    return { hit: true, nx: 0, ny: -1, dx: 0, dy: -(topPen + circle.r) };
  }
  return { hit: true, nx: 0, ny: 1, dx: 0, dy: bottomPen + circle.r };
}

export class SpatialHashGrid {
  constructor(cellSize) {
    this.cellSize = Math.max(1, Number(cellSize) || 1);
    this.buckets = new Map();
    this.items = [];
  }

  clear() {
    this.buckets.clear();
    this.items.length = 0;
  }

  _key(cx, cy) {
    return `${cx},${cy}`;
  }

  _boundsFor(item) {
    if (typeof item.r === "number") {
      return {
        minX: item.x - item.r,
        minY: item.y - item.r,
        maxX: item.x + item.r,
        maxY: item.y + item.r,
      };
    }
    return {
      minX: item.x,
      minY: item.y,
      maxX: item.x + item.w,
      maxY: item.y + item.h,
    };
  }

  insert(item) {
    const id = this.items.length;
    this.items.push(item);
    const bounds = this._boundsFor(item);
    const x0 = Math.floor(bounds.minX / this.cellSize);
    const y0 = Math.floor(bounds.minY / this.cellSize);
    const x1 = Math.floor(bounds.maxX / this.cellSize);
    const y1 = Math.floor(bounds.maxY / this.cellSize);
    for (let cy = y0; cy <= y1; cy += 1) {
      for (let cx = x0; cx <= x1; cx += 1) {
        const key = this._key(cx, cy);
        let list = this.buckets.get(key);
        if (!list) {
          list = [];
          this.buckets.set(key, list);
        }
        list.push(id);
      }
    }
    return id;
  }

  queryAabb(x, y, w, h) {
    const x0 = Math.floor(x / this.cellSize);
    const y0 = Math.floor(y / this.cellSize);
    const x1 = Math.floor((x + w) / this.cellSize);
    const y1 = Math.floor((y + h) / this.cellSize);
    const seen = new Set();
    const out = [];
    for (let cy = y0; cy <= y1; cy += 1) {
      for (let cx = x0; cx <= x1; cx += 1) {
        const list = this.buckets.get(this._key(cx, cy));
        if (!list) {
          continue;
        }
        for (let i = 0; i < list.length; i += 1) {
          const id = list[i];
          if (!seen.has(id)) {
            seen.add(id);
            out.push(this.items[id]);
          }
        }
      }
    }
    return out;
  }

  queryCircle(cx, cy, r) {
    return this.queryAabb(cx - r, cy - r, r * 2, r * 2);
  }

  stats() {
    return {
      cellSize: this.cellSize,
      bucketCount: this.buckets.size,
      itemCount: this.items.length,
    };
  }
}
