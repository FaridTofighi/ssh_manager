"""Moved to :mod:`ophion.gtkui.connector` (refactor phase 4.3): this path is the same module (R6)."""

import sys

from ophion.gtkui import connector as _impl

sys.modules[__name__] = _impl
