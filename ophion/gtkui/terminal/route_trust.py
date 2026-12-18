"""Interactive routed SSH uses OpenSSH's controlling terminal for every hop."""
from __future__ import annotations


def interactive_command(argv: list[str], envv: list[str]) -> tuple[list[str], list[str]]:
    """Do not give a password matcher shared visibility of several SSH prompts."""
    command = argv[2:] if argv[:2] == ['sshpass', '-e'] else list(argv)
    env = [item for item in envv if item.partition('=')[0] not in
           ('SSHPASS', 'SSH_ASKPASS', 'SSH_ASKPASS_REQUIRE')]
    return command, [*env, 'SSH_ASKPASS_REQUIRE=never']


def start(tab, argv: list[str], envv: list[str]) -> None:
    from . import password_sync

    attempt = getattr(tab, '_linked_attempt', None)
    tab._interactive_ssh_route = getattr(attempt, 'direct', False) is not True
    # Only passwords actually submitted by the destination path can be saved.
    password_sync.begin(tab)
    tab._attempt_password = None
    tab._password_source = 'manual'
    tab._flow.attempt('manual', None, resolved=True)
    command, env = interactive_command(argv, envv)
    requests = getattr(getattr(tab, '_linked_attempt', None), 'password_requests', None)
    if requests is not None:
        env = requests.environment(env)
    tab._start_child(command, env)


def start_plain(tab, argv: list[str], envv: list[str]) -> None:
    """Legacy unbound direct sessions may use known keys, never grant new trust."""
    from ...connection_failure import Failure
    from ...host_key_preflight import launch_check
    from ...i18n import _
    from ..tasks import run_task
    from . import connection_lifecycle

    generation = tab._connection_generation
    term = tab._terminal
    tab._set_status("Connecting…", False)

    def resolve():
        target = launch_check(argv, envv, probe_unknown=False).target
        return target is not None and not target.proxied

    def current():
        return (not tab._destroyed and tab._connection_generation is generation and tab._terminal is term
                and getattr(tab, '_connection_failure', None) is None)

    def failed(_error=None):
        if not current():
            return
        reason = _("This SSH configuration cannot be verified by the legacy native launch path.")
        connection_lifecycle.failed(tab, Failure("route", _("SSH configuration unavailable"), reason,
            _("Reopen the host from Inventory to review its SSH trust settings."), reason, retry_allowed=False))
        connection_lifecycle.closed(tab, False)

    def launch(direct):
        if not current():
            return
        if not direct:
            failed()
        else:
            # OpenSSH uses the first command-line value. Place the stricter policy
            # before profile options; its own verifier checks the actual server key.
            position = 3 if argv[:2] == ['sshpass', '-e'] else 1
            command = [*argv[:position], '-o', 'StrictHostKeyChecking=yes', *argv[position:]]
            tab._start_child(command, envv)

    run_task(resolve, name='ssh-route-config', on_result=launch, on_error=failed)
