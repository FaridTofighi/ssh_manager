"""Moved to :mod:`ophion.gtkui.vte_bridge` (refactor phase 4.3): this path is the same module (R6)."""

import sys

from ophion.gtkui import vte_bridge as _impl

sys.modules[__name__] = _impl
