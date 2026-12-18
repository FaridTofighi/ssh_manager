"""Linux peer provenance, once-only resolution and attempt socket lifetime."""
from contextlib import ExitStack, closing
import os
from pathlib import Path
import select
import shlex
import shutil
import socket
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

import pytest

import ophion.linked_auth_channel as auth


def connect(directory):
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    sock.settimeout(1)
    sock.connect(str(directory / 'auth.sock'))
    return sock


@pytest.fixture
def attempt(request):
    with TemporaryDirectory() as tmp, ExitStack() as stack:
        directory = Path(tmp)
        calls = []
        def resolve(leg):
            calls.append(leg)
            return 'synthetic'
        commands = tuple(('/usr/bin/ssh', '-F', str(directory / f'leg-{i}.conf'), '-W',
                          f'[example.invalid]:{2200 + i}', f'hop{i}') for i in range(2))
        options = {} if getattr(request, 'param', '') == 'no-commands' else {'proxy_commands': commands}
        channel = auth.Channel(directory, sys.executable, ('password', None, 'destination'), resolve, **options)
        stack.callback(channel.close)
        yield channel, directory, calls


def exchange(channel, directory):
    with closing(connect(directory)) as peer:
        channel.serve()
        return peer.recv(4096)


def test_prebind_queue_and_unrelated_caller(attempt):
    channel, directory, calls = attempt
    path = directory / 'auth.sock'
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert not os.get_inheritable(channel.fileno())
    with closing(connect(directory)) as peer:
        channel.serve()
        assert not select.select([peer], [], [], 0)[0]
        assert channel.bind_root(os.getpid())
        channel.serve()
        assert peer.recv(16) == b'X'
    assert not calls
    channel.close()
    channel.serve()
    assert channel.fileno() == -1 and not path.exists()
    with pytest.raises(ValueError):
        channel.bind_root(os.getpid())


def test_conflicting_bind_preserves_listener_and_close_preserves_replacement(attempt):
    channel, directory, _ = attempt
    path = directory / 'auth.sock'
    with pytest.raises(OSError):
        auth.Channel(directory, sys.executable, (), lambda _: None)
    path.unlink()
    path.write_text('replacement')
    channel.close()
    assert path.read_text() == 'replacement'


def test_invalid_root_closes_socket(attempt):
    channel, directory, _ = attempt
    with pytest.raises(ValueError):
        channel.bind_root(-1)
    assert not (directory / 'auth.sock').exists()


def test_stopping_exited_child_uses_only_the_pinned_handle(attempt, monkeypatch):
    channel, _, _ = attempt
    assert not channel.stop_bound_child()
    channel.bind_root(os.getpid())
    seen = []

    def already_exited(fd, sig):
        seen.append((Path(f'/proc/self/fd/{fd}').readlink(), sig))
        raise ProcessLookupError

    monkeypatch.setattr(auth.signal, 'pidfd_send_signal', already_exited)
    assert channel.stop_bound_child()
    assert len(seen) == 1 and 'pidfd' in str(seen[0][0]) and seen[0][1] == auth.signal.SIGTERM
    channel.close()
    assert not channel.stop_bound_child()


@pytest.fixture
def chain(attempt, monkeypatch):
    """Keep live kernel peer credentials/pidfd; replace only procfs observations."""
    channel, directory, calls = attempt
    pid = os.getpid()
    assert channel.bind_root(pid)
    start = auth._identity(pid)[1]
    # Use the real peer as the helper, a separate synthetic pid as the root.
    root = pid + 4
    channel._root = (root, start, channel._root[2])
    args = {pid: [os.fsencode(sys.executable), b'-I', os.fsencode(auth._HELPER), b'password']}
    for i in range(3):
        args[pid + i + 2] = [b'/usr/bin/ssh', b'-F', os.fsencode(directory / f'leg-{i}.conf'), b'host']
        if i < 2:
            args[pid + i + 2][3:] = [b'-W', f'[example.invalid]:{2200 + i}'.encode(), f'hop{i}'.encode()]
    parents = {pid: (pid + 2, start), pid + 2: (pid + 3, start),
               pid + 3: (root, start), root: (1, start)}
    monkeypatch.setattr(auth, '_argv', lambda p, exe: args[p])
    monkeypatch.setattr(auth, '_identity', parents.__getitem__)
    monkeypatch.setattr(auth, '_manual_hint', lambda _: False)
    return channel, directory, calls, args, parents


@pytest.mark.parametrize('fault', ['isolation', 'script', 'interpreter', 'extra', 'foreign-parent',
                                    'missing-leg', 'duplicate-leg', 'wrong-file', 'wrong-root',
                                    'root-reused', 'false-flag', 'proc-error'])
