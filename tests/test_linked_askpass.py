"""Exercise the standalone helper over real Unix packets and a controlling tty."""

import os
import select
import signal
import socket
import subprocess
import tempfile
import termios
import time
from contextlib import contextmanager
from pathlib import Path

import pytest


SCRIPT = str(Path(__file__).resolve().parents[1] / "ophion" / "linked_askpass.py")
PYTHON = "/usr/bin/python3"
LAUNCH = """
import fcntl, os, sys, termios
fd = int(sys.argv[1])
fcntl.ioctl(fd, termios.TIOCSCTTY, 0)
os.close(fd)
os.execv(sys.executable, [sys.executable, "-I", *sys.argv[2:]])
"""

# Keep the controlling session and pty master alive when the synthetic SSH
# parent dies. The subreaper collects the orphan and returns its exit status.
SUPERVISE = """
import ctypes, os, sys
assert ctypes.CDLL(None).prctl(36, 1, 0, 0, 0) == 0  # PR_SET_CHILD_SUBREAPER
parent = os.fork()
if parent == 0:
    child = os.fork()
    if child == 0:
        os.execv(sys.executable, [sys.executable, "-I", *sys.argv[1:]])
    os.waitpid(child, 0)
    os._exit(0)
print(parent, flush=True)
os.waitpid(parent, 0)
_, status = os.wait()
sys.exit(os.waitstatus_to_exitcode(status))
"""


def owner_tag(pid):
    start = Path(f"/proc/{pid}/stat").read_bytes().rsplit(b") ", 1)[1].split()[19]
    return f"{pid}:{int(start)}"


@contextmanager
def helper(locator, owner, prompt, hint="", with_tty=False, supervise=False):
    env = {"OPHION_LINKED_SOCKET": locator}
    if owner is not None:
        env["OPHION_LINKED_OWNER"] = owner
    if hint:
        env["SSH_ASKPASS_PROMPT"] = hint
    command = [PYTHON, "-I", SCRIPT, prompt]
    master, slave = os.openpty()
    try:
        if with_tty:
            command = [PYTHON, "-I", "-c", LAUNCH, str(slave)]
            if supervise:
                command.extend(["-c", SUPERVISE])
            command.extend([SCRIPT, prompt])
        with subprocess.Popen(
            command, env=env, start_new_session=True, pass_fds=(slave,) if with_tty else (),
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        ) as process:
            try:
                # This tempting answer must never supply input to the helper.
                process.stdin.write(b"yes\n")
                process.stdin.flush()
                yield process, master, slave
            finally:
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=3)
    finally:
        os.close(master)
        os.close(slave)


@contextmanager
def request(packet, prompt="Synthetic prompt? ", hint="", with_tty=False, supervise=False):
    with tempfile.TemporaryDirectory() as directory, socket.socket(
        socket.AF_UNIX, socket.SOCK_SEQPACKET
    ) as broker:
        locator = directory + "/broker"
        broker.bind(locator)
        broker.listen(1)
        broker.settimeout(3)
        with helper(locator, owner_tag(os.getpid()), prompt, hint, with_tty, supervise) as child:
            with broker.accept()[0] as peer:
                peer.setblocking(False)
                with pytest.raises(BlockingIOError):
                    peer.recv(1)
                if packet is not None:
                    peer.sendall(packet)
                if packet == b"M" or (packet and packet.startswith(b"T")):
                    yield child
                    return
            yield child


def finish(process, success, output=b""):
    stdout, stderr = process.communicate(timeout=3)
    assert (process.returncode == 0) == success
    assert stdout == output
    assert stderr == b""


def read_until(master, marker):
    end = time.monotonic() + 3
    data = b""
    while marker not in data:
        assert select.select([master], [], [], max(0, end - time.monotonic()))[0]
        data += os.read(master, 4096)
    return data


@pytest.mark.parametrize("value", [b" leading and trailing ", "synthetic-é".encode(), b"p" * 1023])
def test_one_packet_one_stdout_reply(value):
    with request(b"S" + value) as (process, _, _):
        finish(process, True, value)


@pytest.mark.parametrize("packet", [
    None, b"X", b"", b"S", b"Mextra", b"?yes", b"Sbad\xff", b"Sbad\x00tail", b"Sline\nbreak",
    b"Sline\rbreak", b"S" + b"p" * 1024,
])
def test_refusal_eof_and_malformed_packets(packet):
    with request(packet) as (process, _, _):
        finish(process, False)


