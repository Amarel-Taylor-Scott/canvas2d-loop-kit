"""Unit and headless Node smoke tests for the deterministic Canvas2D intro card exporter."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

from canvas2d_loop_kit import (
    build_intro_card_spec,
    export_intro_card,
    list_intro_palettes,
    load_intro_card_grid,
    main,
    render_intro_card_html,
)

SCRIPT_BLOCK_RE = re.compile(r"<script>\s*(.*?)\s*</script>", re.DOTALL)
EXTERNAL_URL_RE = re.compile(r"(?:https?://|//cdn\.|<link\b|<img\b|@import\b|<script\s+src=)", re.IGNORECASE)


def test_intro_card_grid_and_palettes_load() -> None:
    grid = load_intro_card_grid()
    assert grid.schema_id == "universal.intro_card_grid.v1"
    assert grid.get_str("card_draft_label") == "draft_only"
    palettes = list_intro_palettes()
    assert "slate_cyan" in palettes
    assert "obsidian_amber" in palettes
    assert "paper_cobalt" in palettes
    assert "midnight_emerald" in palettes


def test_intro_card_determinism_seed_divergence_and_clamping() -> None:
    spec_a = build_intro_card_spec(
        title="Signal Bench",
        subtitle="Looping deterministic preview",
        palette_id="obsidian_amber",
        fps=30,
        duration_s=4.0,
        width_px=960,
        height_px=540,
        seed=2026,
    )
    spec_b = build_intro_card_spec(
        title="Signal Bench",
        subtitle="Looping deterministic preview",
        palette_id="obsidian_amber",
        fps=30,
        duration_s=4.0,
        width_px=960,
        height_px=540,
        seed=2026,
    )
    assert spec_a == spec_b
    assert spec_a["artifact_status"] == "draft_only"
    assert spec_a["external_assets"] == []
    assert spec_a["total_frames"] == 120
    assert render_intro_card_html(spec_a) == render_intro_card_html(spec_b)

    spec_diff_seed = build_intro_card_spec(
        title="Signal Bench",
        subtitle="Looping deterministic preview",
        palette_id="obsidian_amber",
        fps=30,
        duration_s=4.0,
        width_px=960,
        height_px=540,
        seed=2027,
    )
    assert spec_diff_seed["spec_hash"] != spec_a["spec_hash"]

    clamped = build_intro_card_spec(
        fps=999,
        duration_s=0.1,
        width_px=50,
        height_px=9999,
        particle_count=9999,
        ring_count=0,
        bar_count=1,
        seed=-5,
    )
    assert clamped["fps"] == 120
    assert clamped["duration_s"] == 1.0
    assert clamped["width_px"] == 320
    assert clamped["height_px"] == 2160
    assert clamped["particle_count"] == 256
    assert clamped["ring_count"] == 2
    assert clamped["bar_count"] == 4
    assert clamped["seed"] == 1


def test_intro_card_regimes_and_custom_palette_validation() -> None:
    vertical = build_intro_card_spec(regime="regime_vertical_card")
    assert vertical["width_px"] == 720
    assert vertical["height_px"] == 1280
    assert vertical["active_cell_id"] == "cell_intro_vertical"

    square = build_intro_card_spec(regime="regime_square_card")
    assert square["width_px"] == 1080
    assert square["height_px"] == 1080

    custom = build_intro_card_spec(
        palette_id="slate_cyan",
        palette_overrides={"accent_primary": "#ff5500", "badge_fg": "#fff"},
    )
    assert custom["palette"]["accent_primary"] == "#ff5500"
    assert custom["palette"]["badge_fg"] == "#fff"

    with pytest.raises(ValueError, match="Unknown palette"):
        build_intro_card_spec(palette_id="nonexistent_theme")
    with pytest.raises(ValueError, match="Unknown palette key"):
        build_intro_card_spec(palette_overrides={"unknown_slot": "#112233"})
    with pytest.raises(ValueError, match="Invalid hex color"):
        build_intro_card_spec(palette_overrides={"accent_primary": "javascript:alert(1)"})


def test_intro_card_html_safety_zero_external_assets_and_draft_label() -> None:
    hostile_title = 'Title </script><img src=x onerror="alert(1)"> & "test"'
    hostile_sub = "Sub <b>bold</b> & 'quote'"
    spec = build_intro_card_spec(title=hostile_title, subtitle=hostile_sub, seed=42)
    html_doc = render_intro_card_html(spec)

    assert EXTERNAL_URL_RE.search(html_doc) is None
    assert "draft_only" in html_doc
    assert '<meta name="artifact-status" content="draft_only">' in html_doc
    assert "</script><img" not in html_doc
    assert "\\u003c/script\\u003e" in html_doc

    tampered = dict(spec)
    tampered["artifact_status"] = "approved"
    with pytest.raises(ValueError, match="draft_only"):
        render_intro_card_html(tampered)


def test_intro_card_export_api_and_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out_html = tmp_path / "card.html"
    out_manifest = tmp_path / "card_manifest.json"
    receipt = export_intro_card(
        out_html,
        title="Archive Sweep",
        subtitle="Deterministic frame check",
        palette_id="paper_cobalt",
        fps=24,
        duration_s=2.0,
        seed=901,
        manifest_out=out_manifest,
    )
    assert out_html.is_file()
    assert out_manifest.is_file()
    assert receipt["artifact_status"] == "draft_only"
    assert receipt["total_frames"] == 48
    assert receipt["external_assets"] == []

    manifest_data = json.loads(out_manifest.read_text(encoding="utf-8"))
    assert manifest_data["spec"]["spec_hash"] == receipt["spec_hash"]
    assert manifest_data["receipt"]["html_sha256"] == receipt["html_sha256"]

    cli_html = tmp_path / "cli_card.html"
    rc = main(
        [
            "intro-card",
            str(cli_html),
            "--title",
            "CLI Test Card",
            "--subtitle",
            "Palette override check",
            "--palette",
            "midnight_emerald",
            "--palette-json",
            '{"accent_primary":"#34d399"}',
            "--fps",
            "30",
            "--duration",
            "3",
            "--width",
            "640",
            "--height",
            "360",
            "--seed",
            "555",
        ]
    )
    assert rc == 0
    cli_receipt = json.loads(capsys.readouterr().out)
    assert cli_receipt["width_px"] == 640
    assert cli_receipt["height_px"] == 360
    assert cli_receipt["total_frames"] == 90
    assert cli_receipt["artifact_status"] == "draft_only"
    assert "#34d399" in cli_html.read_text(encoding="utf-8")

    rc_stdout = main(["intro-card", "-", "--seed", "555", "--title", "Stdout Card"])
    assert rc_stdout == 0
    stdout_html = capsys.readouterr().out
    assert stdout_html.startswith("<!doctype html>")
    assert "Stdout Card" in stdout_html


def test_intro_card_exported_script_runs_headlessly_in_node_and_loops_seamlessly(tmp_path: Path) -> None:
    out_html = tmp_path / "headless_card.html"
    export_intro_card(
        out_html,
        title="Headless Determinism Probe",
        subtitle="Seamless loop verification",
        palette_id="slate_cyan",
        fps=15,
        duration_s=2.0,
        seed=7331,
    )
    html_text = out_html.read_text(encoding="utf-8")
    manifest_match = re.search(
        r'<script id="intro-card-manifest" type="application/json">(.*?)</script>',
        html_text,
        re.DOTALL,
    )
    assert manifest_match is not None
    script_match = SCRIPT_BLOCK_RE.search(html_text)
    assert script_match is not None

    manifest_json = manifest_match.group(1)
    script_source = script_match.group(1)
    harness = tmp_path / "smoke_runner.mjs"
    harness.write_text(
        f"""