def test_bad_provenance_never_resolves(chain, fault):
    channel, directory, calls, args, parents = chain
    pid = os.getpid()
    if fault == 'isolation':
        args[pid][1] = b'-i'
    elif fault == 'script':
        args[pid][2] = b'/tmp/linked_askpass.py'
    elif fault == 'interpreter':
        args[pid][0] = b'/tmp/python'
    elif fault == 'extra':
        args[pid].append(b'ignored')
    elif fault == 'foreign-parent':
        parents[pid] = (1, 0)
    elif fault == 'missing-leg':
        parents[pid + 2] = parents[pid + 3]
    elif fault == 'duplicate-leg':
        args[pid + 3] = args[pid + 2]
    elif fault == 'wrong-file':
        args[pid + 2][2] = b'/tmp/leg-0.conf'
    elif fault == 'wrong-root':
        channel._root = (pid + 5, *channel._root[1:])
    elif fault == 'root-reused':
        parents[pid + 4] = (1, parents[pid + 4][1] + 1)
    elif fault == 'false-flag':
        args[pid + 2].insert(1, b'other-host')
    else:
        del args[pid]
    assert exchange(channel, directory) == b'X'
    assert calls == []


def test_exact_per_leg_once_only_and_manual_replies(chain, monkeypatch):
    channel, directory, calls, args, parents = chain
    pid = os.getpid()
    args[pid][3] = b'Password'
    assert exchange(channel, directory) == b'M'
    args[pid][3] = b'password'
    monkeypatch.setattr(auth, '_manual_hint', lambda _: True)
    assert exchange(channel, directory) == b'M'
    assert calls == []
    monkeypatch.setattr(auth, '_manual_hint', lambda _: False)
    assert exchange(channel, directory) == b'Ssynthetic'
    assert exchange(channel, directory) == b'M'
    parents[pid] = parents[pid + 2]
    assert exchange(channel, directory) == b'M'  # Ambiguous leg.
    parents[pid] = parents[pid + 3]
    args[pid][3] = b'destination'
    assert exchange(channel, directory) == b'Ssynthetic'
    assert calls == [0, 2]


@pytest.mark.parametrize('value', ['', 'x\x00', 'x\n', 'x\r', 'ü' * 512, '\ud800', ValueError()])
def test_resolver_refusal_or_invalid_secret(chain, value):
    channel, directory, *_ = chain
    def resolve(_):
        if isinstance(value, Exception):
            raise value
        return value
    channel._resolve = resolve
    assert exchange(channel, directory) == b'X'


@pytest.mark.parametrize('cancel', ['close', 'reuse'])
def test_resolver_can_invalidate_route(chain, cancel):
    channel, directory, _, _, parents = chain
    def resolve(_):
        if cancel == 'close':
            channel.close()
        else:
            parents[os.getpid() + 4] = (1, 0)
        return 'synthetic'
    channel._resolve = resolve
    assert exchange(channel, directory) == b'X'


def test_real_ssh_process_chain(tmp_path):
    from tests.test_linked_ssh import lease_for
    from tests.test_proxyjump_route import Route
    with ExitStack() as stack:
        route = Route(tmp_path, stack, hops=2, aliases=True)
        route.config.chmod(0o600)
        for i in range(3):
            route.seed(i)
        lease = lease_for(route)
        wrapper = tmp_path / 'ask'
        # Same exec argv as the launcher. The helper receives no input packet.
        wrapper.write_text('#!/bin/sh\nexec ' + shlex.join(['/usr/bin/python3', '-I', str(auth._HELPER)]) + ' "$@"\n')
        wrapper.chmod(0o700)
        prompts = tuple(f"{node[2]}@{node[4]}'s password: " for node in route.nodes)
        calls = []
        def resolve(leg):
            calls.append(leg)
            return route.nodes[leg][3]
        channel = auth.Channel(lease.directory, os.stat(shutil.which('ssh')), prompts, resolve,
                               proxy_commands=lease.proxy_commands)
        stack.callback(channel.close)
        env = dict(os.environ, SSH_ASKPASS=str(wrapper), SSH_ASKPASS_REQUIRE='force',
                   OPHION_LINKED_OWNER=auth.owner_identity(),
                   OPHION_LINKED_SOCKET=str(lease.directory / 'auth.sock'), LC_ALL='C')
        proc = subprocess.Popen([*lease.argv, 'printf OPHION_ROUTE_OK'], env=env,
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                start_new_session=True)
        stack.callback(proc.wait, 3)
        stack.callback(proc.kill)
        # Allow a valid child to arrive before the VTE-equivalent PID callback.
        assert select.select([channel], [], [], 5)[0]
        channel.serve()
        assert calls == []
        assert channel.bind_root(proc.pid)
        deadline = time.monotonic() + 6
        while proc.poll() is None and time.monotonic() < deadline:
            if select.select([channel], [], [], .05)[0]:
                channel.serve()
        assert proc.poll() == 0 and calls == [0, 1, 2]
        assert proc.stdout.read() == b'OPHION_ROUTE_OK'
        proc.stdout.close()


