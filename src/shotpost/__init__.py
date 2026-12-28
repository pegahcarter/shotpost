"""Turn phone clips into finished short videos, on an ordinary computer."""

import importlib.metadata

from .errors import Problem

__version__ = importlib.metadata.version("shotpost")
__all__ = ["Problem", "__version__"]
