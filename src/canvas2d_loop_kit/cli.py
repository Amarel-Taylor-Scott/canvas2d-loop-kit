"""Command-line interface for canvas2d-loop-kit."""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional, Sequence

from .gates import run_all_gates
from .grid_runtime import GridValidationError, NodeGrid, load_default_grid
from .intro_card import (
    build_intro_card_spec,
    export_intro_card,
    list_intro_palettes,
    load_intro_card_grid,
    render_intro_card_html,
)
from .scaffold import default_templates_dir, list_modes, scaffold_project, validate_scaffold_dir


def _emit_json(payload: object, indent_spaces: int) -> None:
    indent = indent_spaces if indent_spaces > 0 else None
    sys.stdout.write(json.dumps(payload, indent=indent) + "\n")


def _build_parser(grid: NodeGrid) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="canvas2d-loop-kit",
        description="Scaffold, validate, inspect, and serve deterministic Canvas2D loops.",
    )
    parser.add_argument("--grid", type=str, default="", help="Optional path to simulation_2d_grid.json")
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init", help="Scaffold a standalone runnable project.")
    init_parser.add_argument("target_dir", type=str, help="Destination directory path")
    init_parser.add_argument(
        "--mode",
        type=str,
        default=grid.get_str("default_mode_id"),
        choices=list_modes(),
        help="Mode preset identifier",
    )
    init_parser.add_argument("--seed", type=int, default=None, help="Deterministic integer seed")
    init_parser.add_argument("--port", type=int, default=None, help="Local HTTP server port")
    init_parser.add_argument("--viewport-width", type=int, default=None, help="Viewport width in px")
    init_parser.add_argument("--viewport-height", type=int, default=None, help="Viewport height in px")
    init_parser.add_argument("--overwrite", action="store_true", help="Allow writing into non-empty dir")

    validate_parser = subparsers.add_parser(
        "validate",
        help="Run conformance gates on the kit repo or validate a scaffolded directory.",
    )
    validate_parser.add_argument("target_dir", type=str, nargs="?", default="", help="Optional target directory")

    serve_parser = subparsers.add_parser("serve", help="Serve a scaffolded project over localhost HTTP.")
    serve_parser.add_argument("target_dir", type=str, nargs="?", default=".", help="Directory to serve")
    serve_parser.add_argument("--host", type=str, default=grid.get_str("server_bind_host"), help="Bind host")
    serve_parser.add_argument("--port", type=int, default=None, help="Bind port")
    serve_parser.add_argument(
        "--engine",
        type=str,
        default=grid.get_str("server_runtime_engine"),
        choices=("node", "python"),
        help="HTTP server runtime",
    )

    status_parser = subparsers.add_parser("grid-status", help="Display configuration grid summary.")
    status_parser.add_argument("--regime", type=str, default="", help="Optional regime name to inspect")
    status_parser.add_argument(
        "--format",
        dest="output_format",
        type=str,
        default="json",
        choices=("json", "text"),
        help="Output format",
    )

    intro_parser = subparsers.add_parser(
        "intro-card",
        help="Export a self-contained single-file HTML5 Canvas2D looping intro card (draft_only).",
    )
    intro_parser.add_argument("output", type=str, help="Destination HTML file path, or '-' for stdout")
    intro_parser.add_argument("--title", type=str, default=None, help="Card title text")
    intro_parser.add_argument("--subtitle", type=str, default=None, help="Card subtitle text")
    intro_parser.add_argument(
        "--palette",
        dest="palette_id",
        type=str,
        default=None,
        choices=list_intro_palettes(),
        help="Named palette identifier",
    )
    intro_parser.add_argument(
        "--palette-json",
        type=str,
        default="",
        help="Optional JSON object overriding named palette hex colors",
    )
    intro_parser.add_argument("--fps", type=int, default=None, help="Frames per second")
    intro_parser.add_argument("--duration", dest="duration_s", type=float, default=None, help="Loop duration in seconds")
    intro_parser.add_argument("--width", dest="width_px", type=int, default=None, help="Canvas width in px")
    intro_parser.add_argument("--height", dest="height_px", type=int, default=None, help="Canvas height in px")
    intro_parser.add_argument("--seed", type=int, default=None, help="Deterministic PRNG integer seed")
    intro_parser.add_argument("--particles", dest="particle_count", type=int, default=None, help="Seeded node count")
    intro_parser.add_argument("--rings", dest="ring_count", type=int, default=None, help="Orbital ring count")
    intro_parser.add_argument("--bars", dest="bar_count", type=int, default=None, help="Baseline bar count")
    intro_parser.add_argument("--regime", type=str, default=None, help="Intro card grid regime preset")
    intro_parser.add_argument("--intro-grid", type=str, default="", help="Optional path to intro_card_grid.json")
    intro_parser.add_argument("--manifest-out", type=str, default="", help="Optional JSON manifest receipt path")
    return parser


def _cmd_init(args: argparse.Namespace, grid: NodeGrid) -> int:
    manifest = scaffold_project(
        args.target_dir,
        mode_id=args.mode,
        seed=args.seed,
        port=args.port,
        viewport_width=args.viewport_width,
        viewport_height=args.viewport_height,
        grid=grid,
        overwrite=args.overwrite,
    )
    _emit_json(manifest, grid.get_int("json_indent_spaces"))
    return 0


