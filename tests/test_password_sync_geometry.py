"""Mapped manual fallback dialog; no visual reference artifacts."""
from unittest import mock

import pytest

from ophion.gtkui.dialogs.credential_sync import CredentialSyncDialog
from ophion.gtkui.theme.loader import ThemeMode, get_theme_manager

pytest_plugins = ['tests.recovery_geometry_fixture']


@pytest.mark.parametrize('mode', [ThemeMode.LIGHT, ThemeMode.DARK])
def test_manual_sync_geometry_and_safe_escape(scene, mode):
    from tests.recovery_geometry_fixture import contained
    from tests.refactor.test_task_sites import pump

    manager = get_theme_manager()
    previous = manager.mode
    try:
        manager.apply(mode)
        save = mock.Mock()
        dialog = CredentialSyncDialog(scene.window, 'Shared technical credential ' * 6,
                                      'synthetic-user-' * 8, 'synthetic-host-' * 8 + ':22', save)
        scene.map(dialog, width=560, height=650)
        assert dialog.get_allocated_height() <= 652
        contained(dialog.keep, dialog)
        contained(dialog.update, dialog)
        assert dialog.get_default_widget() is dialog.keep
        assert not dialog.update.get_sensitive()
        assert not dialog.secret.entry.get_visibility()
        assert not dialog.repeat.entry.get_visibility()
        assert dialog.secret.entry.get_accessible().get_name() == 'New password'
        assert dialog.repeat.entry.get_accessible().get_name() == 'Confirm new password'
        dialog.confirmed.set_active(True)
        dialog.secret.set_text('synthetic-new')
        dialog.repeat.set_text('synthetic-new')
        assert dialog.update.get_sensitive()
        dialog.emit('close')  # GTK queues the delete event for its Escape action
        assert pump(lambda: dialog._timeout == 0, timeout=2)
        save.assert_not_called()
        assert dialog.secret.get_text() == dialog.repeat.get_text() == ''
        assert dialog._timeout == 0
    finally:
        manager.apply(previous)
