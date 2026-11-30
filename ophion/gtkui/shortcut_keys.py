"""Keyboard checks shared by views and controllers (a leaf module: it imports only GTK).

Refactor phase 4.2 moved :func:`is_favorite_key` here from ``gtkui/controllers/tree.py`` (which re-exports it), so
the Favorites view no longer imports the tree controller: that import closed a runtime cycle
(``controllers.tree`` → ``views.sidebar`` → ``views.favorites`` → ``controllers.tree``).
"""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk  # type: ignore  # noqa: E402


def is_favorite_key(event: Gdk.EventKey) -> bool:
    """Ctrl+D: handled by the tree and the Favorites list only (in a terminal it is end-of-input)."""

    modifiers = event.state & Gtk.accelerator_get_default_mod_mask()
    return modifiers == Gdk.ModifierType.CONTROL_MASK and Gdk.keyval_to_lower(event.keyval) == Gdk.KEY_d
