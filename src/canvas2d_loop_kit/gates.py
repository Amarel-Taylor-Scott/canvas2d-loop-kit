"""AST, naming, and template contract conformance gates."""

from __future__ import annotations

import ast
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set

from .grid_runtime import GridValidationError, NodeGrid, load_default_grid


ALLOWED_NUMERIC_IDENTITIES: Set[Any] = {0, 1, -1, 0.0, 1.0}
REQUIRED_CORE_FILES: Sequence[str] = (
    "index.html",
    "main.js",
    "kernel.js",
    "prng.js",
    "collision.js",
    "layout_gen.js",
    "input_buffer.js",
    "audio_synth.js",
    "hud.js",
)
REQUIRED_MODE_FILES: Sequence[str] = (
    "step_collector.json",
    "side_integrator.json",
    "arena_waves.json",
)
BLOCK_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
LINE_COMMENT_RE = re.compile(r"//[^\n]*")
IDENTIFIER_SPLIT_RE = re.compile(r"[^a-zA-Z0-9]+")
CAMEL_SPLIT_RE = re.compile(r"(?<!^)(?=[A-Z])")


@dataclass(frozen=True)
class GateViolation:
    """Structured conformance gate failure."""

    gate: str
    path: str
    symbol: str
    detail: str

    def to_dict(self) -> Dict[str, str]:
        return asdict(self)


def _strip_js_comments(source: str) -> str:
    without_block = BLOCK_COMMENT_RE.sub("", source)
    return LINE_COMMENT_RE.sub("", without_block)


def _is_allowed_numeric(value: Any) -> bool:
    if isinstance(value, bool):
        return True
    if not isinstance(value, (int, float, complex)):
        return True
    if isinstance(value, complex):
        return False
    return value in ALLOWED_NUMERIC_IDENTITIES


def _normalize_identifier_tokens(text: str) -> List[str]:
    spaced = CAMEL_SPLIT_RE.sub("_", text)
    raw_parts = IDENTIFIER_SPLIT_RE.split(spaced.lower())
    return [part for part in raw_parts if part]


class ZeroHardcodedValuesAstGate:
    """Rejects inline numeric magic literals outside canonical identities."""

    gate_name = "ZeroHardcodedValuesAstGate"

    def scan_source(self, source: str, path_label: str) -> List[GateViolation]:
        tree = ast.parse(source, filename=path_label)
        violations: List[GateViolation] = []
        skip_constants: Set[int] = set()

        for node in ast.walk(tree):
            if (
                isinstance(node, ast.UnaryOp)
                and isinstance(node.op, ast.USub)
                and isinstance(node.operand, ast.Constant)
                and not isinstance(node.operand.value, bool)
                and isinstance(node.operand.value, (int, float))
            ):
                skip_constants.add(id(node.operand))
                negated = -node.operand.value
                if not _is_allowed_numeric(negated):
                    violations.append(
                        GateViolation(
                            gate=self.gate_name,
                            path=path_label,
                            symbol=f"line:{node.lineno}",
                            detail=f"Disallowed negated numeric literal: {negated}",
                        )
                    )

        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and id(node) not in skip_constants:
                if not _is_allowed_numeric(node.value):
                    violations.append(
                        GateViolation(
                            gate=self.gate_name,
                            path=path_label,
                            symbol=f"line:{node.lineno}",
                            detail=f"Disallowed numeric literal: {node.value!r}",
                        )
                    )
        return violations

    def scan_file(self, path: str | Path) -> List[GateViolation]:
        target = Path(path)
        return self.scan_source(target.read_text(encoding="utf-8"), str(target))

    def scan_directory(self, directory: str | Path) -> List[GateViolation]:
        target = Path(directory)
        violations: List[GateViolation] = []
        for py_file in sorted(target.glob("*.py")):
            violations.extend(self.scan_file(py_file))
        return violations


class DomainAgnosticNamingGate:
    """Rejects vertical, industry, or franchise naming in code and schemas."""

    gate_name = "DomainAgnosticNamingGate"

    def __init__(self, forbidden_tokens: Iterable[str]) -> None:
        self._forbidden = [token.lower() for token in forbidden_tokens if token]

    def check_text(self, text: str, path_label: str, symbol: str) -> List[GateViolation]:
        violations: List[GateViolation] = []
        lowered = text.lower()
        tokens = set(_normalize_identifier_tokens(text))
        for banned in self._forbidden:
            if "_" in banned:
                if banned in lowered:
                    violations.append(
                        GateViolation(
                            gate=self.gate_name,
                            path=path_label,
                            symbol=symbol,
                            detail=f"Forbidden domain-coupled token: {banned}",
                        )
                    )
            elif banned in tokens:
                violations.append(
                    GateViolation(
                        gate=self.gate_name,
                        path=path_label,
                        symbol=symbol,
                        detail=f"Forbidden domain-coupled token: {banned}",
                    )
                )
        return violations

    def scan_python_symbols(self, path: Path) -> List[GateViolation]:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        violations: List[GateViolation] = []
        for node in ast.walk(tree):
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                violations.extend(self.check_text(node.name, str(path), node.name))
        return violations

    def scan_json_keys_and_ids(self, path: Path) -> List[GateViolation]:
        raw = json.loads(path.read_text(encoding="utf-8"))
        violations: List[GateViolation] = []

        def _walk(obj: Any, prefix: str) -> None:
            if isinstance(obj, dict):
                for key, value in obj.items():
                    key_path = f"{prefix}.{key}" if prefix else str(key)
                    violations.extend(self.check_text(str(key), str(path), key_path))
                    if key in ("schema_id", "mode_id", "active_cell_id", "cell_id", "id") and isinstance(value, str):
                        violations.extend(self.check_text(value, str(path), key_path))
                    if key not in ("forbidden_naming_tokens", "impure_kernel_tokens"):
                        _walk(value, key_path)
            elif isinstance(obj, list):
                for index, item in enumerate(obj):
                    _walk(item, f"{prefix}[{index}]")

        _walk(raw, "")
        return violations

    def scan_repo(self, repo_root: str | Path) -> List[GateViolation]:
        root = Path(repo_root)
        violations: List[GateViolation] = []
        for section in ("config", "src", "tests"):
            base = root / section
            if not base.exists():
                continue
            for item in sorted(base.rglob("*")):
                if "__pycache__" in item.parts:
                    continue
                rel = str(item.relative_to(root))
                violations.extend(self.check_text(item.name, rel, item.name))
                if item.is_file() and item.suffix == ".py":
                    violations.extend(self.scan_python_symbols(item))
                elif item.is_file() and item.suffix == ".json":
                    violations.extend(self.scan_json_keys_and_ids(item))
        return violations


