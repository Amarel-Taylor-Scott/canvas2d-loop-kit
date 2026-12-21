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
from .tilemap_atlas import (
    build_sprite_atlas_manifest,
    build_tiled_tilemap,
    export_sprite_atlas_manifest,
    export_tiled_tilemap,
    load_tilemap_atlas_grid,
    resolve_tilemap_atlas_grid_path,
    validate_sprite_atlas_manifest,
    validate_tiled_tilemap,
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
    "build_sprite_atlas_manifest",
    "build_tiled_tilemap",
    "export_intro_card",
    "export_sprite_atlas_manifest",
    "export_tiled_tilemap",
    "list_intro_palettes",
    "list_modes",
    "load_default_grid",
    "load_intro_card_grid",
    "load_mode_preset",
    "load_tilemap_atlas_grid",
    "main",
    "render_intro_card_html",
    "resolve_default_grid_path",
    "resolve_intro_card_grid_path",
    "resolve_tilemap_atlas_grid_path",
    "run_all_gates",
    "scaffold_project",
    "validate_scaffold_dir",
    "validate_sprite_atlas_manifest",
    "validate_tiled_tilemap",
]
