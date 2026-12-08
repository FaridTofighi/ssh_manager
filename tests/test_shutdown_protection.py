"""Quit preflight never tears down work before every consent is still valid."""
from types import SimpleNamespace
from unittest import mock
import unittest

from ophion.gtkui.controllers.shutdown import request_close as guarded_close
from ophion.gtkui.theme.tokens import ConnectionStatus
from ophion.tunnels.engine import TunnelStatus
from tests.gtk_window_fixture import WindowSandbox, display_available


def request_close(win):
    return guarded_close(win, win._confirm)


class Page:
    def __init__(self, *, terminal=False, busy=False, desktop=False, jobs=()):
        self.is_terminal = terminal
        self.status = ConnectionStatus.CONNECTED if terminal else ConnectionStatus.UNKNOWN
        self.busy, self.desktop = busy, desktop
        self.jobs = list(jobs)
        self.queue = SimpleNamespace(running=lambda: list(self.jobs))
        self.handlers = {}
        self.next_handler = 0

    def is_session_active(self):
        return self.is_terminal

    def foreground_job_running(self):
        return self.busy

    def rdp_connected(self):
        return self.desktop

    def running_transfers(self):
        return len(self.jobs)

    def connect(self, signal, callback):
        self.next_handler += 1
        self.handlers[self.next_handler] = (signal, callback)
        return self.next_handler

    def handler_disconnect(self, handler):
        del self.handlers[handler]

    def disconnect(self):
        raise AssertionError('transport disconnect is not signal cleanup')

    def handler_is_connected(self, handler):
        return handler in self.handlers

    def emit(self, signal):
        for name, callback in tuple(self.handlers.values()):
            if name == signal:
                callback(self)


def job():
    return SimpleNamespace(cancel=object(), started=1.0)


def window(pages, forwards=None):
    statuses = dict(forwards or {})
    manager = SimpleNamespace(statuses=lambda: dict(statuses), on_status=[])
    tunnels = SimpleNamespace(manager=manager, running_count=lambda: sum(s.running for s in statuses.values()),
                              confirm_quit=mock.Mock(side_effect=AssertionError('mutating quit preflight forbidden')),
                              stop_all=mock.Mock(), shutdown=mock.Mock())
    win = SimpleNamespace(terminal_tabs=SimpleNamespace(tabs=lambda: list(pages)), tunnels=tunnels,
                          closing=False, _confirm=mock.Mock(return_value=True), _save_ui_state=mock.Mock(),
                          _notify_warning=mock.Mock())
    return win, statuses


