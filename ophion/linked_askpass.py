"""Isolated OpenSSH askpass entry point for a single linked-route request."""

import ctypes
import os
from pathlib import Path
from runpy import run_path
import select
import signal
import socket
import struct
import sys
import termios

if __package__:
    from .ssh_trust_prompt import parse as _trust_prompt
else:
    # python -I deliberately omits the script directory from sys.path. Load
    # only this installed, stdlib-only sibling from the helper's own location.
    _trust_prompt = run_path(str(Path(__file__).resolve().with_name("ssh_trust_prompt.py")))["parse"]

# OpenSSH's ssh_askpass reads at most 1023 bytes before adding its NUL.
_MAX_REPLY = 1023
_DECISION_TIMEOUT_MS = 300_000
_PEERPIDFD = getattr(socket, "SO_PEERPIDFD", 77)  # Linux asm-generic/socket.h
_CREDENTIALS = struct.Struct("iII")
_CANCEL_SIGNALS = (signal.SIGHUP, signal.SIGINT, signal.SIGQUIT, signal.SIGTERM, signal.SIGTSTP)


def _cancel(signum, frame):
    # Let the tty cleanup finish even if the process group is signalled again.
    signal.pthread_sigmask(signal.SIG_BLOCK, _CANCEL_SIGNALS)
    raise InterruptedError


def _watch_parent() -> bool:
    parent = os.getppid()
    if parent == 1:
        return False
    # Linux PR_SET_PDEATHSIG. Arm before requesting the broker's decision,
    # then check for a parent exit between getppid() and prctl().
    libc = ctypes.CDLL(None)
    if libc.prctl(1, signal.SIGTERM, 0, 0, 0) != 0:
        return False
    signal.pthread_sigmask(signal.SIG_UNBLOCK, (signal.SIGTERM,))
    return os.getppid() == parent


def _while_active(*guards: int, wait_for: int | None = None, timeout_ms: int | None = None) -> None:
    """Any event on a guard revokes the operation, even when input is ready."""
    events = select.poll()
    for fd in guards:
        events.register(fd, select.POLLIN | select.POLLRDHUP)
    if wait_for is not None:
        events.register(wait_for, select.POLLIN)
    ready = events.poll(0 if wait_for is None else timeout_ms)
    if wait_for is not None and not ready:
        raise TimeoutError
    for fd, _ in ready:
        if fd != wait_for:
            raise InterruptedError


def _manual(prompt: str, hint: str, owner_fd: int, peer_fd: int) -> int:
    rendered = "".join(c if c == "\n" or c.isprintable() else ascii(c)[1:-1] for c in prompt)
    with open("/dev/tty", "r+b", buffering=0) as tty:
        fd = tty.fileno()
        if os.tcgetpgrp(fd) != os.getpgrp():
            return 1
        if hint == "none":
            _while_active(owner_fd, peer_fd)
            tty.write((rendered + "\n").encode())
            return 0

        saved = termios.tcgetattr(fd)
        hidden = saved.copy()
        hidden[0] = (hidden[0] | termios.ICRNL) & ~(termios.IGNCR | termios.INLCR)
        hidden[3] = (hidden[3] | termios.ICANON | termios.ISIG) & ~(termios.ECHO | termios.ECHONL)
        if hint == "confirm":
            rendered += " [yes/no] "
        # Keep cancellation enabled during I/O, but never let it interrupt
        # restoring echo. TCSANOW also works when terminal output is paused.
        previous_mask = signal.pthread_sigmask(signal.SIG_BLOCK, _CANCEL_SIGNALS)
        try:
            _while_active(owner_fd, peer_fd)
            termios.tcflush(fd, termios.TCIFLUSH)
            termios.tcsetattr(fd, termios.TCSANOW, hidden)
            try:
                signal.pthread_sigmask(signal.SIG_SETMASK, previous_mask)
                _while_active(owner_fd, peer_fd)
                tty.write(rendered.encode())
                _while_active(owner_fd, peer_fd, wait_for=fd)
                # A concurrent tty reader or flush can consume readiness.
                # Fail closed if it did, instead of blocking past owner exit.
                os.set_blocking(fd, False)
                _while_active(owner_fd, peer_fd)
                line = os.read(fd, _MAX_REPLY + 1)
            finally:
                signal.pthread_sigmask(signal.SIG_BLOCK, _CANCEL_SIGNALS)
        finally:
            try:
                # Discard even a partial hidden reply before returning the tty.
                termios.tcflush(fd, termios.TCIFLUSH)
            finally:
                termios.tcsetattr(fd, termios.TCSANOW, saved)
                signal.pthread_sigmask(signal.SIG_SETMASK, previous_mask)
        tty.write(b"\n")

    if not line.endswith(b"\n") or b"\x00" in line or b"\r" in line:
        return 1
    reply = line[:-1]
    if hint == "confirm":
        # OpenSSH treats successful empty output as consent. Require an explicit yes.
        if reply.lower() != b"yes":
            return 1
        reply = b"yes"
    if not reply:
        return 1
    _while_active(owner_fd, peer_fd)
    return 0 if os.write(1, reply) == len(reply) else 1


