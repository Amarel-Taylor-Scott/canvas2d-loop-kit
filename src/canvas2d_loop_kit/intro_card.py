"""Seeded deterministic single-file HTML5 Canvas2D looping intro card generator."""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from .grid_runtime import GridValidationError, NodeGrid

HEX_COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
EXPORT_PREFIX_RE = re.compile(r"(?m)^export\s+")


def resolve_intro_card_grid_path() -> Path:
    """Resolve config/intro_card_grid.json via env override or package root."""
    env_override = os.environ.get("CANVAS2D_INTRO_GRID_PATH", "")
    if env_override:
        candidate = Path(env_override).expanduser().resolve()
        if candidate.is_file():
            return candidate
        raise FileNotFoundError(f"CANVAS2D_INTRO_GRID_PATH does not exist: {candidate}")
    pkg_candidate = Path(__file__).resolve().parent / "config" / "intro_card_grid.json"
    if pkg_candidate.is_file():
        return pkg_candidate
    repo_candidate = Path(__file__).resolve().parent.parent.parent / "config" / "intro_card_grid.json"
    if repo_candidate.is_file():
        return repo_candidate
    raise FileNotFoundError(f"Default intro card grid not found: {repo_candidate}")


def _load_raw_grid_doc(path: Path) -> Dict[str, Any]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise GridValidationError("Intro card grid JSON must be an object")
    return raw


def load_intro_card_grid(grid_path: Optional[str | Path] = None) -> NodeGrid:
    """Load and validate the intro card NodeGrid."""
    target = Path(grid_path).resolve() if grid_path else resolve_intro_card_grid_path()
    return NodeGrid.from_file(target)


def list_intro_palettes(grid_path: Optional[str | Path] = None) -> List[str]:
    """Return sorted named palette identifiers declared in intro_card_grid.json."""
    target = Path(grid_path).resolve() if grid_path else resolve_intro_card_grid_path()
    raw = _load_raw_grid_doc(target)
    palettes = raw.get("palettes", {})
    if not isinstance(palettes, dict):
        raise GridValidationError("Intro card palettes section must be an object")
    return sorted(str(name) for name in palettes.keys())


def _normalize_palette(
    raw_grid: Mapping[str, Any],
    palette_id: str,
    palette_overrides: Optional[Mapping[str, str]] = None,
) -> Dict[str, str]:
    palettes = raw_grid.get("palettes", {})
    if not isinstance(palettes, dict) or palette_id not in palettes:
        available = ", ".join(sorted(str(k) for k in palettes.keys())) if isinstance(palettes, dict) else ""
        raise ValueError(f"Unknown palette '{palette_id}'. Available: {available}")
    base = dict(palettes[palette_id])
    if palette_overrides:
        for key, value in palette_overrides.items():
            if key not in base:
                allowed = ", ".join(sorted(base.keys()))
                raise ValueError(f"Unknown palette key '{key}'. Allowed: {allowed}")
            color_str = str(value).strip()
            if not HEX_COLOR_RE.fullmatch(color_str):
                raise ValueError(f"Invalid hex color for palette key '{key}': {color_str!r}")
            base[key] = color_str
    resolved: Dict[str, str] = {}
    for key, value in base.items():
        color_str = str(value).strip()
        if not HEX_COLOR_RE.fullmatch(color_str):
            raise ValueError(f"Invalid hex color in palette '{palette_id}' key '{key}': {color_str!r}")
        resolved[str(key)] = color_str
    return resolved


