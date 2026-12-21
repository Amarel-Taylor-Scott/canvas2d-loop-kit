"""Deterministic Set-of-Mark (SoM) interactive bounding-box and virtual-clock action-tape exporter."""

from __future__ import annotations

import hmac
import json
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

from .grid_runtime import NodeGrid
from .jcs import jcs_sha256, resolve_som_action_tape_grid_path, verify_jcs_digest


def load_som_action_tape_grid(path: Optional[str | Path] = None) -> NodeGrid:
    """Load the declarative Set-of-Mark action-tape NodeGrid."""
    target = resolve_som_action_tape_grid_path() if path is None else Path(path)
    return NodeGrid.from_file(target)


def _clamp(value: float, low: float, high: float) -> float:
    if value < low:
        return low
    if value > high:
        return high
    return value


def build_som_bounding_boxes(
    entities: Sequence[Mapping[str, Any]],
    *,
    viewport_width_px: Optional[int] = None,
    viewport_height_px: Optional[int] = None,
    grid: Optional[NodeGrid] = None,
) -> Dict[str, Any]:
    """Deterministically assign 1..N Set-of-Mark bounding boxes to interactive 2D entities."""
    active = load_som_action_tape_grid() if grid is None else grid
    vp_w = active.get_int("default_viewport_width_px") if viewport_width_px is None else int(viewport_width_px)
    vp_h = active.get_int("default_viewport_height_px") if viewport_height_px is None else int(viewport_height_px)
    max_marks = active.get_int("max_som_marks")
    min_bbox = float(active.get_int("min_bbox_px"))
    diam_factor = active.get_float("radius_to_diameter_factor")
    round_digits = active.get_int("round_digits")

    normalized: List[Dict[str, Any]] = []
    for idx, ent in enumerate(entities):
        if not isinstance(ent, Mapping):
            continue
        ent_id = str(ent.get("entity_id") or ent.get("id") or f"ent_{idx}")
        role = str(ent.get("role") or ent.get("kind") or "interactive_node")
        label = str(ent.get("label") or ent_id)

        if ent.get("width") is not None and ent.get("height") is not None:
            w = max(min_bbox, float(ent["width"]))
            h = max(min_bbox, float(ent["height"]))
            x = float(ent.get("x", 0.0))
            y = float(ent.get("y", 0.0))
        else:
            radius = max(min_bbox, float(ent.get("radius", min_bbox)))
            w = radius * diam_factor
            h = radius * diam_factor
            x = float(ent.get("x", 0.0)) - radius
            y = float(ent.get("y", 0.0)) - radius

        in_bounds = (
            x >= 0.0
            and y >= 0.0
            and (x + w) <= float(vp_w)
            and (y + h) <= float(vp_h)
        )
        normalized.append({
            "entity_id": ent_id,
            "role": role,
            "label": label,
            "x": round(x, round_digits),
            "y": round(y, round_digits),
            "width": round(w, round_digits),
            "height": round(h, round_digits),
            "in_viewport_bounds": in_bounds,
        })

    normalized.sort(key=lambda item: (float(item["y"]), float(item["x"]), str(item["entity_id"])))
    capped = normalized[:max_marks]

    marks: List[Dict[str, Any]] = []
    oob_count = 0
    for mark_idx, item in enumerate(capped, start=1):
        if not item["in_viewport_bounds"]:
            oob_count += 1
        marks.append({
            "som_mark_id": mark_idx,
            **item,
        })

    return {
        "viewport_width_px": vp_w,
        "viewport_height_px": vp_h,
        "mark_count": len(marks),
        "out_of_bounds_count": oob_count,
        "som_marks": marks,
    }