class ShutdownPreflightTests(unittest.TestCase):
    def assert_unmutated(self, win):
        self.assertFalse(win.closing)
        self.assertFalse(win.terminal_tabs._session_close_pending)
        win._save_ui_state.assert_not_called()
        win.tunnels.stop_all.assert_not_called()
        win.tunnels.shutdown.assert_not_called()
        win.tunnels.confirm_quit.assert_not_called()
        self.assertEqual(win.tunnels.manager.on_status, [])
        for page in win.terminal_tabs.tabs():
            self.assertEqual(page.handlers, {})

    def test_empty_window_needs_no_prompt(self):
        win, _ = window([])
        self.assertFalse(request_close(win))
        win._confirm.assert_not_called()
        win._save_ui_state.assert_called_once()
        self.assertTrue(win.closing)

    def test_cancel_each_warning_keeps_every_resource(self):
        for kind in ('desktop', 'busy', 'tunnel', 'transfer', 'terminal'):
            with self.subTest(kind=kind):
                pages = [Page(desktop=kind == 'desktop', busy=kind == 'busy',
                              terminal=kind in ('busy', 'terminal'), jobs=[job()] if kind == 'transfer' else [])]
                win, _ = window(pages, {('h', 'f'): TunnelStatus(state='active', started_at=1)} if kind == 'tunnel' else {})
                win._confirm.return_value = False
                self.assertTrue(request_close(win))
                win._confirm.assert_called_once()
                self.assert_unmutated(win)

    def test_tunnel_confirmation_then_transfer_cancel_does_not_stop_tunnels(self):
        page = Page(jobs=[job()])
        win, _ = window([page], {('h', 'f'): TunnelStatus(state='active', started_at=1)})
        win._confirm.side_effect = [True, False]
        self.assertTrue(request_close(win))
        self.assertIn('tunnel', win._confirm.call_args_list[0].args[0])
        self.assertEqual(win._confirm.call_args_list[1].args[0], 'Cancel the transfers?')
        self.assertEqual(len(page.jobs), 1)
        self.assert_unmutated(win)

    def test_desktop_cancel_releases_signals_without_transport_disconnect(self):
        page = Page(desktop=True)
        page.disconnect = mock.Mock(side_effect=AssertionError('must not disconnect transport'))
        win, _ = window([page])
        win._confirm.return_value = False
        self.assertTrue(request_close(win))
        page.disconnect.assert_not_called()
        self.assert_unmutated(win)

    def test_existing_warning_order_and_busy_local_not_asked_twice(self):
        pages = [Page(desktop=True), Page(terminal=True, busy=True), Page(jobs=[job()]), Page(terminal=True)]
        win, _ = window(pages, {('h', 'f'): TunnelStatus(state='active', started_at=1)})
        self.assertFalse(request_close(win))
        titles = [call.args[0] for call in win._confirm.call_args_list]
        self.assertEqual(len(titles), 5)
        self.assertEqual(titles[:2], ['Disconnect the remote desktops?', 'Quit while programs are running?'])
        self.assertIn('tunnel', titles[2])
        self.assertEqual(titles[3:], ['Cancel the transfers?', 'Close the terminal sessions?'])
        self.assertTrue(win._confirm.call_args.kwargs['detail'].startswith('A terminal'))
        win.tunnels.stop_all.assert_not_called()
        win._save_ui_state.assert_called_once()

    def test_new_or_replaced_tab_during_prompt_is_not_closed(self):
        for replace in (False, True):
            pages = [Page(terminal=True)]
            original = pages[0]
            win, _ = window(pages)
            def changed(*_args, **_kwargs):
                if replace:
                    pages[0] = Page(terminal=True)
                else:
                    pages.append(Page(terminal=True))
                return True
            win._confirm.side_effect = changed
            self.assertTrue(request_close(win))
            self.assert_unmutated(win)
            self.assertEqual(original.handlers, {})
            win._notify_warning.assert_called_once()

    def test_same_count_transfer_replacement_and_retry_are_not_authorized(self):
        for retry in (False, True):
            page = Page(jobs=[job()])
            win, _ = window([page])
            def changed(*_args, **_kwargs):
                if retry:
                    page.jobs[0].cancel = object()
                else:
                    page.jobs[0] = job()
                return True
            win._confirm.side_effect = changed
            self.assertTrue(request_close(win))
            self.assert_unmutated(win)

    def test_tunnel_replacement_or_restart_rejects_original_consent(self):
        for restart in (False, True):
            win, statuses = window([], {('h', 'f'): TunnelStatus(state='active', started_at=1)})
            def changed(*_args, **_kwargs):
                statuses.clear()
                statuses[('h', 'f' if restart else 'new')] = TunnelStatus(state='active', started_at=2)
                return True
            win._confirm.side_effect = changed
            self.assertTrue(request_close(win))
            self.assert_unmutated(win)

    def test_tunnel_lifecycle_round_trip_is_rejected_but_progress_is_not(self):
        for lifecycle in (False, True):
            win, statuses = window([], {('h', 'f'): TunnelStatus(state='active', started_at=1)})
            def changed(*_args, **_kwargs):
                callback = win.tunnels.manager.on_status[-1]
                if lifecycle:
                    callback('h', 'f', TunnelStatus(state='stopped'))
                callback('h', 'f', TunnelStatus(state='active', started_at=1, bytes_in=99))
                return True
            win._confirm.side_effect = changed
            self.assertEqual(request_close(win), lifecycle)
            if lifecycle:
                self.assert_unmutated(win)
            else:
                win._save_ui_state.assert_called_once()

    def test_reentrant_quit_is_blocked_and_flag_is_owned(self):
        win, _ = window([Page(terminal=True)])
        def confirm(*_args, **_kwargs):
            self.assertTrue(win.terminal_tabs._session_close_pending)
            self.assertTrue(request_close(win))
            return False
        win._confirm.side_effect = confirm
        self.assertTrue(request_close(win))
        win._confirm.assert_called_once()
        self.assert_unmutated(win)
        win.terminal_tabs._session_close_pending = True
        self.assertTrue(request_close(win))
        self.assertTrue(win.terminal_tabs._session_close_pending)

    def test_exception_and_external_destroy_do_not_leave_guards(self):
        for exception in (True, False):
            win, _ = window([Page(terminal=True)])
            def confirm(*_args, **_kwargs):
                if exception:
                    raise RuntimeError('synthetic dialog failure')
                win.closing = True
                return True
            win._confirm.side_effect = confirm
            if exception:
                with self.assertRaisesRegex(RuntimeError, 'synthetic dialog'):
                    request_close(win)
            else:
                self.assertTrue(request_close(win))
            self.assertFalse(win.terminal_tabs._session_close_pending)
            self.assertEqual(win.tunnels.manager.on_status, [])
            win._save_ui_state.assert_not_called()
            self.assertEqual(win.terminal_tabs.tabs()[0].handlers, {})

    def test_snapshot_and_save_errors_release_shared_guard_without_destroy(self):
        for capture_failure in (True, False):
            win, _ = window([])
            if capture_failure:
                win.tunnels.manager.statuses = mock.Mock(side_effect=RuntimeError('synthetic capture failure'))
            else:
                win._save_ui_state.side_effect = RuntimeError('synthetic save failure')
            with self.assertRaisesRegex(RuntimeError, 'synthetic'):
                request_close(win)
            self.assertFalse(win.closing)
            self.assertFalse(win.terminal_tabs._session_close_pending)
            self.assertEqual(win.tunnels.manager.on_status, [])
            win.tunnels.stop_all.assert_not_called()

    def test_new_terminal_during_later_transfer_prompt_cancels_whole_shutdown(self):
        pages = [Page(desktop=True), Page(jobs=[job()])]
        win, _ = window(pages)
        def confirm(title, **_kwargs):
            if title == 'Cancel the transfers?':
                pages.append(Page(terminal=True))
            return True
        win._confirm.side_effect = confirm
        self.assertTrue(request_close(win))
        self.assertEqual(win._confirm.call_count, 2)
        self.assert_unmutated(win)

    def test_confirmed_quit_does_not_repeat_save(self):
        win, _ = window([Page(terminal=True)])
        self.assertFalse(request_close(win))
        self.assertFalse(request_close(win))
        win._save_ui_state.assert_called_once()
        win._confirm.assert_called_once()

    def test_pending_nonterminal_connections_require_consent_before_process_exists(self):
        for kind, title in (('rdp', 'Disconnect the remote desktops?'),
                            ('files', 'Cancel the pending connections?')):
            with self.subTest(kind=kind):
                page = Page()
                page.kind = kind
                page.status = ConnectionStatus.CONNECTING
                page.process = None
                win, _ = window([page])
                win._confirm.return_value = False
                self.assertTrue(request_close(win))
                self.assertEqual(win._confirm.call_args.args[0], title)
                win._confirm.assert_called_once()
                self.assert_unmutated(win)

    def test_new_session_from_ui_state_publication_does_not_inherit_consent(self):
        pages = [Page(terminal=True)]
        win, _ = window(pages)
        win._save_ui_state.side_effect = lambda: pages.append(Page(terminal=True))
        self.assertTrue(request_close(win))
        win._save_ui_state.assert_called_once()
        self.assertFalse(win.closing)
        self.assertFalse(win.terminal_tabs._session_close_pending)
        self.assertEqual(len(pages), 2)
        win._notify_warning.assert_called_once()
        win.tunnels.stop_all.assert_not_called()


