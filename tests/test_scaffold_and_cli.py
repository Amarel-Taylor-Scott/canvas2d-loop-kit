"""Tests for scaffolding, validation, CLI commands, and localhost static serving."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

from canvas2d_loop_kit import list_modes, main, scaffold_project, validate_scaffold_dir

REPO_ROOT = Path(__file__).resolve().parent.parent


def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.mark.parametrize("mode_id", ["step_collector", "side_integrator", "arena_waves"])
def test_scaffold_all_modes_and_validate(tmp_path: Path, mode_id: str) -> None:
    target = tmp_path / mode_id
    manifest = scaffold_project(target, mode_id=mode_id, seed=777)
    assert manifest["mode_id"] == mode_id
    assert manifest["seed"] == 777
    assert (target / "index.html").is_file()
    assert (target / "kernel.js").is_file()
    assert (target / "serve.mjs").is_file()
    assert (target / "simulation_2d_grid.json").is_file()
    assert (target / "mode_config.json").is_file()

    validation = validate_scaffold_dir(target)
    assert validation["passed"] is True, validation["errors"]


def test_list_modes_returns_three_presets() -> None:
    modes = list_modes()
    assert modes == ["arena_waves", "side_integrator", "step_collector"]


def test_cli_init_validate_and_grid_status(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["grid-status", "--format", "json"]) == 0
    status_payload = json.loads(capsys.readouterr().out)
    assert status_payload["schema_id"] == "simulation_2d_node_grid_v1"
    assert status_payload["constraints_passed"] is True

    assert main(["grid-status", "--regime", "regime_high_density_arena", "--format", "text"]) == 0
    text_out = capsys.readouterr().out
    assert "cell_high_density_arena" in text_out

    project_dir = tmp_path / "loop_app"
    assert (
        main(
            [
                "init",
                str(project_dir),
                "--mode",
                "arena_waves",
                "--seed",
                "999",
                "--port",
                "55",
            ]
        )
        == 0
    )
    init_payload = json.loads(capsys.readouterr().out)
    assert init_payload["seed"] == 999
    assert init_payload["port"] == 1024

    assert main(["validate", str(project_dir)]) == 0
    val_payload = json.loads(capsys.readouterr().out)
    assert val_payload["passed"] is True

    assert main(["validate"]) == 0
    repo_val = json.loads(capsys.readouterr().out)
    assert repo_val["passed"] is True


def test_serve_mjs_serves_scaffolded_assets(tmp_path: Path) -> None:
    target = tmp_path / "serve_demo"
    scaffold_project(target, mode_id="step_collector", seed=42)
    port = _pick_free_port()
    env = dict(os.environ)
    env["HOST"] = "127.0.0.1"
    env["PORT"] = str(port)
    env["STATIC_ROOT"] = str(target)

    proc = subprocess.Popen(
        ["node", str(target / "serve.mjs")],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        ready = False
        for _ in range(30):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=1.0) as resp:
                    if resp.status == 200:
                        body = resp.read().decode("utf-8")
                        assert "<canvas id=\"viewport\"" in body
                        ready = True
                        break
            except Exception:
                time.sleep(0.1)
        assert ready, "serve.mjs did not become ready on localhost"

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/kernel.js", timeout=1.0) as resp:
            assert resp.status == 200
            assert "computeStateHash" in resp.read().decode("utf-8")

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/mode_config.json", timeout=1.0) as resp:
            assert resp.status == 200
            cfg = json.loads(resp.read().decode("utf-8"))
            assert cfg["mode_id"] == "step_collector"
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3.0)
        except subprocess.TimeoutExpired:
            proc.kill()


def test_module_entrypoint_invocable() -> None:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT / "src")
    res = subprocess.run(
        [sys.executable, "-m", "canvas2d_loop_kit", "grid-status", "--format", "text"],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0
    assert "simulation_2d_node_grid_v1" in res.stdout
