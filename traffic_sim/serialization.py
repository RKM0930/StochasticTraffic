"""JSON-safe serialization helpers for traffic simulation outputs.

Internally, mathematically undefined metrics (such as mean speed on an empty
road where ``N == 0``) are preserved as ``math.nan`` for numerical clarity and
compatibility with NumPy/Matplotlib. When exporting results to JSON (for CLI
output or future web APIs), non-finite floats (``NaN``, ``+Inf``, ``-Inf``)
must be converted to RFC 8259 JSON ``null`` rather than emitting non-standard
``NaN`` tokens.
"""

from __future__ import annotations

from dataclasses import asdict, is_dataclass
import json
import math
from typing import Any
import numpy as np


def sanitize_for_json(value: Any) -> Any:
    """Recursively convert Python/NumPy values into strictly JSON-safe objects.

    Conversion rules:
    - ``float`` / ``np.floating``: ``None`` (JSON ``null``) if ``NaN`` or infinite,
      otherwise standard Python ``float``.
    - ``np.bool_`` -> Python ``bool``; ``np.integer`` -> Python ``int``.
    - ``np.ndarray`` -> recursively sanitized nested Python lists.
    - Objects defining ``to_dict()`` -> ``sanitize_for_json(value.to_dict())``.
    - Dataclasses -> recursively sanitized dictionaries.
    """
    if value is None or isinstance(value, (bool, int, str)):
        return value

    if isinstance(value, float):
        return None if not math.isfinite(value) else value

    if isinstance(value, np.bool_):
        return bool(value)

    if isinstance(value, np.integer):
        return int(value)

    if isinstance(value, np.floating):
        numeric = float(value)
        return None if not math.isfinite(numeric) else numeric

    if isinstance(value, np.ndarray):
        return [sanitize_for_json(item) for item in value.tolist()]

    if hasattr(value, "to_dict") and callable(value.to_dict):
        return sanitize_for_json(value.to_dict())

    if is_dataclass(value) and not isinstance(value, type):
        return sanitize_for_json(asdict(value))

    if isinstance(value, dict):
        return {str(k): sanitize_for_json(v) for k, v in value.items()}

    if isinstance(value, (list, tuple)):
        return [sanitize_for_json(item) for item in value]

    raise TypeError(
        f"Object of type {type(value).__name__} is not JSON-serializable."
    )


def to_json(value: Any, *, indent: int | None = 2) -> str:
    """Serialize ``value`` to strict RFC 8259 JSON (``allow_nan=False``)."""
    sanitized = sanitize_for_json(value)
    return json.dumps(sanitized, indent=indent, allow_nan=False)