def test_locked_store_allows_manual_but_cancelled_lookup_refuses(chain):
    channel, directory, calls, *_ = chain
    channel._resolve = calls.append
    assert exchange(channel, directory) == b'M'
    assert calls == [0]


def test_supported_probe_releases_noninheritable_pidfds(monkeypatch):
    assert auth.supported()
    seen = []
    def check(fd):
        seen.append(fd)
        assert not os.get_inheritable(fd)
        return True
    monkeypatch.setattr(auth, '_alive', check)
    assert auth.supported()
    assert len(seen) == 1
    with pytest.raises(OSError):
        os.fstat(seen[0])
    monkeypatch.setattr(auth, '_PEERPIDFD', -1)
    assert not auth.supported()


def test_serve_leaves_excess_requests_queued(attempt, monkeypatch):
    channel, directory, calls = attempt
    assert channel.bind_root(os.getpid())
    with ExitStack() as stack:
        peers = [stack.enter_context(connect(directory)) for _ in range(3)]
        monkeypatch.setattr(auth, '_BATCH', 2)
        channel.serve()
        assert [peer.recv(8) for peer in peers[:2]] == [b'X', b'X']
        assert not select.select(peers[2:], [], [], 0)[0]
        channel.serve()
        assert peers[2].recv(8) == b'X'
    assert not calls


@pytest.mark.parametrize('hint,manual', [('none', True), ('confirm', True), ('', False)])
def test_proc_environment_hints_are_veto_only(hint, manual):
    env = dict(os.environ, SSH_ASKPASS_PROMPT=hint)
    proc = subprocess.Popen(['/bin/cat'], stdin=subprocess.PIPE, env=env)
    with proc:
        try:
            assert auth._manual_hint(proc.pid) is manual
        finally:
            proc.stdin.close()


def test_dead_root_and_missing_peer_pidfd_refuse_before_resolution(chain, monkeypatch):
    channel, directory, calls, *_ = chain
    with monkeypatch.context() as context:
        context.setattr(auth, '_PEERPIDFD', -1)
        assert exchange(channel, directory) == b'X'
    with subprocess.Popen(['/bin/true']) as child:
        fd = os.pidfd_open(child.pid)
        try:
            child.wait()
            with monkeypatch.context() as context:
                context.setattr(channel, '_root', (*channel._root[:2], fd))
                assert exchange(channel, directory) == b'X'
            assert not calls
        finally:
            os.close(fd)


def test_reviewed_executable_identity_survives_path_replacement(tmp_path):
    program = tmp_path / 'ssh'
    program.write_bytes(b'old')
    reviewed = program.stat()
    program.rename(tmp_path / 'reviewed')
    program.write_bytes(b'replacement')
    with closing(auth.Channel(tmp_path, reviewed, (), lambda _: None)) as channel:
        assert channel._ssh is reviewed
        assert not os.path.samestat(channel._ssh, program.stat())
        with pytest.raises(ValueError, match='Unexpected executable'):
            auth._argv(os.getpid(), channel._ssh)


@pytest.mark.parametrize('attempt', ['no-commands'], indirect=True)
def test_unlisted_intermediary_denied_but_root_still_pinned(chain):
    channel, directory, calls, args, parents = chain
    assert exchange(channel, directory) == b'X'
    assert calls == []
    pid = os.getpid()
    parents[pid] = parents[pid + 3]
    args[pid][3] = b'destination'
    assert exchange(channel, directory) == b'Ssynthetic'
    assert calls == [2]


@pytest.mark.parametrize('hop', [0, 1])
@pytest.mark.parametrize('arg,replacement', [(0, b'ssh'), (3, b'-w'), (4, b'[example.invalid]:1'),
                                             (5, b'other-hop'), (6, b'extra')])
def test_intermediary_argv_must_match_all_bytes(chain, hop, arg, replacement):
    channel, directory, calls, args, _ = chain
    command = args[os.getpid() + 2 + hop]
    command[arg:arg + 1] = [replacement]
    assert exchange(channel, directory) == b'X'
    assert calls == []


def test_manual_socket_revoke_sweep_and_bound(chain, monkeypatch):
    channel, directory, calls, args, _ = chain
    args[os.getpid()][3] = b'manual prompt'
    monkeypatch.setattr(auth, '_MAX_MANUAL', 2)
    with ExitStack() as stack:
        first, second = [stack.enter_context(connect(directory)) for _ in range(2)]
        channel.serve()
        assert [peer.recv(1) for peer in (first, second)] == [b'M', b'M']
        assert not select.select([first, second], [], [], 0)[0]
        assert all(not os.get_inheritable(fd) for fd in channel._manual_peers)
        assert exchange(channel, directory) == b'X'

        first.close()
        third = stack.enter_context(connect(directory))
        channel.serve()
        assert third.recv(1) == b'M'
        assert not select.select([second, third], [], [], 0)[0]
        channel.close()
        assert second.recv(1) == third.recv(1) == b''
    assert not calls
