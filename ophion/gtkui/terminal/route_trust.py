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

    tab._interactive_ssh_route = True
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
    """Consult OpenSSH for a config-only jump before enabling key passphrase fill."""
    from ...host_key_preflight import launch_check
    from ..tasks import run_task

    generation = tab._connection_generation
    term = tab._terminal
    tab._set_status("Connecting…", False)

    def resolve():
        target = launch_check(argv, envv, probe_unknown=False).target
        return target is None or target.proxied

    def launch(interactive):
        if tab._destroyed or tab._connection_generation is not generation or tab._terminal is not term:
            return
        if interactive:
            start(tab, argv, envv)
        else:
            tab._start_child(argv, envv)

    run_task(resolve, name='ssh-route-config', on_result=launch)