@pytest.mark.parametrize("hint", ["none", "confirm"])
def test_hint_never_releases_broker_secret(hint):
    with request(b"Ssynthetic", hint=hint) as (process, _, _):
        finish(process, False)


@pytest.mark.parametrize("hint", ["", "none", "confirm"])
def test_absent_controlling_tty_declines_even_with_stdin(hint):
    with request(b"M", hint=hint) as (process, _, _):
        finish(process, False)


def test_notification_is_sanitized_and_needs_no_reply():
    prompt = "First\nSecond\r\t\x1b[31m\x07\x9b\u202e à"
    with request(b"M", prompt, "none", True) as (process, master, _):
        finish(process, True)
        rendered = read_until(master, "à".encode())
        assert rendered == "First\r\nSecond\\r\\t\\x1b[31m\\x07\\x9b\\u202e à\r\n".encode()


@pytest.mark.parametrize(("prompt", "hint", "line", "output"), [
    ("Password: ", "", b"  synthetic \t", b"  synthetic \t"),
    ("Verification code: ", "", b"123456", b"123456"),
    ("Enter passphrase: ", "", b"synthetic passphrase", b"synthetic passphrase"),
    ("Allow operation?", "confirm", b"YES", b"yes"),
    ("Allow operation?", "confirm", b"", None),
    ("Allow operation?", "confirm", b"no", None),
    ("Allow operation?", "confirm", b"synthetic-password", None),
])
def test_manual_input_only_from_hidden_tty(prompt, hint, line, output):
    with request(b"M", prompt, hint, True) as (process, master, slave):
        marker = b"[yes/no] " if hint == "confirm" else prompt.encode()
        read_until(master, marker)
        assert not (termios.tcgetattr(slave)[3] & termios.ECHO)
        os.write(master, line + b"\r")
        finish(process, output is not None, output or b"")
        assert read_until(master, b"\n") == b"\r\n"
        assert termios.tcgetattr(slave)[3] & termios.ECHO


@pytest.mark.parametrize("cancel", [signal.SIGTERM, signal.SIGHUP, b"\x03", b"\x04"])
def test_cancel_restores_all_tty_settings(cancel, monkeypatch):
    original = os.openpty
    before = []

    def open_tty():
        master, slave = original()
        # Exercise an already noncanonical terminal, as well as echo restoration.
        settings = termios.tcgetattr(slave)
        settings[3] &= ~termios.ICANON
        termios.tcsetattr(slave, termios.TCSANOW, settings)
        before.append(termios.tcgetattr(slave))
        return master, slave

    monkeypatch.setattr(os, "openpty", open_tty)
    with request(b"M", "Type answer: ", with_tty=True) as (process, master, slave):
        read_until(master, b"Type answer: ")
        if isinstance(cancel, bytes):
            os.write(master, cancel)
        else:
            os.kill(process.pid, cancel)
        finish(process, False)
        assert termios.tcgetattr(slave) == before[0]


def test_parent_death_cancels_waiting_reader_with_session_still_alive():
    with request(b"M", with_tty=True, supervise=True) as (process, master, slave):
        read_until(master, b"Synthetic prompt? ")
        assert not termios.tcgetattr(slave)[3] & termios.ECHO
        assert select.select([process.stdout], [], [], 3)[0]
        parent = int(process.stdout.readline())
        os.kill(parent, signal.SIGKILL)
        finish(process, False)
        assert termios.tcgetattr(slave)[3] & termios.ECHO


@contextmanager
def sibling_listener():
    # listen() sets the server credentials. Keep an independent copy of the
    # socket so the tests can queue packets and keep it open across owner exit.
    listen = """
import socket, sys
sock = socket.socket(fileno=int(sys.argv[1]))
sock.listen(1)
print("ready", flush=True)
sys.stdin.buffer.read()
"""
    with tempfile.TemporaryDirectory() as directory, socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as broker:
        locator = directory + "/broker"
        broker.bind(locator)
        broker.settimeout(3)
        with subprocess.Popen(
            [PYTHON, "-I", "-c", listen, str(broker.fileno())], pass_fds=(broker.fileno(),),
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        ) as owner:
            try:
                assert select.select([owner.stdout], [], [], 3)[0]
                assert owner.stdout.readline() == b"ready\n"
                yield locator, broker, owner
            finally:
                owner.kill()
                owner.wait(timeout=3)


