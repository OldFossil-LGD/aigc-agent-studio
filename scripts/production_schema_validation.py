"""Small, single-purpose validator for production compiler artifacts.

Call sites:
- scripts/compile_production.py validates the contract result, shot graph and
  every prompt package before writing artifacts (compile entry boundary).
- Tests in tests/test_production_semantics.py exercise these validators.

This module intentionally delegates to the installed jsonschema package instead
of reimplementing JSON Schema.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

try:
    import jsonschema
except ImportError as exc:  # pragma: no cover - dependency is required by task
    raise RuntimeError("jsonschema is required for production schema validation") from exc


_SCHEMA_DIR = Path(__file__).resolve().parents[1] / "schemas"


@lru_cache(maxsize=8)
def _validator(raw: bytes):
    """Reuse checked schema definitions, never a previous instance verdict."""
    schema = json.loads(raw)
    cls = jsonschema.validators.validator_for(schema)
    cls.check_schema(schema)
    return cls(schema)


def _validate(payload: Any, name: str) -> None:
    # Key by content so same-size edits and replaced files take effect immediately.
    validator = _validator((_SCHEMA_DIR / name).read_bytes())
    error = jsonschema.exceptions.best_match(validator.iter_errors(payload))
    if error is not None:
        raise error


def validate_contract_result(payload: Any) -> None:
    _validate(payload, "production_contract.schema.json")


def validate_shot_graph(payload: Any) -> None:
    _validate(payload, "shot_graph_plan.schema.json")


def validate_prompt_package(payload: Any) -> None:
    _validate(payload, "prompt_package.schema.json")


__all__ = ["validate_contract_result", "validate_shot_graph", "validate_prompt_package"]
