"""Tests for Set-of-Mark (SoM) bounding boxes, virtual-clock action-tape export, and RFC 8785 JCS verification."""

from __future__ import annotations

import copy
import json
from pathlib import Path

from canvas2d_loop_kit import (
    build_som_bounding_boxes,
    export_virtual_clock_action_tape,
    jcs_canonicalize,
    jcs_sha256,
    main,
    verify_virtual_clock_action_tape,
)


def _sample_entities() -> list[dict]:
    return [
        {"entity_id": "goal_beacon", "role": "goal", "x": 640, "y": 320, "width": 40, "height": 40},
        {"entity_id": "actor_main", "role": "actor", "x": 120, "y": 100, "radius": 12},
        {"entity_id": "node_alpha", "role": "collectible", "x": 300, "y": 100, "radius": 9},
    ]


def test_build_som_bounding_boxes_deterministic_order_and_bounds() -> None:
    overlay = build_som_bounding_boxes(_sample_entities())
    assert overlay["mark_count"] == 3
    assert overlay["out_of_bounds_count"] == 0
    ids = [m["entity_id"] for m in overlay["som_marks"]]
    assert ids == ["actor_main", "node_alpha", "goal_beacon"]
    assert [m["som_mark_id"] for m in overlay["som_marks"]] == [1, 2, 3]

    # Out-of-bounds entity flagged honestly
    oob = build_som_bounding_boxes([{"entity_id": "outside", "x": 950, "y": 530, "width": 40, "height": 40}])
    assert oob["out_of_bounds_count"] == 1
    assert oob["som_marks"][0]["in_viewport_bounds"] is False


def test_stable_virtual_clock_action_tape_clears_default_70_floor(tmp_path: Path) -> None:
    frames = [
        {"tick": 0, "state_hash": "h0", "action": "move_right", "selected_som_mark_id": 1, "entities": _sample_entities()},
        {"tick": 1, "state_hash": "h1", "action": "move_right", "selected_som_mark_id": 2, "entities": _sample_entities()},
        {"tick": 2, "state_hash": "h2", "action": "collect", "selected_som_mark_id": 3, "entities": _sample_entities()},
    ]
    out_file = tmp_path / "som_tape.json"
    bundle = export_virtual_clock_action_tape(frames, seed=1337, mode_id="step_collector", output_path=out_file)

    assert out_file.is_file()
    assert bundle["frame_count"] == 3
    assert bundle["usable_confidence_floor_0_100"] == 70.0
    assert bundle["frame_stability_confidence_0_100"] == 100.0
    assert bundle["confidence_margin_vs_floor"] == 30.0
    assert bundle["meets_usable_confidence_floor"] is True
    assert bundle["routing_band"] == "usable_primary"
    assert len(bundle["tape_digest_sha256"]) == 64

    ver = verify_virtual_clock_action_tape(bundle)
    assert ver["valid"] is True
    assert ver["bundle_digest_valid"] is True
    assert ver["step_count"] == 3

    # Tamper a step and confirm verification fails closed
    tampered = copy.deepcopy(bundle)
    tampered["steps"][1]["action"] = "tampered_action"
    ver_bad = verify_virtual_clock_action_tape(tampered)
    assert ver_bad["valid"] is False
    assert len(ver_bad["errors"]) >= 1


def test_jitter_oob_and_stall_degrade_confidence_below_floor() -> None:
    bad_frames = [
        {"tick": 0, "frame_dt_ms": 50.0, "state_hash": "frozen", "entities": [{"entity_id": "oob1", "x": 999, "y": 600, "width": 20, "height": 20}]},
        {"tick": 1, "frame_dt_ms": 48.0, "state_hash": "frozen", "entities": [{"entity_id": "oob2", "x": -10, "y": 10, "width": 20, "height": 20}]},
        {"tick": 2, "frame_dt_ms": 45.0, "state_hash": "frozen", "entities": []},
    ]
    bundle = export_virtual_clock_action_tape(bad_frames, seed=42)
    assert bundle["jitter_events"] == 3
    assert bundle["out_of_bounds_bbox_events"] == 2
    assert bundle["max_stall_streak"] == 3
    assert bundle["frame_stability_confidence_0_100"] < 70.0
    assert bundle["meets_usable_confidence_floor"] is False
    assert bundle["routing_band"] == "retained_low_confidence_manifold"


def test_strict_regime_and_jcs_canonical_identities() -> None:
    assert jcs_canonicalize({"b": -0.0, "a": 1.0}) == '{"a":1,"b":0}'
    assert jcs_sha256({"x": 1, "y": 2}) == jcs_sha256({"y": 2, "x": 1})

    # One OOB box -> penalty 18.0 -> stability 82.0: clears default (70.0), fails strict (85.0)
    frames = [
        {"tick": 0, "state_hash": "h0", "entities": [{"entity_id": "oob", "x": 980, "y": 10, "width": 20, "height": 20}]},
        {"tick": 1, "state_hash": "h1", "entities": []},
    ]
    b_def = export_virtual_clock_action_tape(frames, regime="regime_som_default")
    b_strict = export_virtual_clock_action_tape(frames, regime="regime_som_strict")
    assert b_def["frame_stability_confidence_0_100"] == 82.0
    assert b_def["meets_usable_confidence_floor"] is True
    assert b_strict["usable_confidence_floor_0_100"] == 85.0
    assert b_strict["meets_usable_confidence_floor"] is False


def test_cli_export_and_verify_som_tape_roundtrip(tmp_path: Path, capsys) -> None:
    in_file = tmp_path / "frames.json"
    in_file.write_text(
        json.dumps({
            "seed": 7,
            "mode_id": "arena_waves",
            "frames": [
                {"tick": 0, "state_hash": "s0", "action": "emit", "entities": _sample_entities()},
                {"tick": 1, "state_hash": "s1", "action": "move_up", "entities": _sample_entities()},
            ],
        }),
        encoding="utf-8",
    )
    out_file = tmp_path / "sealed.json"
    assert main(["export-som-tape", str(in_file), "--out", str(out_file)]) == 0
    capsys.readouterr()

    assert main(["verify-som-tape", str(out_file)]) == 0
    ver = json.loads(capsys.readouterr().out)
    assert ver["valid"] is True

    tampered = json.loads(out_file.read_text(encoding="utf-8"))
    tampered["mode_id"] = "tampered"
    out_file.write_text(json.dumps(tampered), encoding="utf-8")
    assert main(["verify-som-tape", str(out_file)]) == 1
    ver_bad = json.loads(capsys.readouterr().out)
    assert ver_bad["valid"] is False
