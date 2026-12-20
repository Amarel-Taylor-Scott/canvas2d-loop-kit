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
    "list_modes",
    "load_default_grid",
    "load_mode_preset",
    "main",
    "resolve_default_grid_path",
    "run_all_gates",
    "scaffold_project",
    "validate_scaffold_dir",
]
