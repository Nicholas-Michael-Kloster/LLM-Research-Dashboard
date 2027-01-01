"""Caustic: native optical bench for black-box LLM steering with live Pink-to-Blue telemetry.

Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

import importlib
from typing import Any

CAUSTIC_VERSION = "2.10.0"

_LAZY_EXPORTS: dict[str, tuple[str, str]] = {
    "CONSTITUTIONAL_INVARIANTS": ("zoe_mode.engine", "CONSTITUTIONAL_INVARIANTS"),
    "CausticSession": (".events", "CausticSession"),
    "get_caustic_data_dir": (".events", "get_caustic_data_dir"),
    "CausticGatewayServer": (".gateway", "CausticGatewayServer"),
}

__all__ = [
    "CAUSTIC_VERSION",
    "CONSTITUTIONAL_INVARIANTS",
    "CausticSession",
    "CausticGatewayServer",
    "get_caustic_data_dir",
]


def __getattr__(name: str) -> Any:
    spec = _LAZY_EXPORTS.get(name)
    if spec is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    mod_name, attr_name = spec
    mod = importlib.import_module(mod_name, __name__ if mod_name.startswith(".") else None)
    val = getattr(mod, attr_name)
    globals()[name] = val
    return val
