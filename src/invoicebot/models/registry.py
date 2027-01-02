"""Central registry of all document types (built-in + custom)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from loguru import logger
from pydantic import BaseModel

# Built-in type names (canonical list)
BUILTIN_TYPE_NAMES: tuple[str, ...] = (
    "invoice",
    "contract",
    "quote",
    "receipt",
    "credit_note",
    "purchase_order",
    "delivery_note",
    "proforma_invoice",
)

# Heuristic item field types for custom list fields (v1.5)
# Unknown field names default to `str | None` (optional string)
ITEM_FIELD_TYPES: dict[str, str] = {
    "description": "str",
    "date": "date",
    "category": "str",
    "amount": "decimal",
    "quantity": "decimal",
    "unit_price": "decimal",
    "total": "decimal",
    "hours": "decimal",
    "unit": "str",
    "task": "str",
    "project": "str",
    "item": "str",
}

# Supported field types
VALID_FIELD_TYPES: tuple[str, ...] = ("str", "date", "decimal", "int", "list")


@dataclass
class FieldSpec:
    """One field in a document type."""

    name: str
    type: str                       # "str" | "date" | "decimal" | "int" | "list"
    required: bool = False
    default: Any = None
    item_fields: list[str] = field(default_factory=list)


@dataclass
class DocumentTypeSpec:
    """In-memory representation of a document type (built-in or custom)."""

    name: str
    display_name: str
    description: str
    number_field: str
    number_prefix: str
    number_format: str | None
    fields: list[FieldSpec]
    critical_fields: tuple[str, ...]
    rules: list[dict]
    detection_signals: tuple[str, ...]
    prompt_path: Path
    fallback_prompt_path: Path | None
    simulator_hints: dict
    is_builtin: bool
    model_class: type[BaseModel] | None = None


class DocumentTypeRegistry:
    """Central registry of all document types (built-in + custom)."""

    def __init__(self) -> None:
        self._types: dict[str, DocumentTypeSpec] = {}
        self._loaded: bool = False

    # ---------------------------------------------------------- registration

    def register(self, spec: DocumentTypeSpec) -> None:
        """Register a custom type."""
        if spec.name in BUILTIN_TYPE_NAMES and not spec.is_builtin:
            raise ValueError(
                f"Custom type name {spec.name!r} collides with built-in type"
            )
        if spec.name in self._types:
            raise ValueError(
                f"Document type {spec.name!r} already registered "
                f"(built-in: {self._types[spec.name].is_builtin})"
            )
        self._types[spec.name] = spec

    def register_builtin(self, spec: DocumentTypeSpec) -> None:
        """Register a built-in type. Name must be in BUILTIN_TYPE_NAMES."""
        if spec.name not in BUILTIN_TYPE_NAMES:
            raise ValueError(
                f"Built-in type name must be one of {BUILTIN_TYPE_NAMES}, "
                f"got {spec.name!r}"
            )
        spec.is_builtin = True
        self._types[spec.name] = spec

     # ---------------------------------------------------------- unregister
    def unregister(self, name: str) -> None:
        """Remove a document type from the registry.

        No-op if not present. Intended for tests that want to
        re-register a type with a different spec (e.g., a fixture spec).
        """
        self._types.pop(name, None) 

    # ---------------------------------------------------------- access

    def get(self, name: str) -> DocumentTypeSpec:
        if name not in self._types:
            raise KeyError(f"Unknown document type: {name!r}")
        return self._types[name]

    def has(self, name: str) -> bool:
        return name in self._types

    def known_types(self) -> tuple[str, ...]:
        return tuple(self._types.keys())

    def builtin_types(self) -> tuple[str, ...]:
        return tuple(n for n, s in self._types.items() if s.is_builtin)

    def custom_types(self) -> tuple[str, ...]:
        return tuple(n for n, s in self._types.items() if not s.is_builtin)

    def list_all(self) -> list[DocumentTypeSpec]:
        return list(self._types.values())

    def list_builtin(self) -> list[DocumentTypeSpec]:
        return [s for s in self._types.values() if s.is_builtin]

    def list_custom(self) -> list[DocumentTypeSpec]:
        return [s for s in self._types.values() if not s.is_builtin]

    # ---------------------------------------------------------- custom loading

    def load_custom_types(self, folder: Path) -> int:
        """Load all *.yaml files from folder. Returns count registered.

        Fail-soft: broken YAML is skipped, warning logged. Startup not aborted.
        """
        import yaml
        from .dynamic import build_model_from_yaml

        folder = Path(folder)
        if not folder.exists():
            logger.debug("Custom types folder does not exist: {}", folder)
            return 0

        count = 0
        for yaml_path in sorted(folder.glob("*.yaml")):
            try:
                data = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
                if not isinstance(data, dict):
                    logger.warning(
                        "Custom type {}: YAML root must be a dict, got {}",
                        yaml_path.name, type(data).__name__,
                    )
                    continue

                # Validate schema
                _validate_custom_yaml(data, yaml_path.name)

                name = data["name"]
                if name in BUILTIN_TYPE_NAMES:
                    logger.warning(
                        "Custom type {}: name {!r} collides with built-in type",
                        yaml_path.name, name,
                    )
                    continue
                if name in self._types:
                    logger.warning(
                        "Custom type {}: name {!r} already registered, skipping",
                        yaml_path.name, name,
                    )
                    continue

                # Build dynamic model
                model_cls = build_model_from_yaml(data)

                # Convert fields to FieldSpec
                field_specs = [
                    FieldSpec(
                        name=f["name"],
                        type=f["type"],
                        required=bool(f.get("required", False)),
                        default=f.get("default"),
                        item_fields=list(f.get("item_fields") or []),
                    )
                    for f in data["fields"]
                ]

                display = data.get("display_name") or name.replace("_", " ").title()

                spec = DocumentTypeSpec(
                    name=name,
                    display_name=display,
                    description=data.get("description", ""),
                    number_field=data["number_field"],
                    number_prefix=data.get("number_prefix", ""),
                    number_format=data.get("number_format"),
                    fields=field_specs,
                    critical_fields=tuple(data.get("critical_fields", ())),
                    rules=list(data.get("rules", [])),
                    detection_signals=tuple(data.get("detection_signals", ())),
                    prompt_path=Path(data["prompt_path"]),
                    fallback_prompt_path=(
                        Path(data["fallback_prompt_path"])
                        if data.get("fallback_prompt_path") else None
                    ),
                    simulator_hints=data.get("simulator") or {},
                    is_builtin=False,
                    model_class=model_cls,
                )
                self.register(spec)
                count += 1
                logger.info(
                    "Registered custom type: {} ({} fields) from {}",
                    name, len(spec.fields), yaml_path.name,
                )

            except Exception as exc:
                logger.warning(
                    "Failed to load custom type {}: {}: {}",
                    yaml_path.name, type(exc).__name__, exc,
                )
                continue

        return count

    # ---------------------------------------------------------- bootstrap

    def _ensure_loaded(self) -> None:
        """Ensure built-ins + custom types are loaded (lazy bootstrap)."""
        if self._loaded:
            return
        self._loaded = True

        # 1. Register built-in types (deferred import to avoid cycles)
        from ._builtin_specs import build_builtin_specs
        for spec in build_builtin_specs():
            self.register_builtin(spec)

        # 2. Load custom types from config folder
        try:
            from invoicebot.config import get_config
            cfg = get_config()
            if cfg.custom_types.enabled:
                self.load_custom_types(cfg.custom_types.folder)
        except Exception as exc:
            logger.warning("Could not load custom types: {}", exc)


# ---------------------------------------------------------------- schema validation


def _validate_custom_yaml(data: dict, filename: str) -> None:
    """Raise ValueError if YAML schema is invalid."""
    required_keys = (
        "name", "number_field", "fields",
        "critical_fields", "detection_signals", "prompt_path",
    )
    for key in required_keys:
        if key not in data:
            raise ValueError(f"missing required key: {key!r}")

    name = data["name"]
    if not isinstance(name, str) or not name.isidentifier() or name != name.lower():
        raise ValueError(
            f"name must be lowercase Python identifier, got {name!r}"
        )

    fields = data["fields"]
    if not isinstance(fields, list) or not fields:
        raise ValueError("fields must be non-empty list")

    field_names: set[str] = set()
    for f in fields:
        if not isinstance(f, dict):
            raise ValueError(f"each field must be dict, got {type(f).__name__}")
        if "name" not in f or "type" not in f:
            raise ValueError(f"field missing 'name' or 'type': {f}")
        fname = f["name"]
        ftype = f["type"]
        if ftype not in VALID_FIELD_TYPES:
            raise ValueError(
                f"unsupported field type {ftype!r} for field {fname!r} "
                f"(valid: {VALID_FIELD_TYPES})"
            )
        if ftype == "list" and not f.get("item_fields"):
            raise ValueError(
                f"list field {fname!r} requires 'item_fields' (non-empty)"
            )
        field_names.add(fname)

    if data["number_field"] not in field_names:
        raise ValueError(
            f"number_field {data['number_field']!r} not in fields"
        )

    for cf in data.get("critical_fields", []):
        if cf not in field_names:
            raise ValueError(
                f"critical_fields references unknown field: {cf!r}"
            )

    if not data.get("detection_signals"):
        raise ValueError("detection_signals must be non-empty list")


# ---------------------------------------------------------------- singleton


_registry: DocumentTypeRegistry | None = None


def get_registry() -> DocumentTypeRegistry:
    """Return the singleton registry (auto-bootstraps built-ins + custom)."""
    global _registry
    if _registry is None:
        _registry = DocumentTypeRegistry()
        _registry._ensure_loaded()
    return _registry


def reset_registry() -> None:
    """Reset the singleton (used in tests)."""
    global _registry
    _registry = None
