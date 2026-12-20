"""Tests for NodeGrid, GridLedger, and AST/naming/template conformance gates."""

from __future__ import annotations

from pathlib import Path

import pytest

from canvas2d_loop_kit import (
    DomainAgnosticNamingGate,
    GridLedger,
    GridValidationError,
    NodeGrid,
    TemplateContractGate,
    ZeroHardcodedValuesAstGate,
    load_default_grid,
    run_all_gates,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_default_grid_validates_and_exposes_axes() -> None:
    grid = load_default_grid()
    assert grid.schema_id == "simulation_2d_node_grid_v1"
    assert grid.generation == 1
    assert grid.active_cell_id == "cell_baseline_balanced"
    assert grid.get_int("tick_rate_hz") == 60
    assert grid.get_int("viewport_width_px") == 960
    assert grid.get_int("viewport_height_px") == 540
    assert grid.get_int("server_port") == 4173
    assert len(grid.regime_names) == 3


def test_grid_clamping_and_regime_selection() -> None:
    grid = load_default_grid()
    assert grid.clamp_int("server_port", 12) == 1024
    assert grid.clamp_int("server_port", 99999) == 65535
    assert grid.clamp_float("audio_master_gain", 9.0) == 0.5
    assert grid.clamp_float("audio_master_gain", -1.0) == 0.0

    compact = grid.select_regime("regime_compact_mobile")
    assert compact.active_cell_id == "cell_compact_touch"
    assert compact.get_int("viewport_width_px") == 480
    assert compact.get_int("entity_pool_capacity") == 64


def test_grid_boundary_auto_expansion() -> None:
    grid = load_default_grid()
    high_bound = int(grid.bounds("entity_pool_capacity").axis["high"])
    expanded = grid.expand_boundary_if_saturated("entity_pool_capacity", high_bound)
    assert expanded.generation == grid.generation + 1
    assert int(expanded.bounds("entity_pool_capacity").axis["high"]) == high_bound * 2

    unchanged = grid.expand_boundary_if_saturated("entity_pool_capacity", 64)
    assert unchanged.generation == grid.generation


def test_grid_ledger_blocks_unverified_promotion() -> None:
    grid = load_default_grid()
    ledger = GridLedger(grid.get_list("grid_ledger_lifecycle"), {})
    ledger.register_cell("cell_candidate_alpha", "regime_baseline_balanced")
    assert ledger.get_state("cell_candidate_alpha") == "represented"

    with pytest.raises(GridValidationError):
        ledger.transition("cell_candidate_alpha", "promoted")

    for next_state in (
        "applicable",
        "proposed",
        "dispatched",
        "evaluated",
        "verified",
        "promoted",
    ):
        ledger.transition("cell_candidate_alpha", next_state, cost_ms=0.5)
    assert ledger.get_state("cell_candidate_alpha") == "promoted"


def test_zero_hardcoded_values_ast_gate_passes_on_source_and_catches_magic_literals() -> None:
    gate = ZeroHardcodedValuesAstGate()
    src_dir = REPO_ROOT / "src" / "canvas2d_loop_kit"
    violations = gate.scan_directory(src_dir)
    assert violations == [], [v.to_dict() for v in violations]

    bad_source = "def sample(x):\n    return x + 42 * 0.5 - 3\n"
    caught = gate.scan_source(bad_source, "synthetic.py")
    assert len(caught) == 3

    good_source = "def ok(x):\n    if x in (0, 1, -1, 0.0, 1.0):\n        return True\n    return False\n"
    assert gate.scan_source(good_source, "ok.py") == []


def test_domain_agnostic_naming_gate_passes_and_catches_verticals() -> None:
    grid = load_default_grid()
    gate = DomainAgnosticNamingGate(grid.get_list("forbidden_naming_tokens"))
    assert gate.scan_repo(REPO_ROOT) == []

    caught = gate.check_text("real_estate_router.py", "bad.py", "bad.py")
    assert caught


def test_template_contract_gate_and_run_all_gates() -> None:
    grid = load_default_grid()
    template_gate = TemplateContractGate(grid)
    assert (
        template_gate.scan_templates(
            REPO_ROOT / "src" / "canvas2d_loop_kit" / "templates",
            package_json_path=REPO_ROOT / "package.json",
        )
        == []
    )
    report = run_all_gates(REPO_ROOT, grid=grid)
    assert report["passed"] is True
    assert report["violation_count"] == 0
