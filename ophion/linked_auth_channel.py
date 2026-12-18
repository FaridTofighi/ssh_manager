"""Owner-thread, attempt-local Linux socket for linked OpenSSH askpass helpers.

The caller supplies method-safe prompts and owns cancellation and credential
policy. No bytes received from the socket participate in authorization.
"""
from __future__ import annotations

from collections.abc import Callable
from contextlib import ExitStack, contextmanager
import os
from pathlib import Path
import select
import signal
import socket
import stat
import struct
import sys

_HELPER = Path(__file__).resolve().with_name('linked_askpass.py')
_CREDENTIALS = struct.Struct('3i')
# Linux asm-generic/socket.h. Older Python builds lack the symbolic name.
_PEERPIDFD = getattr(socket, 'SO_PEERPIDFD', 77)
_BATCH = 8
_MAX_MANUAL = 32
_MAX_SECRET = 1023


def _alive(fd: int) -> bool:
    poll = select.poll()
    poll.register(fd, select.POLLIN)
    return not poll.poll(0)


@contextmanager
def _peer_pidfd(peer: socket.socket):
    fd = peer.getsockopt(socket.SOL_SOCKET, _PEERPIDFD)
    try:
        os.set_inheritable(fd, False)
        yield fd
    finally:
        os.close(fd)


def supported() -> bool:
    """Probe the kernel in the preparation worker before enabling askpass."""
    if sys.platform != 'linux' or not hasattr(os, 'pidfd_open') or not hasattr(signal, 'pidfd_send_signal'):
        return False
    try:
        left, right = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        with left, right, _peer_pidfd(left) as fd:
            info = Path(f'/proc/self/fdinfo/{fd}').read_bytes().splitlines()
            return f'Pid:\t{os.getpid()}'.encode() in info and _alive(fd)
    except OSError:
        return False


def _identity(pid: int) -> tuple[int, int]:
    # comm may contain spaces and parentheses. Field 22 is starttime.
    fields = (Path('/proc') / str(pid) / 'stat').read_bytes().rsplit(b') ', 1)[1].split()
    if fields[0] in (b'Z', b'X', b'x'):
        raise ValueError('Exited process')
    return int(fields[1]), int(fields[19])


def _argv(pid: int, executable: os.stat_result) -> list[bytes]:
    proc = Path('/proc') / str(pid)
    if not os.path.samestat((proc / 'exe').stat(), executable):
        raise ValueError('Unexpected executable')
    with (proc / 'cmdline').open('rb') as stream:
        data = stream.read(131073)
    if len(data) > 131072 or not data.endswith(b'\0'):
        raise ValueError('Invalid process arguments')
    return data[:-1].split(b'\0')


def owner_identity() -> str:
    """Public locator checked against the kernel-reported listener in askpass."""
    pid = os.getpid()
    return f'{pid}:{_identity(pid)[1]}'


def _manual_hint(pid: int) -> bool:
    # Inspect only after process authorization. A hint can veto a credential
    # lookup, never authorize one. The resolver owns the SSH method boundary.
    with (Path('/proc') / str(pid) / 'environ').open('rb') as stream:
        data = stream.read(131073)
    if len(data) > 131072:
        raise ValueError('Oversize helper environment')
    name = b'SSH_ASKPASS_PROMPT='
    return any(entry.startswith(name) and entry != name for entry in data.split(b'\0'))