@unittest.skipUnless(display_available(), 'needs a display')
class NativeShutdownTests(unittest.TestCase):
    def setUp(self):
        self.sandbox = WindowSandbox()
        self.addCleanup(self.sandbox.close)
        self.win = self.sandbox.window
        self.tab = self.win.terminal_tabs.new_terminal(self.win.tree.find_host_by_alias('web-01'), autostart=False)
        self.tab._set_status('Connected', True)

    def test_actual_native_cancel_and_accept_keep_original_identity(self):
        from gi.repository import GLib, Gtk
        from ophion.gtkui.dialogs.confirm import ConfirmDialog
        self.sandbox.show_patch.stop()
        self.win.show_all()
        self.win.present()
        original = self.tab.active_terminal
        for accept in (False, True):
            seen = []
            def respond():
                dialogs = [w for w in Gtk.Window.list_toplevels() if isinstance(w, ConfirmDialog) and w.get_mapped()]
                if not dialogs:
                    return GLib.SOURCE_CONTINUE
                dialog = dialogs[0]
                seen.append(dialog.get_title())
                self.assertIs(dialog.get_focus(), dialog.cancel_button)
                self.assertTrue(self.win.terminal_tabs._session_close_pending)
                self.win.terminal_tabs.close_tab(self.tab)
                self.assertIn(self.tab, self.win.terminal_tabs.tabs())
                dialog.response(Gtk.ResponseType.OK if accept else Gtk.ResponseType.CANCEL)
                return GLib.SOURCE_REMOVE
            source = GLib.timeout_add(10, respond)
            deadline = GLib.timeout_add_seconds(3, lambda: [w.response(Gtk.ResponseType.CANCEL) for w in Gtk.Window.list_toplevels() if isinstance(w, ConfirmDialog)] and False)
            try:
                with mock.patch.object(self.win, '_save_ui_state') as save:
                    self.assertEqual(self.win._on_delete_event(), not accept)
                    self.assertEqual(save.call_count, int(accept))
                self.assertEqual(seen, ['Close the terminal sessions?'])
                self.assertIs(self.tab.active_terminal, original)
                self.assertIn(self.tab, self.win.terminal_tabs.tabs())
                self.assertEqual(self.win.closing, accept)
            finally:
                context = GLib.MainContext.default()
                for identity in (source, deadline):
                    if context.find_source_by_id(identity):
                        GLib.source_remove(identity)

    def test_connecting_session_and_nested_reconnect_abort(self):
        self.tab._set_status('Connecting...', False)
        with mock.patch.object(self.win, '_confirm', return_value=False) as ask:
            self.assertTrue(self.win._on_delete_event())
        ask.assert_called_once()
        def reconnect(*_args, **_kwargs):
            self.tab._set_status('Disconnected', False)
            self.tab._set_status('Connecting...', False)
            return True
        with mock.patch.object(self.win, '_confirm', side_effect=reconnect), mock.patch.object(self.win, '_save_ui_state') as save:
            self.assertTrue(self.win._on_delete_event())
        self.assertFalse(self.win.closing)
        save.assert_not_called()
        self.assertIn(self.tab, self.win.terminal_tabs.tabs())

    def test_real_rdp_starting_card_is_protected_before_child_creation(self):
        from ophion.config import HostEntry
        from ophion.gtkui.rdp.tab import RdpSessionTab
        from ophion.gtkui.rdp.runtime import RdpRuntime
        self.tab._set_status('Disconnected', False)
        page = RdpSessionTab(HostEntry('synthetic-rdp', {'hostname': 'rdp.invalid'}, protocol='rdp'),
                             self.win._log_event, runtime=RdpRuntime(reap=False),
                             app_settings=self.win._settings, autostart=False)
        self.win.terminal_tabs.add_page(page)
        self.assertIs(page.status, ConnectionStatus.CONNECTING)
        self.assertIsNone(page.process)
        self.assertFalse(page.rdp_connected())
        with mock.patch.object(self.win, '_confirm', return_value=False) as ask, \
                mock.patch.object(page, 'disconnect') as disconnect:
            self.assertTrue(self.win._on_delete_event())
        self.assertEqual(ask.call_args.args[0], 'Disconnect the remote desktops?')
        disconnect.assert_not_called()
        self.assertIn(page, self.win.terminal_tabs.tabs())
        self.assertFalse(self.win.closing)

    def test_real_file_browser_pending_connection_without_jobs_is_protected(self):
        from ophion.config import HostEntry
        from ophion.gtkui.file_browser.tab import FileBrowserTab
        self.tab._set_status('Disconnected', False)
        page = FileBrowserTab(HostEntry('synthetic-sftp', {'hostname': 'files.invalid'}, protocol='sftp'),
                              self.win._log_event, app_settings=self.win._settings,
                              autostart=False, local_home=str(self.sandbox.root))
        self.win.terminal_tabs.add_page(page)
        self.assertIs(page.status, ConnectionStatus.CONNECTING)
        self.assertEqual(page.running_transfers(), 0)
        with mock.patch.object(self.win, '_confirm', return_value=False) as ask:
            self.assertTrue(self.win._on_delete_event())
        self.assertEqual(ask.call_args.args[0], 'Cancel the pending connections?')
        self.assertIn(page, self.win.terminal_tabs.tabs())
        self.assertFalse(self.win.closing)
