"""Domain-agnostic Canvas2D deterministic simulation loop toolkit."""

from .gates import (
    DomainAgnosticNamingGate,
    GateViolation,
    TemplateContractGate,
    ZeroHardcodedValuesAstGate,
    run_all_gates,
)
from .grid_runtime import (
    GridLedger,
    GridValidationError,
    NodeGrid,
    ParameterBounds,
    load_default_grid,
    resolve_default_grid_path,
)
from .intro_card import (
    build_intro_card_spec,
    export_intro_card,
    list_intro_palettes,
    load_intro_card_grid,
    render_intro_card_html,
    resolve_intro_card_grid_path,
)
from .scaffold import (
    list_modes,
    load_mode_preset,
    scaffold_project,
    validate_scaffold_dir,
)
from .cli import main

__version__ = "0.1.0"

__all__ = [
    "DomainAgnosticNamingGate",
    "GateViolation",
    "GridLedger",
    "GridValidationError",
    "NodeGrid",
    "ParameterBounds",
    "TemplateContractGate",
    "ZeroHardcodedValuesAstGate",
    "__version__",
    "build_intro_card_spec",
    "export_intro_card",
    "list_intro_palettes",
    "list_modes",
    "load_default_grid",
    "load_intro_card_grid",
    "load_mode_preset",
    "main",
    "render_intro_card_html",
    "resolve_default_grid_path",
    "resolve_intro_card_grid_path",
    "run_all_gates",
    "scaffold_project",
    "validate_scaffold_dir",
]