def _cmd_validate(args: argparse.Namespace, grid: NodeGrid) -> int:
    indent = grid.get_int("json_indent_spaces")
    if args.target_dir:
        candidate = Path(args.target_dir).resolve()
        if (candidate / "src" / "canvas2d_loop_kit").is_dir():
            report = run_all_gates(candidate, grid=grid)
        else:
            report = validate_scaffold_dir(candidate, grid=grid)
    else:
        repo_root = Path(__file__).resolve().parent.parent.parent
        report = run_all_gates(repo_root, grid=grid)
    _emit_json(report, indent)
    return 0 if report["passed"] else 1


def _serve_with_python(serve_root: Path, host: str, port: int) -> int:
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(serve_root))
    with http.server.ThreadingHTTPServer((host, port), handler) as server:
        sys.stdout.write(f"Serving {serve_root} on http://{host}:{port}/\n")
        sys.stdout.flush()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


def _cmd_serve(args: argparse.Namespace, grid: NodeGrid) -> int:
    serve_root = Path(args.target_dir).resolve()
    if not serve_root.is_dir():
        sys.stderr.write(f"Directory not found: {serve_root}\n")
        return 1
    host = str(args.host)
    port_candidate = args.port if args.port is not None else grid.get_int("server_port")
    port = grid.clamp_int("server_port", port_candidate) if port_candidate != 0 else 0

    engine = str(args.engine)
    node_bin = shutil.which("node")
    if engine == "node" and node_bin:
        serve_script = serve_root / "serve.mjs"
        if not serve_script.is_file():
            serve_script = default_templates_dir() / "serve.mjs"
        env = dict(os.environ)
        env["HOST"] = host
        env["PORT"] = str(port)
        env["STATIC_ROOT"] = str(serve_root)
        completed = subprocess.run([node_bin, str(serve_script)], env=env, check=False)
        return 0 if completed.returncode == 0 else 1
    return _serve_with_python(serve_root, host, port)


def _cmd_grid_status(args: argparse.Namespace, grid: NodeGrid) -> int:
    active_grid = grid.select_regime(args.regime) if args.regime else grid
    summary = active_grid.status_summary()
    if args.output_format == "json":
        _emit_json(summary, active_grid.get_int("json_indent_spaces"))
        return 0
    lines = [
        f"schema_id: {summary['schema_id']}",
        f"generation: {summary['generation']}",
        f"active_cell_id: {summary['active_cell_id']}",
        f"axes: {summary['axis_count']}",
        f"constraints_passed: {summary['constraints_passed']}",
        f"regimes: {', '.join(summary['regimes'])}",
        f"ledger_cells: {summary['ledger']['cell_count']}",
    ]
    sys.stdout.write("\n".join(lines) + "\n")
    return 0


def _cmd_intro_card(args: argparse.Namespace, grid: NodeGrid) -> int:
    palette_overrides = None
    if args.palette_json:
        parsed = json.loads(args.palette_json)
        if not isinstance(parsed, dict):
            raise ValueError("--palette-json must decode to a JSON object")
        palette_overrides = {str(k): str(v) for k, v in parsed.items()}

    grid_path = args.intro_grid if args.intro_grid else None
    manifest_out = args.manifest_out if args.manifest_out else None
    if args.output == "-":
        spec = build_intro_card_spec(
            title=args.title,
            subtitle=args.subtitle,
            palette_id=args.palette_id,
            palette_overrides=palette_overrides,
            fps=args.fps,
            duration_s=args.duration_s,
            width_px=args.width_px,
            height_px=args.height_px,
            seed=args.seed,
            particle_count=args.particle_count,
            ring_count=args.ring_count,
            bar_count=args.bar_count,
            regime=args.regime,
            grid_path=grid_path,
        )
        sys.stdout.write(render_intro_card_html(spec))
        return 0

    receipt = export_intro_card(
        args.output,
        title=args.title,
        subtitle=args.subtitle,
        palette_id=args.palette_id,
        palette_overrides=palette_overrides,
        fps=args.fps,
        duration_s=args.duration_s,
        width_px=args.width_px,
        height_px=args.height_px,
        seed=args.seed,
        particle_count=args.particle_count,
        ring_count=args.ring_count,
        bar_count=args.bar_count,
        regime=args.regime,
        grid_path=grid_path,
        manifest_out=manifest_out,
    )
    intro_grid = load_intro_card_grid(grid_path)
    _emit_json(receipt, intro_grid.get_int("json_indent_spaces"))
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    """CLI entrypoint returning 0 on success and 1 on error."""
    pre_parser = argparse.ArgumentParser(add_help=False)
    pre_parser.add_argument("--grid", type=str, default="")
    known, _ = pre_parser.parse_known_args(argv)
    try:
        grid = NodeGrid.from_file(known.grid) if known.grid else load_default_grid()
    except (OSError, ValueError, GridValidationError) as exc:
        sys.stderr.write(f"Failed to load grid: {exc}\n")
        return 1

    parser = _build_parser(grid)
    args = parser.parse_args(argv)
    try:
        if args.command == "init":
            return _cmd_init(args, grid)
        if args.command == "validate":
            return _cmd_validate(args, grid)
        if args.command == "serve":
            return _cmd_serve(args, grid)
        if args.command == "grid-status":
            return _cmd_grid_status(args, grid)
        if args.command == "intro-card":
            return _cmd_intro_card(args, grid)
    except (OSError, ValueError, GridValidationError) as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