import assert from "node:assert/strict";
import vm from "node:vm";

const texts = [];
const ctx = {{
  save() {{}},
  restore() {{}},
  beginPath() {{}},
  moveTo() {{}},
  lineTo() {{}},
  stroke() {{}},
  fill() {{}},
  arc() {{}},
  fillRect() {{}},
  strokeRect() {{}},
  setLineDash() {{}},
  measureText(text) {{ return {{ width: String(text).length * 8 }}; }},
  createLinearGradient() {{ return {{ addColorStop() {{}} }}; }},
  createRadialGradient() {{ return {{ addColorStop() {{}} }}; }},
  fillText(text) {{ texts.push(String(text)); }},
}};
const sandbox = {{
  console,
  Math,
  Number,
  String,
  JSON,
  Array,
  Object,
  Error,
  __INTRO_CARD_CONFIG__: JSON.parse({json.dumps(manifest_json)}),
  __INTRO_CARD_CANVAS__: {{ getContext() {{ return ctx; }} }},
}};
vm.runInNewContext({json.dumps(script_source)}, sandbox, {{ filename: "intro_card_inline.js" }});

const ctrl = sandbox.__INTRO_CARD__;
assert.ok(ctrl, "controller should attach to globalThis.__INTRO_CARD__");
assert.equal(ctrl.metadata.artifact_status, "draft_only");
assert.ok(texts.some((t) => t.toUpperCase().includes("DRAFT_ONLY")), "draft_only badge must draw on canvas");

const total = ctrl.metadata.total_frames;
const hash0 = ctrl.computeFrameHash(0);
const hash0Again = ctrl.computeFrameHash(0);
const hashWrap = ctrl.computeFrameHash(total);
const hashDoubleWrap = ctrl.computeFrameHash(total * 2);
assert.equal(hash0, hash0Again);
assert.equal(hash0, hashWrap, "frame total_frames must loop seamlessly back to frame 0");
assert.equal(hash0, hashDoubleWrap);

const frameA = ctrl.renderFrame(11);
const frameB = ctrl.renderFrame(11);
assert.equal(frameA.hash, frameB.hash);
assert.equal(frameA.artifactStatus, "draft_only");

const otherSeed = ctrl.setSeed(7332);
assert.notEqual(otherSeed.hash, frameA.hash, "different seed must diverge frame hash");
console.log(JSON.stringify({{ ok: true, hash0, hashWrap, total }}));
""",
        encoding="utf-8",
    )
    proc = subprocess.run(["node", str(harness)], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, f"stdout={proc.stdout}\nstderr={proc.stderr}"
    payload = json.loads(proc.stdout.strip())
    assert payload["ok"] is True
    assert payload["hash0"] == payload["hashWrap"]
