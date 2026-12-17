"""The real terminal spawn, trust questions and routing, using a disposable ssh_config."""
from contextlib import ExitStack
from unittest.mock import Mock, patch
from pathlib import Path

import pytest

from ophion.auth_flow import PasswordResolution
from ophion.config import HostEntry
from tests.gtk_window_fixture import WindowSandbox, display_available
from tests.test_local_terminal import pump
from tests.test_proxyjump_route import Route, fingerprint


@pytest.mark.skipif(not display_available(), reason="requires native GTK display")
@pytest.mark.parametrize("mode", ["success", "reject", "destroy", "config-only", "config-saved"])
def test_vte_route_questions_and_cancel(tmp_path, mode):
    with ExitStack() as stack:
        route = Route(tmp_path, stack)
        sandbox = WindowSandbox(store=True)
        stack.callback(sandbox.close)
        window = sandbox.window
        window.show_all()
        from_config = mode.startswith("config-")
        if from_config:
            route.config.write_text("Host destination\n ProxyJump hop0\n" + route.config.read_text())
        host = HostEntry(alias="destination", options={} if from_config else {"ProxyJump": "hop0"})
        provider = Mock(side_effect=AssertionError("routed tty requested an automatic password"))
        if mode == "config-saved":
            provider = Mock(return_value=PasswordResolution("synthetic-destination-only", "credential", "test-id"))
        tab = window.terminal_tabs.new_terminal(host, autostart=False, password_provider=provider)
        args = tab._ssh_arguments()
        ssh_args = [*args[:1], "-F", str(route.config), *args[1:]]
        with patch.object(tab, "_ssh_arguments", return_value=ssh_args), ExitStack() as context:
            # FakeSftpServer implements exec, not a login shell.
            original = tab._spawn_command
            def command(password):
                argv, envv = original(password)
                return [*argv, "printf OPHION_ROUTE_OK"], envv
            context.enter_context(patch.object(tab, "_spawn_command", side_effect=command))
            if mode == "config-only":
                # No automatic password available: exercise effective-config discovery on plain SSH.
                context.enter_context(patch.object(tab, "_password_for_attempt", return_value=(True, None)))
            tab._begin_connect()
            term = tab._terminal

            def wait_for(text):
                assert pump(8, until=lambda: text in tab._terminal_tail(term).replace("\n", "").replace("\r", ""))

            for index, (_name, server, user, password, _identity) in enumerate(route.nodes):
                wait_for(fingerprint(server.host_key))
                assert not server.password_attempts
                if mode == "destroy":
                    pid = tab._child_pid
                    children = Path(f"/proc/{pid}/task/{pid}/children").read_text().split()
                    assert children
                    tab.destroy()
                    def ended(child):
                        stat = Path(f"/proc/{child}/stat")
                        return not stat.exists() or stat.read_text().split()[2] == "Z"
                    assert pump(6, until=lambda: all(ended(p) for p in [pid, *children]))
                    assert not route.known.exists()
                    break
                if mode == "reject" and index == 0:
                    term.feed_child(b"no\n")
                    assert pump(8, until=lambda: tab._child_pid is None)
                    assert not route.known.exists()
                    assert tab._connection_failure.kind == "trust"
                    assert "somewhere in the configured connection route" in tab._connection_failure.description
                    assert not tab._connection_failure.retry_allowed
                    assert server.password_attempts == 0
                    break
                term.feed_child(b"yes\n")
                wait_for(f"{user}@127.0.0.1's password:")
                term.feed_child((password + "\n").encode())
            else:
                wait_for("OPHION_ROUTE_OK")
                route.keys([0, 1])
                assert all(node[1].password_attempts == 1 for node in route.nodes)
            if mode == "config-saved":
                provider.assert_called_once()
                assert tab._attempt_password is None
            else:
                provider.assert_not_called()


def test_effective_route_uses_child_profile_during_config_resolution(tmp_path):
    from ophion.host_key_preflight import PROXIED, launch_check

    config = tmp_path / 'config'
    config.write_text('Match originalhost synthetic exec "test x$OPHION_ROUTE_PROFILE = xjump"\n'
                      '    ProxyJump synthetic-gateway\n')
    argv = ['sshpass', '-e', 'ssh', '-F', str(config), 'synthetic']
    result = launch_check(argv, ['PATH=/usr/bin:/bin', 'OPHION_ROUTE_PROFILE=jump',
                                 'SSHPASS=synthetic-only'], probe_unknown=True)
    assert result.state == PROXIED and result.target.proxied
