"""Apply code edits written by AI, test them and undo them if anything breaks."""

from .edits import Edit, EditError, Plan, parse, prepare
from .guard import Outcome, apply

__version__ = "0.1.0"
__all__ = ["Edit", "EditError", "Outcome", "Plan", "apply", "parse", "prepare"]
