/**
 * Deterministic PRNG (Mulberry32) and FNV-1a 32-bit hashing utilities.
 * Pure module: zero DOM, clock, or Math.random dependencies.
 */

const FNV_OFFSET_BASIS = 0x811c9dc5;
const FNV_PRIME = 0x01000193;
const UINT32_MOD = 0x100000000;

export function normalizeSeed(seed) {
  const num = Number(seed);
  if (!Number.isFinite(num)) {
    return 1;
  }
  const intVal = Math.trunc(num) >>> 0;
  return intVal === 0 ? 1 : intVal;
}

export function createPrng(seed) {
  let state = normalizeSeed(seed);

  function nextUint32() {
    state = (state + 0x6d2b79f5) >>> 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return (t ^ (t >>> 14)) >>> 0;
  }

  function next() {
    return nextUint32() / UINT32_MOD;
  }

  function nextRange(minValue, maxValue) {
    return minValue + (maxValue - minValue) * next();
  }

  function nextInt(minInclusive, maxInclusive) {
    const low = Math.ceil(minInclusive);
    const high = Math.floor(maxInclusive);
    if (high <= low) {
      return low;
    }
    const span = high - low + 1;
    return low + (nextUint32() % span);
  }

  function pick(items) {
    if (!items || items.length === 0) {
      return null;
    }
    return items[nextUint32() % items.length];
  }

  return {
    next,
    nextUint32,
    nextRange,
    nextInt,
    pick,
    getState: () => state >>> 0,
    setState: (value) => {
      state = normalizeSeed(value);
    },
  };
}

export function fnv1aUpdate(hash, text) {
  let h = hash >>> 0;
  const str = String(text);
  for (let i = 0; i < str.length; i += 1) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, FNV_PRIME) >>> 0;
  }
  return h >>> 0;
}

export function fnv1aHex(text) {
  const hash = fnv1aUpdate(FNV_OFFSET_BASIS, text);
  return hash.toString(16).padStart(8, "0");
}

export function hashTokens(tokens) {
  let h = FNV_OFFSET_BASIS;
  for (let i = 0; i < tokens.length; i += 1) {
    h = fnv1aUpdate(h, tokens[i]);
    h = fnv1aUpdate(h, "|");
  }
  return h.toString(16).padStart(8, "0");
}