@pytest.mark.parametrize("packet", [b"Ssynthetic", b"M"])
@pytest.mark.parametrize("identity", ["different-process", "stale-start", "pid-only", "missing"])
def test_public_socket_requires_exact_live_owner(identity, packet):
    with sibling_listener() as (locator, broker, owner):
        tag = owner_tag(owner.pid)
        expected = {
            "different-process": owner_tag(os.getpid()),
            "stale-start": f"{owner.pid}:{int(tag.split(':')[1]) + 1}",
            "pid-only": str(owner.pid),
            "missing": None,
        }[identity]
        with helper(locator, expected, "Untrusted prompt? ", with_tty=True) as (process, master, slave):
            with broker.accept()[0] as peer:
                try:
                    peer.sendall(packet)
                except BrokenPipeError:
                    pass  # The helper already rejected the listener.
                finish(process, False)
            assert not select.select([master], [], [], 0)[0]
            assert termios.tcgetattr(slave)[3] & termios.ECHO


@pytest.mark.parametrize("packet", [b"Ssynthetic", b"M"])
def test_dead_owner_cannot_authorize_already_queued_packet(packet):
    with sibling_listener() as (locator, broker, owner):
        with helper(locator, owner_tag(owner.pid), "Stale prompt? ", with_tty=True) as (process, master, slave):
            with broker.accept()[0] as peer:
                process.send_signal(signal.SIGSTOP)
                _, status = os.waitpid(process.pid, os.WUNTRACED)
                assert os.WIFSTOPPED(status)
                peer.sendall(packet)
                owner.kill()
                owner.wait(timeout=3)
                process.send_signal(signal.SIGCONT)
                finish(process, False)
                assert not select.select([master], [], [], 0)[0]
                assert termios.tcgetattr(slave)[3] & termios.ECHO


@pytest.mark.parametrize("pending_answer", [False, True])
def test_owner_exit_cancels_manual_input_with_ssh_and_socket_still_alive(pending_answer):
    with sibling_listener() as (locator, broker, owner):
        with helper(locator, owner_tag(owner.pid), "Manual reply? ", with_tty=True) as (process, master, slave):
            saved = termios.tcgetattr(slave)
            with broker.accept()[0] as peer:
                peer.sendall(b"M")
                read_until(master, b"Manual reply? ")
                assert not termios.tcgetattr(slave)[3] & termios.ECHO
                if pending_answer:
                    process.send_signal(signal.SIGSTOP)
                    _, status = os.waitpid(process.pid, os.WUNTRACED)
                    assert os.WIFSTOPPED(status)
                    os.write(master, b"synthetic answer\n")
                owner.kill()
                owner.wait(timeout=3)
                if pending_answer:
                    process.send_signal(signal.SIGCONT)
                finish(process, False)
                assert termios.tcgetattr(slave) == saved


@pytest.mark.parametrize("revocation", ["close", "eof", "packet"])
@pytest.mark.parametrize("queued_input", [b"", b"synthetic fragment", b"synthetic reply\n"])
def test_manual_revocation_flushes_hidden_input_and_restores_tty(revocation, queued_input):
    with sibling_listener() as (locator, broker, owner):
        with helper(locator, owner_tag(owner.pid), "Manual reply? ", with_tty=True) as (process, master, slave):
            saved = termios.tcgetattr(slave)
            with broker.accept()[0] as peer:
                peer.sendall(b"M")
                read_until(master, b"Manual reply? ")
                assert not termios.tcgetattr(slave)[3] & termios.ECHO
                if queued_input:
                    process.send_signal(signal.SIGSTOP)
                    _, status = os.waitpid(process.pid, os.WUNTRACED)
                    assert os.WIFSTOPPED(status)
                    os.write(master, queued_input)
                if revocation == "close":
                    peer.close()
                elif revocation == "eof":
                    peer.shutdown(socket.SHUT_WR)
                else:
                    peer.sendall(b"unexpected")
                if queued_input:
                    process.send_signal(signal.SIGCONT)
                finish(process, False)
                assert owner.poll() is None
                assert termios.tcgetattr(slave) == saved
                assert not select.select([slave], [], [], 0)[0]
                # A canonical tty can hide an unterminated fragment until the
                # next newline. Only the new line may reach the next reader.
                session_input = b"next session line\n"
                os.write(master, session_input)
                assert select.select([slave], [], [], 1)[0]
                assert os.read(slave, 1024) == session_input


