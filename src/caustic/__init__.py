"""Caustic: native optical bench for black-box LLM steering with live Pink-to-Blue telemetry.

Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

from zoe_mode.engine import CONSTITUTIONAL_INVARIANTS

from .events import CausticSession, get_caustic_data_dir
from .gateway import CausticGatewayServer

CAUSTIC_VERSION = "2.3.0"

__all__ = [
    "CAUSTIC_VERSION",
    "CONSTITUTIONAL_INVARIANTS",
    "CausticSession",
    "CausticGatewayServer",
    "get_caustic_data_dir",
]
