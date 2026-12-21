"""Tests for Tiled-compatible deterministic tilemap exporter and sprite-atlas UV manifest builder."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from canvas2d_loop_kit import (
    build_sprite_atlas_manifest,
    build_tiled_tilemap,
    export_sprite_atlas_manifest,
    export_tiled_tilemap,
    load_tilemap_atlas_grid,
    main,
    validate_sprite_atlas_manifest,
    validate_tiled_tilemap,
)


def test_sprite_atlas_manifest_pixel_and_uv_invariants() -> None:
    grid = load_tilemap_atlas_grid()
    assert grid.schema_id == "universal.tilemap_atlas_grid.v1"

    atlas = build_sprite_atlas_manifest(tile_size_px=32, columns=4, rows=4, padding_px=2, margin_px=2)
    check = validate_sprite_atlas_manifest(atlas)
    assert check["valid"] is True
    assert check["errors"] == []
    # width = 2*2 + 4*32 + 3*2 = 138
    assert atlas["atlas_width_px"] == 138
    assert atlas["atlas_height_px"] == 138
    assert atlas["frame_count"] == 8

    floor = atlas["frames"]["floor_base"]
    assert floor["rect"] == {"x": 2, "y": 2, "w": 32, "h": 32}
    assert 0.0 < floor["uv"]["u0"] < floor["uv"]["u1"] < 1.0
    assert 0.0 < floor["uv"]["v0"] < floor["uv"]["v1"] < 1.0

    # Duplicate cell detection
    with pytest.raises(ValueError, match="Duplicate atlas cell"):
        build_sprite_atlas_manifest(
            frames=[
                {"name": "a", "col": 0, "row": 0},
                {"name": "b", "col": 0, "row": 0},
            ]
        )

    # Tamper detection
    bad = copy.deepcopy(atlas)
    bad["frames"]["floor_base"]["rect"]["x"] = 999
    bad["frames"]["floor_base"]["uv"]["u1"] = 1.5
    bad_check = validate_sprite_atlas_manifest(bad)
    assert bad_check["valid"] is False
    assert "frame_rect_out_of_bounds:floor_base" in bad_check["errors"]
    assert "frame_uv_out_of_range:floor_base" in bad_check["errors"]


def test_tiled_tilemap_determinism_corridor_and_validation() -> None:
    map_a = build_tiled_tilemap(seed=2026, width_tiles=20, height_tiles=14, tile_size_px=32)
    map_b = build_tiled_tilemap(seed=2026, width_tiles=20, height_tiles=14, tile_size_px=32)
    map_c = build_tiled_tilemap(seed=2027, width_tiles=20, height_tiles=14, tile_size_px=32)

    assert map_a == map_b
    props_a = {p["name"]: p["value"] for p in map_a["properties"]}
    props_c = {p["name"]: p["value"] for p in map_c["properties"]}
    assert props_a["map_hash"] != props_c["map_hash"]

    check = validate_tiled_tilemap(map_a)
    assert check["valid"] is True
    assert check["tile_count"] == 20 * 14
    assert check["object_count"] >= 2

    tile_layer = map_a["layers"][0]
    obj_layer = map_a["layers"][1]
    assert tile_layer["type"] == "tilelayer"
    assert obj_layer["type"] == "objectgroup"

    # Border tiles must be wall GID (2) and spawn tile must be floor GID (1)
    assert tile_layer["data"][0] == 2
    assert tile_layer["data"][2 * 20 + 2] == 1

    # Tamper detection catches invalid dimensions / out-of-range GID / out-of-bounds object
    tampered = copy.deepcopy(map_a)
    tampered["layers"][0]["data"][0] = 999
    tampered["layers"][1]["objects"][0]["x"] = 99999
    bad = validate_tiled_tilemap(tampered)
    assert bad["valid"] is False
    assert any("tile_gid_out_of_range" in e for e in bad["errors"])
    assert any("object_out_of_bounds" in e for e in bad["errors"])


def test_export_files_and_cli_subcommands(tmp_path: Path, capsys) -> None:
    map_path = tmp_path / "arena.tmj"
    atlas_path = tmp_path / "atlas.json"

    receipt = export_tiled_tilemap(map_path, seed=4242, regime="regime_compact_room", atlas_out=atlas_path)
    assert map_path.is_file()
    assert atlas_path.is_file()
    assert receipt["validation"]["valid"] is True
    assert receipt["atlas_receipt"]["validation"]["valid"] is True

    # CLI file export + stdout export
    cli_map = tmp_path / "cli_map.tmj"
    rc1 = main(["export-tilemap", str(cli_map), "--seed", "77", "--width", "18", "--height", "12"])
    assert rc1 == 0
    out1 = json.loads(capsys.readouterr().out)
    assert out1["validation"]["valid"] is True
    assert cli_map.is_file()

    rc2 = main(["export-tilemap", "-", "--seed", "77", "--width", "18", "--height", "12"])
    assert rc2 == 0
    stdout_map = json.loads(capsys.readouterr().out)
    assert stdout_map["type"] == "map"
    assert stdout_map["width"] == 18

    cli_atlas = tmp_path / "cli_atlas.json"
    rc3 = main(["export-atlas", str(cli_atlas), "--tile-size", "16", "--columns", "4", "--rows", "4"])
    assert rc3 == 0
    out3 = json.loads(capsys.readouterr().out)
    assert out3["validation"]["valid"] is True
    assert cli_atlas.is_file()

    rc4 = main(["export-atlas", "-", "--tile-size", "16", "--columns", "4", "--rows", "4"])
    assert rc4 == 0
    stdout_atlas = json.loads(capsys.readouterr().out)
    assert stdout_atlas["schema_id"] == "universal.sprite_atlas_uv_manifest.v1"

    standalone_atlas = tmp_path / "standalone_atlas.json"
    atlas_rec = export_sprite_atlas_manifest(standalone_atlas, tile_size_px=32)
    assert standalone_atlas.is_file()
    assert atlas_rec["validation"]["valid"] is True