def export_virtual_clock_action_tape(
    frames: Sequence[Mapping[str, Any]],
    *,
    seed: Optional[int] = None,
    mode_id: str = "step_collector",
    tick_rate_hz: Optional[int] = None,
    viewport_width_px: Optional[int] = None,
    viewport_height_px: Optional[int] = None,
    regime: Optional[str] = None,
    usable_floor_override: Optional[float] = None,
    output_path: Optional[str | Path] = None,
    grid: Optional[NodeGrid] = None,
) -> Dict[str, Any]:
    """Export an RFC 8785 JCS hash-chained virtual-clock SoM action tape with 0-100 analog stability confidence."""
    base_grid = load_som_action_tape_grid() if grid is None else grid
    active = base_grid.select_regime(regime) if regime else base_grid

    scale_max = active.get_float("scale_max")
    round_digits = active.get_int("round_digits")
    hex_len = active.get_int("sha256_hex_length")
    ms_per_sec = active.get_float("ms_per_second")
    hz = active.get_int("default_tick_rate_hz") if tick_rate_hz is None else max(1, int(tick_rate_hz))
    expected_dt_ms = ms_per_sec / float(hz)
    max_dt_drift = active.get_float("max_dt_drift_ratio")
    max_frames = active.get_int("max_tape_frames")
    max_stall_before_pen = active.get_int("max_stall_streak_before_penalty")

    pen_jitter = active.get_float("penalty_dt_jitter_0_100")
    pen_oob = active.get_float("penalty_oob_bbox_0_100")
    pen_stall = active.get_float("penalty_stall_frame_0_100")
    pen_non_mono = active.get_float("penalty_non_monotonic_tick_0_100")

    raw_floor = (
        active.get_float("usable_stability_floor_0_100")
        if usable_floor_override is None
        else float(usable_floor_override)
    )
    usable_floor = round(active.clamp_float("usable_stability_floor_0_100", raw_floor), round_digits)

    fill_char = active.get_str("tape_genesis_fill_char")
    step_schema_id = active.get_str("step_schema_id")
    receipt_schema_id = active.get_str("receipt_schema_id")
    resolved_seed = active.get_int("default_seed") if seed is None else int(seed)

    bounded_frames = list(frames)[:max_frames]
    prev_step_sha = fill_char * hex_len
    sealed_steps: List[Dict[str, Any]] = []

    jitter_events = 0
    oob_box_events = 0
    non_monotonic_ticks = 0
    stall_streak = 0
    max_stall_streak = 0
    prev_tick: Optional[int] = None
    prev_state_hash: Optional[str] = None

    for idx, frame in enumerate(bounded_frames):
        if not isinstance(frame, Mapping):
            continue
        tick = int(frame.get("tick", idx))
        if prev_tick is not None and tick <= prev_tick:
            non_monotonic_ticks += 1
        prev_tick = tick

        virtual_time_ms = round(
            float(frame.get("virtual_time_ms", float(tick) * expected_dt_ms)),
            round_digits,
        )
        frame_dt_ms = round(float(frame.get("frame_dt_ms", expected_dt_ms)), round_digits)
        if expected_dt_ms > 0.0:
            drift = abs(frame_dt_ms - expected_dt_ms) / expected_dt_ms
            if drift > max_dt_drift:
                jitter_events += 1

        state_hash = str(frame.get("state_hash") or f"tick_{tick}")
        if prev_state_hash is not None and state_hash == prev_state_hash:
            stall_streak += 1
        else:
            stall_streak = 1
        prev_state_hash = state_hash
        if stall_streak > max_stall_streak:
            max_stall_streak = stall_streak

        raw_entities = frame.get("entities")
        if isinstance(raw_entities, Sequence) and not isinstance(raw_entities, (str, bytes)):
            som_overlay = build_som_bounding_boxes(
                raw_entities,
                viewport_width_px=viewport_width_px,
                viewport_height_px=viewport_height_px,
                grid=active,
            )
            oob_box_events += int(som_overlay["out_of_bounds_count"])
            som_marks = som_overlay["som_marks"]
        else:
            som_marks = []

        step_body: Dict[str, Any] = {
            "schema_id": step_schema_id,
            "step_index": idx,
            "tick": tick,
            "virtual_time_ms": virtual_time_ms,
            "frame_dt_ms": frame_dt_ms,
            "state_hash": state_hash,
            "action": str(frame.get("action") or "noop"),
            "selected_som_mark_id": frame.get("selected_som_mark_id"),
            "som_marks": som_marks,
            "prev_step_sha256": prev_step_sha,
        }
        step_sha = jcs_sha256(step_body, grid=active)[:hex_len]
        sealed_steps.append({**step_body, "step_sha256": step_sha})
        prev_step_sha = step_sha

    excess_stall = max(0, max_stall_streak - max_stall_before_pen)
    total_penalty = (
        float(jitter_events) * pen_jitter
        + float(oob_box_events) * pen_oob
        + float(excess_stall) * pen_stall
        + float(non_monotonic_ticks) * pen_non_mono
    )
    stability_confidence = round(_clamp(scale_max - total_penalty, 0.0, scale_max), round_digits)
    margin = round(stability_confidence - usable_floor, round_digits)
    meets_floor = (len(sealed_steps) > 0) and (non_monotonic_ticks == 0) and (stability_confidence >= usable_floor)
    routing_band = "usable_primary" if meets_floor else "retained_low_confidence_manifold"

    body: Dict[str, Any] = {
        "schema_id": receipt_schema_id,
        "grid_schema_id": active.schema_id,
        "mode_id": str(mode_id),
        "seed": resolved_seed,
        "tick_rate_hz": hz,
        "expected_dt_ms": round(expected_dt_ms, round_digits),
        "frame_count": len(sealed_steps),
        "jitter_events": jitter_events,
        "out_of_bounds_bbox_events": oob_box_events,
        "non_monotonic_tick_events": non_monotonic_ticks,
        "max_stall_streak": max_stall_streak,
        "frame_stability_confidence_0_100": stability_confidence,
        "usable_confidence_floor_0_100": usable_floor,
        "confidence_margin_vs_floor": margin,
        "meets_usable_confidence_floor": meets_floor,
        "routing_band": routing_band,
        "tape_head_sha256": prev_step_sha,
        "steps": sealed_steps,
    }
    tape_digest = jcs_sha256(body, grid=active)[:hex_len]
    bundle = {**body, "tape_digest_sha256": tape_digest}

    if output_path is not None:
        indent = active.get_int("json_indent_spaces")
        out_file = Path(output_path)
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_text(json.dumps(bundle, indent=indent) + "\n", encoding="utf-8")

    return bundle