class Channel:
    """Bind once from the VTE spawn callback. Call serve on listener readiness."""

    def __init__(self, directory: Path, ssh: str | os.stat_result, prompts: tuple[str | None, ...],
                 resolve: Callable[[int], str | None], *,
                 proxy_commands: tuple[tuple[str, ...], ...] = ()) -> None:
        directory = directory.absolute()
        info = directory.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise ValueError('Private attempt directory required')
        self._ssh = ssh if isinstance(ssh, os.stat_result) else os.stat(ssh)
        self._python = os.stat(sys.executable)
        self._interpreters = {os.fsencode(sys.executable), os.fsencode(Path(sys.executable).resolve())}
        # A system shebang can launch the same interpreter as a venv.
        if os.path.exists('/usr/bin/python3') and os.path.samestat(os.stat('/usr/bin/python3'), self._python):
            self._interpreters.add(b'/usr/bin/python3')
        self._legs = {os.fsencode(directory / f'leg-{i}.conf'): i for i in range(len(prompts))}
        self._proxy_commands = tuple(tuple(map(os.fsencode, cmd)) for cmd in proxy_commands)
        self._manual_peers: dict[int, socket.socket] = {}
        self._prompts = tuple(p.encode() if p else None for p in prompts)
        self._resolve: Callable[[int], str | None] | None = resolve
        self._used: set[int] = set()
        self._root: tuple[int, int, int] | None = None  # pid, starttime, pidfd
        self._path = directory / 'auth.sock'
        self._bound: os.stat_result | None = None
        self._socket = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        try:
            self._socket.setblocking(False)
            self._socket.bind(str(self._path))
            self._bound = self._path.lstat()
            self._path.chmod(0o600)
            self._socket.listen(_BATCH)
        except BaseException:
            self.close()
            raise

    def fileno(self) -> int:
        return self._socket.fileno()

    def stop_bound_child(self) -> bool:
        """Signal the original VTE child even if its numeric PID has since been reused."""
        if self._root is None:
            return False
        try:
            signal.pidfd_send_signal(self._root[2], signal.SIGTERM)
        except ProcessLookupError:
            pass  # Its exit is already pending in the terminal lifecycle.
        return True

    def bind_root(self, pid: int) -> bool:
        """Pin the spawned child, even if its exec of OpenSSH is still pending."""
        if self.fileno() < 0:
            raise ValueError('Closed auth channel')
        if self._root is not None:
            if self._root[0] == pid and _alive(self._root[2]):
                return True
            self.close()
            raise ValueError('Stale root binding')
        try:
            with ExitStack() as cleanup:
                fd = os.pidfd_open(pid)
                cleanup.callback(os.close, fd)
                os.set_inheritable(fd, False)
                _, start = _identity(pid)
                if not _alive(fd):
                    raise ValueError('Exited root')
                self._root = pid, start, fd
                cleanup.pop_all()
            return True
        except (OSError, IndexError, ValueError, OverflowError):
            self.close()
            raise ValueError('Invalid root binding') from None

    def _proof(self, pid: int) -> tuple[int, bytes]:
        args = _argv(pid, self._python)
        if (len(args) != 4 or args[0] not in self._interpreters or args[1] != b'-I'
                or args[2] != os.fsencode(_HELPER)):
            raise ValueError('Unexpected helper')
        prompt = args[3]
        parent, _ = _identity(pid)
        leg = None
        expected = None
        while self._root is not None:
            args = _argv(parent, self._ssh)
            # The destination can have sentinel -o options before -F.
            pos = 1
            while args[pos] == b'-o':
                pos += 2
            if args[pos] != b'-F' or args.count(b'-F') != 1:
                break
            index = self._legs.get(args[pos + 1])
            if index is None or (expected is not None and index != expected):
                break
            if leg is None:
                leg = index
            ppid, start = _identity(parent)
            root, root_start, fd = self._root
            if parent == root:
                if index == len(self._prompts) - 1 and start == root_start and _alive(fd):
                    return leg, prompt
                break
            if index >= len(self._proxy_commands) or tuple(args) != self._proxy_commands[index]:
                break
            parent, expected = ppid, index + 1
        raise ValueError('Invalid linked process chain')

    def _reply(self, peer: socket.socket) -> bytes:
        pid, uid, _ = _CREDENTIALS.unpack(peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _CREDENTIALS.size))
        if uid != os.geteuid() or pid <= 0:
            return b'X'
        with _peer_pidfd(peer) as fd:
            if not _alive(fd):
                return b'X'
            leg, prompt = self._proof(pid)
            if not _alive(fd):
                return b'X'
            if prompt != self._prompts[leg] or leg in self._used or _manual_hint(pid):
                return b'M'
            resolve = self._resolve
            if resolve is None or not _alive(fd) or self._root is None or not _alive(self._root[2]):
                return b'X'
            self._used.add(leg)  # Reserve before any potentially reentrant lookup.
            secret = resolve(leg)
            if (self._root is None or not _alive(fd)
                    or self._proof(pid) != (leg, prompt) or not _alive(fd)):
                return b'X'
            if secret is None:
                return b'M'
            if (not isinstance(secret, str) or not secret or len(secret) > _MAX_SECRET
                    or any(c in secret for c in '\0\r\n')):
                return b'X'
            encoded = secret.encode()
            return b'S' + encoded if len(encoded) <= _MAX_SECRET else b'X'

    def serve(self) -> None:
        """Drain a bounded batch. Early arrivals stay queued until root binding."""
        if self._manual_peers:
            events = select.poll()
            for fd in self._manual_peers:
                events.register(fd, select.POLLRDHUP)
            for fd, _ in events.poll(0):
                self._manual_peers.pop(fd).close()
        for _ in range(_BATCH):
            if self._root is None:
                return
            try:
                peer, _ = self._socket.accept()
            except BlockingIOError:
                return
            with peer:
                peer.setblocking(False)
                try:
                    packet = self._reply(peer)
                    if packet == b'M':
                        if len(self._manual_peers) >= _MAX_MANUAL:
                            packet = b'X'
                        else:
                            # EOF on this connection revokes the helper's tty wait.
                            held = peer.dup()
                            self._manual_peers[held.fileno()] = held
                except Exception:
                    # Procfs can change mid-inspection. A resolver exception may
                    # contain sensitive text and must never escape this boundary.
                    packet = b'X'
                try:
                    peer.send(packet)
                except OSError:
                    pass  # Disconnected or unavailable peer. Never retry a secret.

    def close(self) -> None:
        self._socket.close()
        for peer in self._manual_peers.values():
            peer.close()
        self._manual_peers.clear()
        self._resolve = None
        if self._root is not None:
            os.close(self._root[2])
            self._root = None
        if self._bound is not None:
            try:
                if os.path.samestat(self._bound, self._path.lstat()):
                    self._path.unlink()
            except FileNotFoundError:
                pass
            self._bound = None
