"""Components of the terminal tab and notebook (phase 3 of the refactor; ``docs/refactor/terminal-inventory.md``).

Each component holds a group of methods that used to live on ``TerminalTab`` / ``TerminalNotebook`` in
``ophion/gtk_terminal.py``. The moved text is unchanged apart from its receiver: ``self.`` became ``self._tab.``
(the tab or notebook, described by a small ``Protocol``), and a module-level name of ``gtk_terminal`` is read as
``self._g.<name>`` — that module, looked up at call time, so a test that patches ``ophion.gtk_terminal.<name>``
still reaches the code and shared objects stay the same object. The state stays on the tab: a component has none
of its own. The original methods remain on the tab as one-line delegators (same names and signatures,
``return _<component>_of(self).<method>(…)``), so signal handlers, tests that call them on stand-in objects and
other callers see no difference. Components never import ``gtk_terminal``: it hands its module to
:func:`component_accessor`.
"""

from __future__ import annotations

from typing import Any, Callable, Type, TypeVar

T = TypeVar("T", bound="Component")


class Component:
    """A group of a tab's (or the notebook's) methods: ``_tab`` is the owner, ``_g`` the owner's module."""

    def __init__(self, tab: Any, module: Any) -> None:
        self._tab = tab
        self._g = module


def component_accessor(factory: Type[T], module: Any) -> Callable[[Any], T]:
    """``accessor(owner)`` → the owner's ``factory`` component, made on first use and kept in the owner's
    ``__dict__`` (nothing is created in ``__init__``: construction order and GObject initialisation are untouched).
    An owner without a ``__dict__`` gets a fresh component per call."""

    slot = f"_component_{factory.__name__}"

    def accessor(owner: Any) -> T:
        state = getattr(owner, "__dict__", None)
        found = state.get(slot) if isinstance(state, dict) else None
        if found is None:
            found = factory(owner, module)
            if isinstance(state, dict):
                state[slot] = found
        return found

    return accessor


__all__ = ["Component", "component_accessor"]
