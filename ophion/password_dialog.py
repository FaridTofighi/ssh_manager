"""Moved to :mod:`ophion.gtkui.password_dialog` (refactor phase 4.3): this path is the same module (R6)."""

import sys

from ophion.gtkui import password_dialog as _impl

sys.modules[__name__] = _impl
