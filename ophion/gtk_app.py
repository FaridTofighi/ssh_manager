"""Moved to :mod:`ophion.gtkui.gtk_app` (refactor phase 4.3): this path is the same module (R6)."""

import sys

from ophion.gtkui import gtk_app as _impl

sys.modules[__name__] = _impl