class TemplateContractGate:
    """Verifies required templates, pure kernel isolation, and preset bounds."""

    gate_name = "TemplateContractGate"

    def __init__(self, grid: NodeGrid) -> None:
        self._grid = grid

    def scan_templates(self, templates_dir: str | Path, package_json_path: Optional[Path] = None) -> List[GateViolation]:
        base = Path(templates_dir)
        violations: List[GateViolation] = []

        core_dir = base / "core"
        for filename in REQUIRED_CORE_FILES:
            if not (core_dir / filename).is_file():
                violations.append(
                    GateViolation(
                        gate=self.gate_name,
                        path=str(core_dir / filename),
                        symbol=filename,
                        detail="Missing required core template file",
                    )
                )

        serve_file = base / "serve.mjs"
        if not serve_file.is_file():
            violations.append(
                GateViolation(
                    gate=self.gate_name,
                    path=str(serve_file),
                    symbol="serve.mjs",
                    detail="Missing required static server template",
                )
            )

        modes_dir = base / "modes"
        for mode_file in REQUIRED_MODE_FILES:
            mode_path = modes_dir / mode_file
            if not mode_path.is_file():
                violations.append(
                    GateViolation(
                        gate=self.gate_name,
                        path=str(mode_path),
                        symbol=mode_file,
                        detail="Missing required mode preset",
                    )
                )
                continue
            preset = json.loads(mode_path.read_text(encoding="utf-8"))
            overrides = preset.get("grid_overrides", {})
            if not isinstance(overrides, dict):
                violations.append(
                    GateViolation(
                        gate=self.gate_name,
                        path=str(mode_path),
                        symbol="grid_overrides",
                        detail="Mode preset grid_overrides must be an object",
                    )
                )
                continue
            for key, value in overrides.items():
                try:
                    self._grid.bounds(key).validate_value(value)
                except GridValidationError as exc:
                    violations.append(
                        GateViolation(
                            gate=self.gate_name,
                            path=str(mode_path),
                            symbol=str(key),
                            detail=str(exc),
                        )
                    )

        impure_tokens = self._grid.get_list("impure_kernel_tokens")
        for pure_name in ("kernel.js", "prng.js"):
            pure_path = core_dir / pure_name
            if not pure_path.is_file():
                continue
            stripped = _strip_js_comments(pure_path.read_text(encoding="utf-8"))
            for token in impure_tokens:
                if str(token) in stripped:
                    violations.append(
                        GateViolation(
                            gate=self.gate_name,
                            path=str(pure_path),
                            symbol=str(token),
                            detail=f"Impure reference detected inside {pure_name}",
                        )
                    )

        if package_json_path is not None and package_json_path.is_file():
            pkg = json.loads(package_json_path.read_text(encoding="utf-8"))
            if pkg.get("type") != "module":
                violations.append(
                    GateViolation(
                        gate=self.gate_name,
                        path=str(package_json_path),
                        symbol="type",
                        detail="package.json must declare type=module",
                    )
                )
            deps = pkg.get("dependencies", {})
            if isinstance(deps, dict) and deps:
                violations.append(
                    GateViolation(
                        gate=self.gate_name,
                        path=str(package_json_path),
                        symbol="dependencies",
                        detail="Runtime npm dependencies must remain empty",
                    )
                )
        return violations


def run_all_gates(repo_root: str | Path, grid: Optional[NodeGrid] = None) -> Dict[str, Any]:
    """Run AST, domain-agnostic naming, and template contract gates."""
    root = Path(repo_root).resolve()
    active_grid = grid if grid is not None else load_default_grid()

    ast_gate = ZeroHardcodedValuesAstGate()
    naming_gate = DomainAgnosticNamingGate(active_grid.get_list("forbidden_naming_tokens"))
    template_gate = TemplateContractGate(active_grid)

    src_pkg = root / "src" / "canvas2d_loop_kit"
    violations: List[GateViolation] = []
    violations.extend(ast_gate.scan_directory(src_pkg))
    violations.extend(naming_gate.scan_repo(root))
    violations.extend(
        template_gate.scan_templates(
            src_pkg / "templates",
            package_json_path=root / "package.json",
        )
    )

    return {
        "passed": not violations,
        "violation_count": len(violations),
        "violations": [item.to_dict() for item in violations],
    }