def verify_virtual_clock_action_tape(
    tape_bundle: Mapping[str, Any],
    *,
    grid: Optional[NodeGrid] = None,
) -> Dict[str, Any]:
    """Verify both the per-step RFC 8785 JCS hash chain and the bundle-level tape_digest_sha256."""
    active = load_som_action_tape_grid() if grid is None else grid
    fill_char = active.get_str("tape_genesis_fill_char")
    hex_len = active.get_int("sha256_hex_length")

    bundle_ok = verify_jcs_digest(tape_bundle, hash_field="tape_digest_sha256", grid=active)
    steps = tape_bundle.get("steps")
    errors: List[Dict[str, Any]] = []
    if not bundle_ok:
        errors.append({"scope": "bundle", "reason": "tape_digest_sha256_mismatch"})

    expected_prev = fill_char * hex_len
    step_count = 0
    if isinstance(steps, Sequence) and not isinstance(steps, (str, bytes)):
        step_count = len(steps)
        for idx, step in enumerate(steps):
            if not isinstance(step, Mapping):
                errors.append({"step_index": idx, "reason": "non_mapping_step"})
                continue
            actual_prev = str(step.get("prev_step_sha256") or "")
            if not hmac.compare_digest(actual_prev, expected_prev):
                errors.append({"step_index": idx, "reason": "prev_step_sha256_mismatch"})
            actual_sha = str(step.get("step_sha256") or "")
            body = {k: v for k, v in step.items() if k != "step_sha256"}
            computed = jcs_sha256(body, grid=active)[:hex_len]
            if not actual_sha or not hmac.compare_digest(actual_sha, computed):
                errors.append({"step_index": idx, "reason": "step_sha256_mismatch"})
            expected_prev = actual_sha if actual_sha else computed
    else:
        errors.append({"scope": "steps", "reason": "missing_steps_sequence"})

    return {
        "valid": len(errors) == 0,
        "bundle_digest_valid": bundle_ok,
        "step_count": step_count,
        "tape_digest_sha256": tape_bundle.get("tape_digest_sha256"),
        "errors": errors,
    }