def _answer(peer: socket.socket, owner_fd: int, hint: str) -> int:
    pid, uid, _ = _CREDENTIALS.unpack(peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _CREDENTIALS.size))
    if pid <= 0 or uid != os.geteuid():
        return 1
    _while_active(owner_fd)
    # The pidfd pins the listener. Compare the launcher's process birth time
    # as well, since the numeric PID could have been reused before connect().
    with open(f"/proc/{pid}/stat", "rb") as stat:
        start = stat.read().rsplit(b") ", 1)[1].split()[19].decode("ascii")
    if os.environ.get("OPHION_LINKED_OWNER") != f"{pid}:{start}":
        return 1
    _while_active(owner_fd, wait_for=peer.fileno(), timeout_ms=_DECISION_TIMEOUT_MS)
    packet, _, flags, _ = peer.recvmsg(_MAX_REPLY + 1)
    if flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC):
        return 1
    _while_active(owner_fd)
    challenge = _trust_prompt(os.fsencode(sys.argv[1]))
    if challenge is not None:
        fingerprint = challenge.fingerprint.encode("ascii")
        if hint or packet != b"T" + fingerprint:
            return 1
        _while_active(owner_fd, peer.fileno())
        return 0 if os.write(1, fingerprint) == len(fingerprint) else 1
    if packet == b"M":
        return _manual(sys.argv[1], hint, owner_fd, peer.fileno())
    if hint or not packet.startswith(b"S"):
        return 1
    secret = memoryview(packet)[1:]
    if not secret or any(c in (0, 10, 13) for c in secret):
        return 1
    # Reject invalid UTF-8 and values OpenSSH would silently truncate.
    str(secret, "utf-8", "strict")
    _while_active(owner_fd)
    return 0 if os.write(1, secret) == len(secret) else 1


def main() -> int:
    locator = os.environ.get("OPHION_LINKED_SOCKET")
    hint = os.environ.get("SSH_ASKPASS_PROMPT", "")
    if len(sys.argv) != 2 or not locator or hint not in ("", "none", "confirm"):
        return 1
    try:
        for sig in _CANCEL_SIGNALS:
            signal.signal(sig, _cancel)
        if not _watch_parent():
            return 1
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as peer:
            peer.connect(locator)
            owner_fd = peer.getsockopt(socket.SOL_SOCKET, _PEERPIDFD)
            try:
                os.set_inheritable(owner_fd, False)
                return _answer(peer, owner_fd, hint)
            finally:
                os.close(owner_fd)
    except (OSError, termios.error, ValueError, IndexError):
        return 1


if __name__ == "__main__":
    sys.exit(main())
