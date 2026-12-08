"""Moved to :mod:`ophion.gtkui.gtk_terminal` (refactor phase 4.3): this path is the same module (R6)."""

import sys

from ophion.gtkui import gtk_terminal as _impl

sys.modules[__name__] = _impl