def _escape_script_json(payload: Mapping[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return (
        raw.replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def _load_inline_prng_source() -> str:
    prng_path = Path(__file__).resolve().parent / "templates" / "core" / "prng.js"
    source = prng_path.read_text(encoding="utf-8")
    return EXPORT_PREFIX_RE.sub("", source).strip()


def _load_intro_card_template() -> str:
    tpl_path = Path(__file__).resolve().parent / "templates" / "intro_card.html"
    return tpl_path.read_text(encoding="utf-8")


def _clean_text(value: Optional[str], fallback: str, max_chars: int) -> str:
    candidate = fallback if value is None else str(value)
    collapsed = " ".join(candidate.split())
    return collapsed[:max_chars] if collapsed else fallback[:max_chars]


def build_intro_card_spec(
    *,
    title: Optional[str] = None,
    subtitle: Optional[str] = None,
    palette_id: Optional[str] = None,
    palette_overrides: Optional[Mapping[str, str]] = None,
    fps: Optional[int] = None,
    duration_s: Optional[float] = None,
    width_px: Optional[int] = None,
    height_px: Optional[int] = None,
    seed: Optional[int] = None,
    particle_count: Optional[int] = None,
    ring_count: Optional[int] = None,
    bar_count: Optional[int] = None,
    regime: Optional[str] = None,
    grid_path: Optional[str | Path] = None,
) -> Dict[str, Any]:
    """Build a deterministic, grid-clamped intro card manifest labeled draft_only."""
    resolved_path = Path(grid_path).resolve() if grid_path else resolve_intro_card_grid_path()
    raw_doc = _load_raw_grid_doc(resolved_path)
    base_grid = NodeGrid(raw_doc)
    active_grid = base_grid.select_regime(regime) if regime else base_grid

    overrides: Dict[str, Any] = {}
    if seed is not None:
        overrides["default_seed"] = active_grid.clamp_int("default_seed", int(seed))
    if fps is not None:
        overrides["card_fps"] = active_grid.clamp_int("card_fps", int(fps))
    if duration_s is not None:
        overrides["card_duration_s"] = active_grid.clamp_float("card_duration_s", float(duration_s))
    if width_px is not None:
        overrides["card_width_px"] = active_grid.clamp_int("card_width_px", int(width_px))
    if height_px is not None:
        overrides["card_height_px"] = active_grid.clamp_int("card_height_px", int(height_px))
    if particle_count is not None:
        overrides["card_particle_count"] = active_grid.clamp_int("card_particle_count", int(particle_count))
    if ring_count is not None:
        overrides["card_ring_count"] = active_grid.clamp_int("card_ring_count", int(ring_count))
    if bar_count is not None:
        overrides["card_bar_count"] = active_grid.clamp_int("card_bar_count", int(bar_count))

    chosen_palette = palette_id if palette_id is not None else active_grid.get_str("card_palette_id")
    palette = _normalize_palette(raw_doc, chosen_palette, palette_overrides=palette_overrides)
    overrides["card_palette_id"] = chosen_palette

    final_grid = active_grid.with_overrides(overrides)
    defaults = raw_doc.get("defaults", {})
    if not isinstance(defaults, dict):
        raise GridValidationError("Intro card defaults section must be an object")

    safe_title = _clean_text(
        title,
        str(defaults.get("title", "Deterministic Motion Study")),
        final_grid.get_int("card_title_max_chars"),
    )
    safe_subtitle = _clean_text(
        subtitle,
        str(defaults.get("subtitle", "Zero-asset seeded HTML5 Canvas2D loop card")),
        final_grid.get_int("card_subtitle_max_chars"),
    )
    resolved_fps = final_grid.get_int("card_fps")
    resolved_duration = final_grid.get_float("card_duration_s")
    total_frames = max(1, int(round(resolved_duration * resolved_fps)))
    draft_status = final_grid.get_str("card_draft_label")

    spec: Dict[str, Any] = {
        "schema_id": "universal.intro_card_manifest.v1",
        "grid_schema_id": final_grid.schema_id,
        "grid_generation": final_grid.generation,
        "active_cell_id": final_grid.active_cell_id,
        "artifact_status": draft_status,
        "external_assets": [],
        "prng_algorithm": "mulberry32_fnv1a",
        "title": safe_title,
        "subtitle": safe_subtitle,
        "palette_id": chosen_palette,
        "palette": palette,
        "font_stack": str(defaults.get("font_stack", "sans-serif")),
        "mono_stack": str(defaults.get("mono_stack", "monospace")),
        "seed": final_grid.get_int("default_seed"),
        "width_px": final_grid.get_int("card_width_px"),
        "height_px": final_grid.get_int("card_height_px"),
        "fps": resolved_fps,
        "duration_s": resolved_duration,
        "total_frames": total_frames,
        "particle_count": final_grid.get_int("card_particle_count"),
        "ring_count": final_grid.get_int("card_ring_count"),
        "bar_count": final_grid.get_int("card_bar_count"),
        "link_max_distance_ratio": final_grid.get_float("card_link_max_distance_ratio"),
        "typography_scale": final_grid.get_float("card_typography_scale"),
        "orbit_radius_ratio": final_grid.get_float("card_orbit_radius_ratio"),
        "particle_min_radius_px": final_grid.get_float("card_particle_min_radius_px"),
        "particle_max_radius_px": final_grid.get_float("card_particle_max_radius_px"),
        "safe_margin_ratio": final_grid.get_float("card_safe_margin_ratio"),
        "intro_settle_ratio": final_grid.get_float("card_intro_settle_ratio"),
        "outro_fade_ratio": final_grid.get_float("card_outro_fade_ratio"),
        "loop_cycles_base": final_grid.get_int("card_loop_cycles_base"),
        "quantize_scale": final_grid.get_int("card_quantize_scale"),
        "max_dpr": final_grid.get_float("card_max_dpr"),
        "frame_dt_ms_cap": final_grid.get_int("card_frame_dt_ms_cap"),
    }
    prefix_chars = final_grid.get_int("card_hash_prefix_chars")
    canonical = json.dumps(spec, sort_keys=True, separators=(",", ":")).encode("utf-8")
    spec["spec_hash"] = hashlib.sha256(canonical).hexdigest()[:prefix_chars]
    return spec


def render_intro_card_html(spec: Mapping[str, Any]) -> str:
    """Render a self-contained single-file HTML5 Canvas2D document from a spec."""
    if spec.get("artifact_status") != "draft_only":
        raise ValueError("Intro card artifact_status must remain 'draft_only'")
    palette = spec.get("palette", {})
    if not isinstance(palette, Mapping):
        raise ValueError("Intro card spec palette must be a mapping")
    template = _load_intro_card_template()
    prng_source = _load_inline_prng_source()
    replacements = {
        "__PAGE_TITLE__": html.escape(str(spec["title"]), quote=True),
        "__DRAFT_STATUS__": html.escape(str(spec["artifact_status"]), quote=True),
        "__INITIAL_WIDTH__": str(int(spec["width_px"])),
        "__INITIAL_HEIGHT__": str(int(spec["height_px"])),
        "__BG_START__": html.escape(str(palette["background_start"]), quote=True),
        "__BG_END__": html.escape(str(palette["background_end"]), quote=True),
        "__SURFACE__": html.escape(str(palette["surface"]), quote=True),
        "__INK_PRIMARY__": html.escape(str(palette["ink_primary"]), quote=True),
        "__INK_MUTED__": html.escape(str(palette["ink_muted"]), quote=True),
        "__ACCENT_PRIMARY__": html.escape(str(palette["accent_primary"]), quote=True),
        "__BADGE_BG__": html.escape(str(palette["badge_bg"]), quote=True),
        "__BADGE_FG__": html.escape(str(palette["badge_fg"]), quote=True),
        "__GRID_LINE__": html.escape(str(palette["grid_line"]), quote=True),
        "__FONT_STACK__": html.escape(str(spec["font_stack"]), quote=True),
        "__MONO_STACK__": html.escape(str(spec["mono_stack"]), quote=True),
        "__CONFIG_JSON__": _escape_script_json(spec),
        "__PRNG_SOURCE__": prng_source,
    }
    rendered = template
    for token, value in replacements.items():
        rendered = rendered.replace(token, value)
    return rendered


def export_intro_card(
    output_path: str | Path,
    *,
    title: Optional[str] = None,
    subtitle: Optional[str] = None,
    palette_id: Optional[str] = None,
    palette_overrides: Optional[Mapping[str, str]] = None,
    fps: Optional[int] = None,
    duration_s: Optional[float] = None,
    width_px: Optional[int] = None,
    height_px: Optional[int] = None,
    seed: Optional[int] = None,
    particle_count: Optional[int] = None,
    ring_count: Optional[int] = None,
    bar_count: Optional[int] = None,
    regime: Optional[str] = None,
    grid_path: Optional[str | Path] = None,
    manifest_out: Optional[str | Path] = None,
) -> Dict[str, Any]:
    """Generate and write a self-contained single-file Canvas2D intro card HTML artifact."""
    spec = build_intro_card_spec(
        title=title,
        subtitle=subtitle,
        palette_id=palette_id,
        palette_overrides=palette_overrides,
        fps=fps,
        duration_s=duration_s,
        width_px=width_px,
        height_px=height_px,
        seed=seed,
        particle_count=particle_count,
        ring_count=ring_count,
        bar_count=bar_count,
        regime=regime,
        grid_path=grid_path,
    )
    html_text = render_intro_card_html(spec)
    html_bytes = html_text.encode("utf-8")
    target = Path(output_path).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(html_bytes)

    intro_grid = load_intro_card_grid(grid_path)
    indent = intro_grid.get_int("json_indent_spaces")
    prefix_chars = intro_grid.get_int("card_hash_prefix_chars")
    html_sha256 = hashlib.sha256(html_bytes).hexdigest()

    receipt: Dict[str, Any] = {
        "schema_id": "universal.intro_card_export_receipt.v1",
        "artifact_status": spec["artifact_status"],
        "output_path": str(target),
        "byte_length": len(html_bytes),
        "html_sha256": html_sha256[:prefix_chars],
        "spec_hash": spec["spec_hash"],
        "seed": spec["seed"],
        "palette_id": spec["palette_id"],
        "width_px": spec["width_px"],
        "height_px": spec["height_px"],
        "fps": spec["fps"],
        "duration_s": spec["duration_s"],
        "total_frames": spec["total_frames"],
        "external_assets": [],
    }
    if manifest_out is not None:
        manifest_path = Path(manifest_out).resolve()
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_payload = {"spec": spec, "receipt": receipt}
        spacing = indent if indent > 0 else None
        manifest_path.write_text(json.dumps(manifest_payload, indent=spacing) + "\n", encoding="utf-8")
        receipt["manifest_path"] = str(manifest_path)

    return receipt
