"""Thin standard-library client. All model operations execute in native ALTRA."""
from .client import AltraError, LocalEngine, LoopbackClient
__all__ = ["AltraError", "LocalEngine", "LoopbackClient"]
__version__ = "0.0.1"
