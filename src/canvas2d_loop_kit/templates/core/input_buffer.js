/**
 * Frame-indexed input buffer plus keyboard and touch control adapter.
 * Ring buffer helpers stay pure for deterministic replay tests.
 */

export function createEmptyInput() {
  return {
    moveX: 0,
    moveY: 0,
    action: false,
    actionPressed: false,
    pausePressed: false,
    restartPressed: false,
  };
}

export function normalizeInput(raw) {
  const src = raw || {};
  let mx = Number(src.moveX) || 0;
  let my = Number(src.moveY) || 0;
  mx = Math.max(-1, Math.min(1, mx));
  my = Math.max(-1, Math.min(1, my));
  const len = Math.hypot(mx, my);
  if (len > 1) {
    mx /= len;
    my /= len;
  }
  return {
    moveX: mx,
    moveY: my,
    action: Boolean(src.action),
    actionPressed: Boolean(src.actionPressed),
    pausePressed: Boolean(src.pausePressed),
    restartPressed: Boolean(src.restartPressed),
  };
}

export class InputBuffer {
  constructor(capacity) {
    this.capacity = Math.max(1, Math.trunc(Number(capacity) || 1));
    this.entries = [];
  }

  push(tick, input) {
    const record = {
      tick: Math.trunc(Number(tick) || 0),
      input: normalizeInput(input),
    };
    this.entries.push(record);
    if (this.entries.length > this.capacity) {
      this.entries.shift();
    }
    return record;
  }

  getAtTick(tick) {
    for (let i = this.entries.length - 1; i >= 0; i -= 1) {
      if (this.entries[i].tick === tick) {
        return this.entries[i].input;
      }
    }
    return null;
  }

  hasRecentAction(currentTick, windowTicks) {
    const minTick = currentTick - Math.max(0, windowTicks);
    for (let i = this.entries.length - 1; i >= 0; i -= 1) {
      const entry = this.entries[i];
      if (entry.tick < minTick) {
        break;
      }
      if (entry.input.actionPressed) {
        return true;
      }
    }
    return false;
  }

  clear() {
    this.entries.length = 0;
  }

  serialize() {
    return this.entries.map((entry) => ({ tick: entry.tick, ...entry.input }));
  }
}

export function attachBrowserInput(targetWindow, targetDoc, touchContainer, callbacks = {}) {
  const held = new Set();
  const touchHeld = new Set();
  let queuedActionPress = false;
  let queuedPausePress = false;
  let queuedRestartPress = false;

  const preventKeys = new Set([
    "ArrowUp",
    "ArrowDown",
    "ArrowLeft",
    "ArrowRight",
    "Space",
  ]);

  function onKeyDown(event) {
    if (preventKeys.has(event.code)) {
      event.preventDefault();
    }
    if (!held.has(event.code)) {
      if (event.code === "Space" || event.code === "Enter" || event.code === "KeyJ") {
        queuedActionPress = true;
      } else if (event.code === "KeyP" || event.code === "Escape") {
        queuedPausePress = true;
      } else if (event.code === "KeyR") {
        queuedRestartPress = true;
      } else if (event.code === "KeyG" || event.code === "F3") {
        event.preventDefault();
        if (callbacks.onToggleDebug) {
          callbacks.onToggleDebug();
        }
      } else if (event.code === "KeyM") {
        if (callbacks.onToggleMute) {
          callbacks.onToggleMute();
        }
      }
    }
    held.add(event.code);
    if (callbacks.onUserGesture) {
      callbacks.onUserGesture();
    }
  }

  function onKeyUp(event) {
    held.delete(event.code);
  }

  function onBlur() {
    held.clear();
    touchHeld.clear();
  }

  targetWindow.addEventListener("keydown", onKeyDown, { passive: false });
  targetWindow.addEventListener("keyup", onKeyUp);
  targetWindow.addEventListener("blur", onBlur);

  const touchBindings = [];
  if (touchContainer) {
    const buttons = touchContainer.querySelectorAll("[data-control]");
    buttons.forEach((btn) => {
      const code = btn.getAttribute("data-control");
      const down = (event) => {
        event.preventDefault();
        if (callbacks.onUserGesture) {
          callbacks.onUserGesture();
        }
        if (code === "action" && !touchHeld.has(code)) {
          queuedActionPress = true;
        }
        touchHeld.add(code);
        btn.classList.add("active");
      };
      const up = (event) => {
        event.preventDefault();
        touchHeld.delete(code);
        btn.classList.remove("active");
      };
      btn.addEventListener("pointerdown", down);
      btn.addEventListener("pointerup", up);
      btn.addEventListener("pointercancel", up);
      btn.addEventListener("pointerleave", up);
      touchBindings.push({ btn, down, up });
    });
  }

  function sampleTickInput() {
    const left = held.has("ArrowLeft") || held.has("KeyA") || touchHeld.has("left");
    const right = held.has("ArrowRight") || held.has("KeyD") || touchHeld.has("right");
    const up = held.has("ArrowUp") || held.has("KeyW") || touchHeld.has("up");
    const down = held.has("ArrowDown") || held.has("KeyS") || touchHeld.has("down");
    const action = held.has("Space") || held.has("Enter") || held.has("KeyJ") || touchHeld.has("action");

    const sampled = normalizeInput({
      moveX: (right ? 1 : 0) - (left ? 1 : 0),
      moveY: (down ? 1 : 0) - (up ? 1 : 0),
      action,
      actionPressed: queuedActionPress,
      pausePressed: queuedPausePress,
      restartPressed: queuedRestartPress,
    });
    queuedActionPress = false;
    queuedPausePress = false;
    queuedRestartPress = false;
    return sampled;
  }

  function detach() {
    targetWindow.removeEventListener("keydown", onKeyDown);
    targetWindow.removeEventListener("keyup", onKeyUp);
    targetWindow.removeEventListener("blur", onBlur);
    for (let i = 0; i < touchBindings.length; i += 1) {
      const { btn, down, up } = touchBindings[i];
      btn.removeEventListener("pointerdown", down);
      btn.removeEventListener("pointerup", up);
      btn.removeEventListener("pointercancel", up);
      btn.removeEventListener("pointerleave", up);
    }
  }

  return { sampleTickInput, detach };
}
