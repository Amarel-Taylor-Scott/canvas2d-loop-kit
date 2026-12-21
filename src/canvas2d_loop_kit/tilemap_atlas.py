"""Tiled-compatible deterministic procedural tilemap JSON exporter and sprite-atlas UV manifest builder."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from .grid_runtime import GridValidationError, NodeGrid


def resolve_tilemap_atlas_grid_path() -> Path:
    """Resolve config/tilemap_atlas_grid.json via env override or package root."""
    env_override = os.environ.get("CANVAS2D_TILEMAP_GRID_PATH", "")
    if env_override:
        candidate = Path(env_override).expanduser().resolve()
        if candidate.is_file():
            return candidate
        raise FileNotFoundError(f"CANVAS2D_TILEMAP_GRID_PATH does not exist: {candidate}")
    pkg_candidate = Path(__file__).resolve().parent / "config" / "tilemap_atlas_grid.json"
    if pkg_candidate.is_file():
        return pkg_candidate
    repo_candidate = Path(__file__).resolve().parent.parent.parent / "config" / "tilemap_atlas_grid.json"
    if repo_candidate.is_file():
        return repo_candidate
    raise FileNotFoundError(f"Default tilemap atlas grid not found: {repo_candidate}")


def _load_raw_doc(path: Path) -> Dict[str, Any]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise GridValidationError("Tilemap atlas grid JSON must be an object")
    return raw


def load_tilemap_atlas_grid(grid_path: Optional[str | Path] = None) -> NodeGrid:
    """Load and validate the tilemap/atlas NodeGrid."""
    target = Path(grid_path).resolve() if grid_path else resolve_tilemap_atlas_grid_path()
    return NodeGrid.from_file(target)


def _lcg_step(state: int, multiplier: int, modulus: int) -> int:
    nxt = (state * multiplier) % modulus
    return 1 if nxt <= 0 else nxt


def build_sprite_atlas_manifest(
    *,
    tile_size_px: Optional[int] = None,
    columns: Optional[int] = None,
    rows: Optional[int] = None,
    padding_px: Optional[int] = None,
    margin_px: Optional[int] = None,
    image_name: Optional[str] = None,
    frames: Optional[Sequence[Mapping[str, Any]]] = None,
    regime: Optional[str] = None,
    grid_path: Optional[str | Path] = None,
) -> Dict[str, Any]:
    """Build a deterministic sprite-atlas pixel and normalized UV manifest."""
    target = Path(grid_path).resolve() if grid_path else resolve_tilemap_atlas_grid_path()
    grid = NodeGrid.from_file(target)
    if regime:
        grid = grid.select_regime(regime)
    meta = _load_raw_doc(target).get("export_metadata", {})

    tile_px = grid.clamp_int("tile_size_px", tile_size_px) if tile_size_px is not None else grid.get_int("tile_size_px")
    cols = grid.clamp_int("atlas_columns", columns) if columns is not None else grid.get_int("atlas_columns")
    row_count = grid.clamp_int("atlas_rows", rows) if rows is not None else grid.get_int("atlas_rows")
    pad = grid.clamp_int("atlas_padding_px", padding_px) if padding_px is not None else grid.get_int("atlas_padding_px")
    margin = grid.clamp_int("atlas_margin_px", margin_px) if margin_px is not None else grid.get_int("atlas_margin_px")
    decimals = grid.get_int("uv_round_decimals")
    hash_chars = grid.get_int("hash_prefix_chars")
    two = grid.get_int("two_scalar")

    atlas_w = (margin * two) + (cols * tile_px) + (max(0, cols - 1) * pad)
    atlas_h = (margin * two) + (row_count * tile_px) + (max(0, row_count - 1) * pad)

    frame_defs = list(frames) if frames is not None else list(meta.get("default_sprites", []))
    resolved_frames: Dict[str, Dict[str, Any]] = {}
    used_cells: set[Tuple[int, int]] = set()

    for entry in frame_defs:
        name = str(entry["name"]).strip()
        col = int(entry["col"])
        row = int(entry["row"])
        tag = str(entry.get("tag", "sprite"))
        if not name:
            raise ValueError("Sprite frame name must be non-empty")
        if col < 0 or col >= cols or row < 0 or row >= row_count:
            raise ValueError(f"Sprite '{name}' cell ({col}, {row}) exceeds atlas grid ({cols}x{row_count})")
        cell_key = (col, row)
        if cell_key in used_cells:
            raise ValueError(f"Duplicate atlas cell ({col}, {row}) for sprite '{name}'")
        used_cells.add(cell_key)

        px_x = margin + col * (tile_px + pad)
        px_y = margin + row * (tile_px + pad)
        u0 = round(float(px_x) / float(atlas_w), decimals)
        v0 = round(float(px_y) / float(atlas_h), decimals)
        u1 = round(float(px_x + tile_px) / float(atlas_w), decimals)
        v1 = round(float(px_y + tile_px) / float(atlas_h), decimals)
        gid = (row * cols) + col + 1

        resolved_frames[name] = {
            "gid": gid,
            "col": col,
            "row": row,
            "tag": tag,
            "rect": {"x": px_x, "y": px_y, "w": tile_px, "h": tile_px},
            "uv": {"u0": u0, "v0": v0, "u1": u1, "v1": v1},
        }

    manifest: Dict[str, Any] = {
        "schema_id": "universal.sprite_atlas_uv_manifest.v1",
        "image": str(image_name or meta.get("atlas_image_name", "procedural_core_atlas.png")),
        "tileset_name": str(meta.get("tileset_name", "procedural_core_atlas")),
        "atlas_width_px": atlas_w,
        "atlas_height_px": atlas_h,
        "tile_size_px": tile_px,
        "columns": cols,
        "rows": row_count,
        "tile_count": cols * row_count,
        "padding_px": pad,
        "margin_px": margin,
        "frame_count": len(resolved_frames),
        "frames": resolved_frames,
    }
    canonical = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")
    manifest["manifest_hash"] = hashlib.sha256(canonical).hexdigest()[:hash_chars]
    return manifest


def validate_sprite_atlas_manifest(manifest: Mapping[str, Any]) -> Dict[str, Any]:
    """Validate sprite-atlas dimensions, pixel rectangles, and normalized UV invariants."""
    errors: List[str] = []
    atlas_w = int(manifest.get("atlas_width_px", 0))
    atlas_h = int(manifest.get("atlas_height_px", 0))
    if atlas_w <= 0 or atlas_h <= 0:
        errors.append("non_positive_atlas_dimensions")

    frames = manifest.get("frames")
    if not isinstance(frames, Mapping) or not frames:
        errors.append("missing_frames")
        frame_count = 0
    else:
        frame_count = len(frames)
        for name, item in frames.items():
            rect = item.get("rect", {})
            uv = item.get("uv", {})
            rx = int(rect.get("x", -1))
            ry = int(rect.get("y", -1))
            rw = int(rect.get("w", 0))
            rh = int(rect.get("h", 0))
            if rx < 0 or ry < 0 or rw <= 0 or rh <= 0 or (rx + rw) > atlas_w or (ry + rh) > atlas_h:
                errors.append(f"frame_rect_out_of_bounds:{name}")
            u0 = float(uv.get("u0", -1.0))
            v0 = float(uv.get("v0", -1.0))
            u1 = float(uv.get("u1", -1.0))
            v1 = float(uv.get("v1", -1.0))
            if not (0.0 <= u0 < u1 <= 1.0 and 0.0 <= v0 < v1 <= 1.0):
                errors.append(f"frame_uv_out_of_range:{name}")

    return {
        "valid": not errors,
        "errors": errors,
        "frame_count": frame_count,
        "atlas_width_px": atlas_w,
        "atlas_height_px": atlas_h,
    }


def export_sprite_atlas_manifest(
    output_path: str | Path,
    *,
    tile_size_px: Optional[int] = None,
    columns: Optional[int] = None,
    rows: Optional[int] = None,
    padding_px: Optional[int] = None,
    margin_px: Optional[int] = None,
    image_name: Optional[str] = None,
    frames: Optional[Sequence[Mapping[str, Any]]] = None,
    regime: Optional[str] = None,
    grid_path: Optional[str | Path] = None,
) -> Dict[str, Any]:
    """Build, validate, and write a sprite-atlas UV manifest JSON file."""
    grid = load_tilemap_atlas_grid(grid_path)
    indent = grid.get_int("json_indent_spaces")
    manifest = build_sprite_atlas_manifest(
        tile_size_px=tile_size_px,
        columns=columns,
        rows=rows,
        padding_px=padding_px,
        margin_px=margin_px,
        image_name=image_name,
        frames=frames,
        regime=regime,
        grid_path=grid_path,
    )
    check = validate_sprite_atlas_manifest(manifest)
    if not check["valid"]:
        raise ValueError(f"Sprite atlas validation failed: {check['errors']}")
    dest = Path(output_path).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(manifest, indent=indent if indent > 0 else None, sort_keys=True) + "\n"
    dest.write_text(raw, encoding="utf-8")
    return {
        "output_path": str(dest),
        "schema_id": "universal.sprite_atlas_export_receipt.v1",
        "manifest_hash": manifest["manifest_hash"],
        "sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        "validation": check,
    }


def build_tiled_tilemap(
    *,
    seed: Optional[int] = None,
    width_tiles: Optional[int] = None,
    height_tiles: Optional[int] = None,
    tile_size_px: Optional[int] = None,
    wall_density_permille: Optional[int] = None,
    hazard_count: Optional[int] = None,
    collectible_count: Optional[int] = None,
    regime: Optional[str] = None,
    grid_path: Optional[str | Path] = None,
) -> Dict[str, Any]:
    """Build a Tiled 1.10 orthogonal deterministic procedural tilemap JSON document."""
    target = Path(grid_path).resolve() if grid_path else resolve_tilemap_atlas_grid_path()
    grid = NodeGrid.from_file(target)
    if regime:
        grid = grid.select_regime(regime)
    meta = _load_raw_doc(target).get("export_metadata", {})

    use_seed = grid.clamp_int("default_seed", seed) if seed is not None else grid.get_int("default_seed")
    width = grid.clamp_int("map_width_tiles", width_tiles) if width_tiles is not None else grid.get_int("map_width_tiles")
    height = grid.clamp_int("map_height_tiles", height_tiles) if height_tiles is not None else grid.get_int("map_height_tiles")
    tile_px = grid.clamp_int("tile_size_px", tile_size_px) if tile_size_px is not None else grid.get_int("tile_size_px")
    density = (
        grid.clamp_int("wall_density_permille", wall_density_permille)
        if wall_density_permille is not None
        else grid.get_int("wall_density_permille")
    )
    hazards_req = grid.clamp_int("hazard_count", hazard_count) if hazard_count is not None else grid.get_int("hazard_count")
    collect_req = (
        grid.clamp_int("collectible_count", collectible_count)
        if collectible_count is not None
        else grid.get_int("collectible_count")
    )

    modulus = grid.get_int("lcg_modulus")
    multiplier = grid.get_int("lcg_multiplier")
    permille_den = grid.get_int("permille_denominator")
    gid_floor = grid.get_int("tile_gid_floor")
    gid_wall = grid.get_int("tile_gid_wall")
    gid_accent = grid.get_int("tile_gid_accent")
    gid_goal = grid.get_int("tile_gid_goal")
    border = grid.get_int("border_thickness_tiles")
    inset = grid.get_int("spawn_inset_tiles")
    accent_mod = grid.get_int("accent_modulo")
    hash_chars = grid.get_int("hash_prefix_chars")

    spawn_cell = (min(inset, width - 1 - border), min(inset, height - 1 - border))
    goal_cell = (max(border, width - 1 - inset), max(border, height - 1 - inset))

    # Reserve a guaranteed L-shaped corridor between spawn and goal so maps remain traversable.
    corridor_cells: set[Tuple[int, int]] = set()
    cx, cy = spawn_cell
    gx, gy = goal_cell
    x_step = 1 if gx >= cx else -1
    for x in range(cx, gx + x_step, x_step):
        corridor_cells.add((x, cy))
    y_step = 1 if gy >= cy else -1
    for y in range(cy, gy + y_step, y_step):
        corridor_cells.add((gx, y))

    rng = use_seed % modulus
    if rng <= 0:
        rng = 1

    tile_data: List[int] = []
    open_cells: List[Tuple[int, int]] = []

    for y in range(height):
        for x in range(width):
            is_border = x < border or y < border or x >= (width - border) or y >= (height - border)
            if is_border:
                tile_data.append(gid_wall)
                continue
            if (x, y) == goal_cell:
                tile_data.append(gid_goal)
                continue
            if (x, y) in corridor_cells:
                tile_data.append(gid_floor)
                if (x, y) != spawn_cell:
                    open_cells.append((x, y))
                continue
            rng = _lcg_step(rng, multiplier, modulus)
            roll = rng % permille_den
            if roll < density:
                tile_data.append(gid_wall)
            else:
                gid = gid_accent if ((x + y) % accent_mod == 0) else gid_floor
                tile_data.append(gid)
                open_cells.append((x, y))

    # Deterministic Fisher-Yates shuffle on open cells for entity placement.
    pool = list(open_cells)
    for idx in range(len(pool) - 1, 0, -1):
        rng = _lcg_step(rng, multiplier, modulus)
        swap_idx = rng % (idx + 1)
        pool[idx], pool[swap_idx] = pool[swap_idx], pool[idx]

    objects: List[Dict[str, Any]] = []
    next_obj_id = 1

    def _add_obj(name: str, obj_type: str, gx_tile: int, gy_tile: int) -> None:
        nonlocal next_obj_id
        objects.append(
            {
                "id": next_obj_id,
                "name": name,
                "type": obj_type,
                "x": gx_tile * tile_px,
                "y": gy_tile * tile_px,
                "width": tile_px,
                "height": tile_px,
                "rotation": 0,
                "visible": True,
                "properties": [
                    {"name": "grid_x", "type": "int", "value": gx_tile},
                    {"name": "grid_y", "type": "int", "value": gy_tile},
                ],
            }
        )
        next_obj_id += 1

    _add_obj("actor_spawn", "spawn", spawn_cell[0], spawn_cell[1])
    _add_obj("extraction_goal", "goal", goal_cell[0], goal_cell[1])

    cursor = 0
    for c_idx in range(min(collect_req, max(0, len(pool) - cursor))):
        tx, ty = pool[cursor]
        cursor += 1
        _add_obj(f"node_pickup_{c_idx}", "collectible", tx, ty)

    for h_idx in range(min(hazards_req, max(0, len(pool) - cursor))):
        tx, ty = pool[cursor]
        cursor += 1
        _add_obj(f"hazard_unit_{h_idx}", "hazard", tx, ty)

    atlas = build_sprite_atlas_manifest(tile_size_px=tile_px, regime=regime, grid_path=target)

    tileset_entry = {
        "columns": atlas["columns"],
        "firstgid": 1,
        "image": atlas["image"],
        "imageheight": atlas["atlas_height_px"],
        "imagewidth": atlas["atlas_width_px"],
        "margin": atlas["margin_px"],
        "name": atlas["tileset_name"],
        "spacing": atlas["padding_px"],
        "tilecount": atlas["tile_count"],
        "tileheight": tile_px,
        "tilewidth": tile_px,
    }

    tilemap: Dict[str, Any] = {
        "compressionlevel": grid.get_int("tiled_compression_level"),
        "height": height,
        "infinite": False,
        "layers": [
            {
                "data": tile_data,
                "height": height,
                "id": 1,
                "name": "ground_and_walls",
                "opacity": 1,
                "type": "tilelayer",
                "visible": True,
                "width": width,
                "x": 0,
                "y": 0,
            },
            {
                "draworder": "topdown",
                "id": 1 + 1,
                "name": "entities",
                "objects": objects,
                "opacity": 1,
                "type": "objectgroup",
                "visible": True,
                "x": 0,
                "y": 0,
            },
        ],
        "nextlayerid": grid.get_int("tiled_next_layer_id"),
        "nextobjectid": next_obj_id,
        "orientation": str(meta.get("orientation", "orthogonal")),
        "renderorder": str(meta.get("renderorder", "right-down")),
        "tiledversion": str(meta.get("tiled_version", "1.10.2")),
        "tileheight": tile_px,
        "tilesets": [tileset_entry],
        "tilewidth": tile_px,
        "type": "map",
        "version": str(meta.get("map_format_version", "1.10")),
        "width": width,
    }
    canonical = json.dumps(tilemap, sort_keys=True, separators=(",", ":")).encode("utf-8")
    map_hash = hashlib.sha256(canonical).hexdigest()[:hash_chars]
    tilemap["properties"] = [
        {"name": "schema_id", "type": "string", "value": "universal.tiled_tilemap.v1"},
        {"name": "seed", "type": "int", "value": use_seed},
        {"name": "map_hash", "type": "string", "value": map_hash},
        {"name": "atlas_manifest_hash", "type": "string", "value": atlas["manifest_hash"]},
    ]
    return tilemap


def validate_tiled_tilemap(tilemap: Mapping[str, Any]) -> Dict[str, Any]:
    """Validate Tiled JSON map schema, tile layer dimensions, GID range, and object bounds."""
    errors: List[str] = []
    if tilemap.get("type") != "map":
        errors.append("invalid_map_type")
    if tilemap.get("orientation") != "orthogonal":
        errors.append("unsupported_orientation")

    width = int(tilemap.get("width", 0))
    height = int(tilemap.get("height", 0))
    tile_w = int(tilemap.get("tilewidth", 0))
    tile_h = int(tilemap.get("tileheight", 0))
    if width <= 0 or height <= 0 or tile_w <= 0 or tile_h <= 0:
        errors.append("non_positive_map_dimensions")

    tilesets = tilemap.get("tilesets") or []
    max_gid = 0
    if not tilesets:
        errors.append("missing_tilesets")
    else:
        for ts in tilesets:
            firstgid = int(ts.get("firstgid", 1))
            count = int(ts.get("tilecount", 0))
            end_gid = firstgid + count - 1
            if end_gid > max_gid:
                max_gid = end_gid

    tile_count_checked = 0
    object_count_checked = 0
    seen_obj_ids: set[int] = set()
    max_px_x = width * tile_w
    max_px_y = height * tile_h

    for layer in tilemap.get("layers") or []:
        ltype = layer.get("type")
        if ltype == "tilelayer":
            data = layer.get("data") or []
            if len(data) != width * height:
                errors.append(f"tilelayer_length_mismatch:{layer.get('name')}")
            for gid in data:
                if not isinstance(gid, int) or gid < 0 or gid > max_gid:
                    errors.append(f"tile_gid_out_of_range:{gid}")
                    break
            tile_count_checked += len(data)
        elif ltype == "objectgroup":
            for obj in layer.get("objects") or []:
                oid = int(obj.get("id", 0))
                if oid <= 0 or oid in seen_obj_ids:
                    errors.append(f"invalid_or_duplicate_object_id:{oid}")
                seen_obj_ids.add(oid)
                ox = int(obj.get("x", -1))
                oy = int(obj.get("y", -1))
                ow = int(obj.get("width", 0))
                oh = int(obj.get("height", 0))
                if ox < 0 or oy < 0 or (ox + ow) > max_px_x or (oy + oh) > max_px_y:
                    errors.append(f"object_out_of_bounds:{obj.get('name')}")
                object_count_checked += 1

    return {
        "valid": not errors,
        "errors": errors,
        "tile_count": tile_count_checked,
        "object_count": object_count_checked,
    }


def export_tiled_tilemap(
    output_path: str | Path,
    *,
    seed: Optional[int] = None,
    width_tiles: Optional[int] = None,
    height_tiles: Optional[int] = None,
    tile_size_px: Optional[int] = None,
    wall_density_permille: Optional[int] = None,
    hazard_count: Optional[int] = None,
    collectible_count: Optional[int] = None,
    regime: Optional[str] = None,
    grid_path: Optional[str | Path] = None,
    atlas_out: Optional[str | Path] = None,
) -> Dict[str, Any]:
    """Build, validate, and write a Tiled-compatible JSON map and optional sprite-atlas UV manifest."""
    grid = load_tilemap_atlas_grid(grid_path)
    indent = grid.get_int("json_indent_spaces")
    tilemap = build_tiled_tilemap(
        seed=seed,
        width_tiles=width_tiles,
        height_tiles=height_tiles,
        tile_size_px=tile_size_px,
        wall_density_permille=wall_density_permille,
        hazard_count=hazard_count,
        collectible_count=collectible_count,
        regime=regime,
        grid_path=grid_path,
    )
    check = validate_tiled_tilemap(tilemap)
    if not check["valid"]:
        raise ValueError(f"Tiled tilemap validation failed: {check['errors']}")
    dest = Path(output_path).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(tilemap, indent=indent if indent > 0 else None, sort_keys=True) + "\n"
    dest.write_text(raw, encoding="utf-8")

    prop_map = {p["name"]: p["value"] for p in tilemap.get("properties", [])}
    receipt: Dict[str, Any] = {
        "output_path": str(dest),
        "schema_id": "universal.tiled_tilemap_export_receipt.v1",
        "map_hash": str(prop_map.get("map_hash", "")),
        "seed": int(prop_map.get("seed", 0)),
        "sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        "validation": check,
    }
    if atlas_out:
        atlas_receipt = export_sprite_atlas_manifest(
            atlas_out,
            tile_size_px=tilemap["tilewidth"],
            regime=regime,
            grid_path=grid_path,
        )
        receipt["atlas_receipt"] = atlas_receipt
    return receipt
