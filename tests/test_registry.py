"""Tests for invoicebot.models.registry (v1.5 step 1)."""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from invoicebot.models.registry import (
    BUILTIN_TYPE_NAMES,
    DocumentTypeRegistry,
    DocumentTypeSpec,
    FieldSpec,
    get_registry,
    reset_registry,
)


# ---------------------------------------------------------------- helpers


def _valid_yaml(name: str = "test_type") -> str:
    return textwrap.dedent(f"""\
        name: {name}
        display_name: "Test Type"
        number_field: {name}_number
        fields:
          - name: {name}_number
            type: str
            required: true
          - name: title
            type: str
            required: true
          - name: amount
            type: decimal
            required: false
        critical_fields: [{name}_number, title]
        detection_signals:
          - "\\\\b{name.replace('_', ' ')}\\\\b"
        prompt_path: "config/prompts/custom/{name}_v1.0.txt"
    """)


@pytest.fixture(autouse=True)
def _clean_registry():
    """Reset singleton before and after each test."""
    reset_registry()
    yield
    reset_registry()


# ---------------------------------------------------------------- registration


def test_registry_empty_on_init():
    r = DocumentTypeRegistry()
    assert r.known_types() == ()
    assert r.builtin_types() == ()
    assert r.custom_types() == ()
    assert r.list_all() == []


def test_register_custom():
    r = DocumentTypeRegistry()
    spec = DocumentTypeSpec(
        name="my_type", display_name="My Type", description="",
        number_field="my_number", number_prefix="MY-",
        number_format=None,
        fields=[FieldSpec(name="my_number", type="str", required=True)],
        critical_fields=("my_number",),
        rules=[],
        detection_signals=(r"\bmy type\b",),
        prompt_path=Path("config/prompts/custom/my_type_v1.0.txt"),
        fallback_prompt_path=None,
        simulator_hints={},
        is_builtin=False,
    )
    r.register(spec)
    assert r.has("my_type")
    assert r.get("my_type") is spec
    assert r.custom_types() == ("my_type",)
    assert r.builtin_types() == ()


def test_register_builtin_only_accepts_known_names():
    r = DocumentTypeRegistry()
    bad = DocumentTypeSpec(
        name="bogus_builtin", display_name="X", description="",
        number_field="x", number_prefix="X-", number_format=None,
        fields=[], critical_fields=(), rules=(), detection_signals=(),
        prompt_path=Path("x.txt"), fallback_prompt_path=None,
        simulator_hints={}, is_builtin=False,
    )
    with pytest.raises(ValueError, match="Built-in type name must be"):
        r.register_builtin(bad)


def test_register_duplicate_raises():
    r = DocumentTypeRegistry()
    spec = DocumentTypeSpec(
        name="dup", display_name="D", description="",
        number_field="n", number_prefix="D-", number_format=None,
        fields=[], critical_fields=(), rules=(), detection_signals=(),
        prompt_path=Path("d.txt"), fallback_prompt_path=None,
        simulator_hints={}, is_builtin=False,
    )
    r.register(spec)
    with pytest.raises(ValueError, match="already registered"):
        r.register(spec)


def test_register_custom_with_builtin_name_raises():
    r = DocumentTypeRegistry()
    bad = DocumentTypeSpec(
        name="invoice", display_name="X", description="",
        number_field="x", number_prefix="X-", number_format=None,
        fields=[], critical_fields=(), rules=(), detection_signals=(),
        prompt_path=Path("x.txt"), fallback_prompt_path=None,
        simulator_hints={}, is_builtin=False,
    )
    with pytest.raises(ValueError, match="collides with built-in"):
        r.register(bad)


# ---------------------------------------------------------------- load_custom_types


def test_load_empty_folder_returns_zero(tmp_path: Path):
    r = DocumentTypeRegistry()
    r._ensure_loaded()
    # v1.5: _ensure_loaded() now auto-loads reference YAMLs from config/custom_types/
    for name in list(r.custom_types()):
        r.unregister(name)
    n = r.load_custom_types(tmp_path)
    assert n == 0
    assert r.custom_types() == ()


def test_load_nonexistent_folder_returns_zero(tmp_path: Path):
    r = DocumentTypeRegistry()
    r._ensure_loaded()
    n = r.load_custom_types(tmp_path / "does_not_exist")
    assert n == 0