def test_revocation_after_tty_read_vetoes_stdout(monkeypatch, capfdbinary):
    from ophion import linked_askpass

    master, slave = os.openpty()
    owner_fd = os.pidfd_open(os.getpid())
    helper_peer, broker_peer = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    try:
        saved = termios.tcgetattr(slave)
        set_attrs = termios.tcsetattr

        def set_attrs_and_revoke(fd, when, attrs):
            set_attrs(fd, when, attrs)
            if attrs == saved:
                # The helper has already read the line and flushed the tty.
                broker_peer.close()
            else:
                os.write(master, b"synthetic manual reply\n")

        def open_tty(path, mode, buffering):
            assert path == "/dev/tty"
            return os.fdopen(os.dup(slave), mode, buffering)

        monkeypatch.setattr(linked_askpass, "open", open_tty, raising=False)
        monkeypatch.setattr(os, "tcgetpgrp", lambda fd: os.getpgrp())
        monkeypatch.setattr(termios, "tcsetattr", set_attrs_and_revoke)
        with pytest.raises(InterruptedError):
            linked_askpass._manual("Manual reply? ", "", owner_fd, helper_peer.fileno())
        assert capfdbinary.readouterr() == (b"", b"")
        assert termios.tcgetattr(slave) == saved
    finally:
        broker_peer.close()
        helper_peer.close()
        os.close(owner_fd)
        os.close(slave)
        os.close(master)


@pytest.mark.parametrize(("hint", "packet", "success"), [
    ("", "exact", True), ("", "different", False), ("", "trailing", False), ("", "yes", False),
    ("", "manual", False), ("", "secret", False), ("", "reject", False), ("", "eof", False),
    ("confirm", "exact", False), ("none", "exact", False),
])
def test_native_trust_is_exact_fingerprint_or_refusal(hint, packet, success):
    from tests.test_ssh_trust_prompt import FP, PROMPT

    fp = FP.encode()
    response = {"exact": b"T" + fp, "different": b"T" + fp[:-1] + b"8", "trailing": b"T" + fp + b"\n",
                "yes": b"Tyes", "manual": b"M", "secret": b"Ssynthetic", "reject": b"X", "eof": None}[packet]
    with request(response, PROMPT, hint, with_tty=True) as (process, master, _):
        finish(process, success, fp if success else b"")
        assert not select.select([master], [], [], 0)[0]


@pytest.mark.parametrize("prompt", [
    "Continue connecting (yes/no/[fingerprint])? ", "Please type 'yes', 'no' or the fingerprint: ",
    "WARNING: REVOKED HOST KEY DETECTED!", "WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED!",
])
def test_partial_or_forbidden_trust_text_never_falls_back_to_manual(prompt):
    with request(b"M", prompt, with_tty=True) as (process, master, _):
        finish(process, False)
        assert not select.select([master], [], [], 0)[0]


@pytest.mark.parametrize("method", ["kbi", "password", "passphrase"])
def test_trust_response_never_answers_another_authentication_method(method):
    from tests.test_ssh_trust_prompt import FP, PROMPT

    prompt = {"kbi": "(user@host) " + PROMPT, "password": "user@host's password: ",
              "passphrase": "Enter passphrase for key 'example': "}[method]
    with request(b"T" + FP.encode(), prompt, with_tty=True) as (process, master, _):
        finish(process, False)
        assert not select.select([master], [], [], 0)[0]


def test_decision_wait_times_out_without_consuming_input():
    from ophion import linked_askpass

    assert linked_askpass._DECISION_TIMEOUT_MS == 300_000
    read_fd, write_fd = os.pipe()
    try:
        with pytest.raises(TimeoutError):
            linked_askpass._while_active(wait_for=read_fd, timeout_ms=1)
    finally:
        os.close(read_fd)
        os.close(write_fd)


@pytest.mark.parametrize("event", ["eof", "second-packet"])
def test_revocation_after_queued_trust_decision_vetoes_reply(event):
    from tests.test_ssh_trust_prompt import FP, PROMPT

    with sibling_listener() as (locator, broker, owner):
        with helper(locator, owner_tag(owner.pid), PROMPT, with_tty=True) as (process, master, _):
            with broker.accept()[0] as peer:
                process.send_signal(signal.SIGSTOP)
                _, status = os.waitpid(process.pid, os.WUNTRACED)
                assert os.WIFSTOPPED(status)
                peer.sendall(b"T" + FP.encode())
                if event == "eof":
                    peer.shutdown(socket.SHUT_WR)
                else:
                    peer.sendall(b"unexpected")
                process.send_signal(signal.SIGCONT)
                finish(process, False)
                assert not select.select([master], [], [], 0)[0]
