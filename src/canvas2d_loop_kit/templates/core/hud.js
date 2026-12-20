/**
 * DOM HUD updater and Canvas2D debug vector overlay renderer.
 */

export function createHudController(elements, params, handlers = {}) {
  const hashPreviewChars = Math.max(4, params.hash_preview_chars || 8);

  if (elements.pauseBtn && handlers.onPause) {
    elements.pauseBtn.addEventListener("click", handlers.onPause);
  }
  if (elements.restartBtn && handlers.onRestart) {
    elements.restartBtn.addEventListener("click", handlers.onRestart);
  }
  if (elements.debugBtn && handlers.onToggleDebug) {
    elements.debugBtn.addEventListener("click", handlers.onToggleDebug);
  }
  if (elements.muteBtn && handlers.onToggleMute) {
    elements.muteBtn.addEventListener("click", handlers.onToggleMute);
  }
  if (elements.modeSelect && handlers.onChangeMode) {
    elements.modeSelect.addEventListener("change", (event) => {
      handlers.onChangeMode(event.target.value);
    });
  }

  function update(snapshot, meta) {
    if (elements.scoreVal) {
      elements.scoreVal.textContent = String(snapshot.score);
    }
    if (elements.vitalityVal) {
      elements.vitalityVal.textContent = `${snapshot.actor.vitality}/${snapshot.actor.vitalityMax}`;
    }
    if (elements.progressVal) {
      if (snapshot.modeId === "arena_waves") {
        elements.progressVal.textContent = `W${snapshot.wave}/${snapshot.waveTarget}`;
      } else {
        elements.progressVal.textContent = `${snapshot.collectedCount}/${snapshot.collectibleTarget}`;
      }
    }
    if (elements.tickVal) {
      elements.tickVal.textContent = String(snapshot.tick);
    }
    if (elements.hashVal) {
      elements.hashVal.textContent = String(meta.stateHash || "").slice(0, hashPreviewChars);
    }
    if (elements.statusVal) {
      elements.statusVal.textContent = snapshot.status.toUpperCase();
      elements.statusVal.dataset.state = snapshot.status;
    }
    if (elements.fpsVal) {
      elements.fpsVal.textContent = String(Math.round(meta.fps || 0));
    }
    if (elements.seedVal) {
      elements.seedVal.textContent = String(snapshot.seed);
    }
    if (elements.pauseBtn) {
      elements.pauseBtn.textContent = snapshot.status === "paused" ? "Resume" : "Pause";
    }
    if (elements.debugBtn) {
      elements.debugBtn.dataset.active = meta.debug ? "true" : "false";
    }
    if (elements.muteBtn) {
      elements.muteBtn.textContent = meta.muted ? "Audio: Off" : "Audio: On";
      elements.muteBtn.dataset.active = meta.muted ? "false" : "true";
    }
    if (elements.modeSelect && elements.modeSelect.value !== snapshot.modeId) {
      elements.modeSelect.value = snapshot.modeId;
    }
  }

  return { update };
}

export function renderDebugOverlay(ctx, snapshot, spatialStats, meta) {
  const cellSize = spatialStats.cellSize || snapshot.tileSize;
  const worldW = snapshot.world.width;
  const worldH = snapshot.world.height;

  ctx.save();
  ctx.strokeStyle = "rgba(94, 234, 212, 0.14)";
  ctx.lineWidth = 1;
  ctx.beginPath();
  for (let x = 0; x <= worldW; x += cellSize) {
    ctx.moveTo(x, 0);
    ctx.lineTo(x, worldH);
  }
  for (let y = 0; y <= worldH; y += cellSize) {
    ctx.moveTo(0, y);
    ctx.lineTo(worldW, y);
  }
  ctx.stroke();

  const a = snapshot.actor;
  ctx.strokeStyle = "rgba(250, 204, 21, 0.85)";
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.arc(a.x, a.y, a.r + 3, 0, Math.PI * 2);
  ctx.stroke();

  ctx.beginPath();
  ctx.moveTo(a.x, a.y);
  ctx.lineTo(a.x + a.vx * 0.12, a.y + a.vy * 0.12);
  ctx.stroke();

  ctx.setLineDash([4, 4]);
  ctx.strokeStyle = snapshot.goalUnlocked ? "rgba(74, 222, 128, 0.55)" : "rgba(148, 163, 184, 0.4)";
  ctx.beginPath();
  ctx.moveTo(a.x, a.y);
  ctx.lineTo(snapshot.goal.x, snapshot.goal.y);
  ctx.stroke();
  ctx.setLineDash([]);
  ctx.restore();
}

export function renderDebugTelemetry(ctx, snapshot, spatialStats, meta) {
  const a = snapshot.actor;
  ctx.save();
  ctx.fillStyle = "rgba(15, 23, 42, 0.84)";
  ctx.fillRect(10, 10, 300, 68);
  ctx.strokeStyle = "rgba(56, 189, 248, 0.5)";
  ctx.strokeRect(10, 10, 300, 68);
  ctx.fillStyle = "#e2e8f0";
  ctx.font = "11px ui-monospace, SFMono-Regular, Menlo, monospace";
  ctx.fillText(`tick=${snapshot.tick} dt=${snapshot.dt.toFixed(4)}s fps=${Math.round(meta.fps)}`, 18, 28);
  ctx.fillText(
    `actor=(${a.x.toFixed(1)},${a.y.toFixed(1)}) vel=(${a.vx.toFixed(0)},${a.vy.toFixed(0)})`,
    18,
    45
  );
  ctx.fillText(
    `buckets=${spatialStats.bucketCount} hash=${String(meta.stateHash).slice(0, 12)}`,
    18,
    62
  );
  ctx.restore();
}