def test_load_valid_yaml_registers_type(tmp_path: Path):
    (tmp_path / "test_type.yaml").write_text(_valid_yaml("test_type"), encoding="utf-8")

    r = DocumentTypeRegistry()
    r._ensure_loaded()
    n = r.load_custom_types(tmp_path)

    assert n == 1
    assert "test_type" in r.custom_types()
    spec = r.get("test_type")
    assert spec.display_name == "Test Type"
    assert spec.is_builtin is False
    assert len(spec.fields) == 3
    assert spec.critical_fields == ("test_type_number", "title")
    assert spec.model_class is not None


def test_load_multiple_yamls(tmp_path: Path):
    (tmp_path / "type_a.yaml").write_text(_valid_yaml("type_a"), encoding="utf-8")
    (tmp_path / "type_b.yaml").write_text(_valid_yaml("type_b"), encoding="utf-8")

    r = DocumentTypeRegistry()
    r._ensure_loaded()
    # v1.5: clear pre-loaded reference YAMLs before asserting
    for name in list(r.custom_types()):
        r.unregister(name)

    n = r.load_custom_types(tmp_path)

    assert n == 2
    assert set(r.custom_types()) == {"type_a", "type_b"}


def test_load_skips_broken_yaml(tmp_path: Path):
    (tmp_path / "broken.yaml").write_text("this is: not: valid: yaml: [", encoding="utf-8")
    (tmp_path / "valid.yaml").write_text(_valid_yaml("valid_type"), encoding="utf-8")

    r = DocumentTypeRegistry()
    r._ensure_loaded()
    n = r.load_custom_types(tmp_path)

    assert n == 1
    assert "valid_type" in r.custom_types()
    assert "broken" not in r.known_types()


def test_load_skips_colliding_builtin_name(tmp_path: Path):
    (tmp_path / "invoice.yaml").write_text(_valid_yaml("invoice"), encoding="utf-8")

    r = DocumentTypeRegistry()
    r._ensure_loaded()
    n = r.load_custom_types(tmp_path)

    assert n == 0
    # invoice is still built-in
    assert r.get("invoice").is_builtin is True


def test_load_skips_duplicate_custom_name(tmp_path: Path):
    (tmp_path / "a.yaml").write_text(_valid_yaml("dup_type"), encoding="utf-8")
    (tmp_path / "b.yaml").write_text(_valid_yaml("dup_type"), encoding="utf-8")

    r = DocumentTypeRegistry()
    r._ensure_loaded()
    n = r.load_custom_types(tmp_path)

    assert n == 1  # first registered, second skipped


def test_load_skips_missing_required_key(tmp_path: Path):
    bad = textwrap.dedent("""\
        name: incomplete
        display_name: "Incomplete"
        # missing number_field, fields, critical_fields, detection_signals, prompt_path
    """)
    (tmp_path / "incomplete.yaml").write_text(bad, encoding="utf-8")

    r = DocumentTypeRegistry()
    r._ensure_loaded()
    n = r.load_custom_types(tmp_path)

    assert n == 0
    assert "incomplete" not in r.known_types()


def test_load_skips_unsupported_field_type(tmp_path: Path):
    bad = textwrap.dedent("""\
        name: bad_type
        number_field: x
        fields:
          - name: x
            type: uuid
        critical_fields: [x]
        detection_signals:
          - "\\\\bbad\\\\b"
        prompt_path: "config/prompts/custom/bad_v1.0.txt"
    """)
    (tmp_path / "bad.yaml").write_text(bad, encoding="utf-8")

    r = DocumentTypeRegistry()
    r._ensure_loaded()
    n = r.load_custom_types(tmp_path)

    assert n == 0


# ---------------------------------------------------------------- _ensure_loaded


def test_ensure_loaded_registers_8_builtins():
    r = DocumentTypeRegistry()
    r._ensure_loaded()
    assert len(r.builtin_types()) == 8
    for name in BUILTIN_TYPE_NAMES:
        assert r.has(name)
        assert r.get(name).is_builtin is True
        assert r.get(name).model_class is not None


def test_ensure_loaded_is_idempotent():
    r = DocumentTypeRegistry()
    r._ensure_loaded()
    first_types = r.known_types()
    r._ensure_loaded()  # second call no-op
    assert r.known_types() == first_types


# ---------------------------------------------------------------- singleton


def test_get_registry_returns_singleton():
    r1 = get_registry()
    r2 = get_registry()
    assert r1 is r2


def test_reset_registry_clears_singleton():
    r1 = get_registry()
    reset_registry()
    r2 = get_registry()
    assert r1 is not r2
    # Both have 8 built-ins
    assert len(r1.builtin_types()) == 8
    assert len(r2.builtin_types()) == 8
