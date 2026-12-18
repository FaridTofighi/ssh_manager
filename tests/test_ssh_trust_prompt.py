"""Local OpenSSH 10.0p2 askpass trust questions, independently of any terminal."""
import os
import subprocess
from contextlib import ExitStack

import pytest

from ophion.ssh_trust_prompt import Challenge, parse
from tests.test_proxyjump_route import Route, fingerprint


FP = "SHA256:tMLQTRnLmJhk1uxUC13cIkRqlCVXnCSP1j0oO5fsrN0"
PROMPT = (
    "The authenticity of host '[127.0.0.1]:2222 ([127.0.0.1]:2222)' can't be established.\n"
    f"ECDSA key fingerprint is {FP}.\n"
    "This key is not known by any other names.\n"
    "Are you sure you want to continue connecting (yes/no/[fingerprint])? "
)


@pytest.mark.parametrize(("host", "address"), [
    ("synthetic.example", "192.0.2.1"), ("[host.test]:2200", "[192.0.2.1]:2200"),
    ("2001:db8::1", "2001:db8::1"), ("[fe80::123%eth0]:2222", "[fe80::123%eth0]:2222"),
    ("synthetic-key-alias", "<no hostip for proxy command>"),
])
@pytest.mark.parametrize("algorithm", ["ED25519", "ECDSA", "RSA", "ED25519-SK", "ECDSA-SK"])
def test_exact_supported_question(host, address, algorithm):
    prompt = PROMPT.replace("[127.0.0.1]:2222 ([127.0.0.1]:2222)", f"{host} ({address})").replace("ECDSA", algorithm)
    assert parse(prompt.encode()) == Challenge(host, algorithm, FP)


@pytest.mark.parametrize("prompt", [
    PROMPT.rstrip(), PROMPT + "\n", PROMPT + " ", "\r" + PROMPT, PROMPT.replace("\n", "\r\n"),
    PROMPT.replace(FP, FP[:-1]), PROMPT.replace(FP, FP[:-1] + "1"), PROMPT.replace(FP, FP + "="),
    PROMPT.replace("ECDSA", "UNKNOWN"), PROMPT.replace("known by any other names", "other metadata"),
    PROMPT.replace("[127.0.0.1]:2222", "fake@host"), PROMPT.replace("2222", "65536"),
    PROMPT.replace("2222", "01"), PROMPT.replace("([127.0.0.1]:2222)", "(alias)"),
    PROMPT.replace("ECDSA", "\x1b[7mECDSA"), PROMPT.replace("ECDSA", "ECDSA\x00"),
    PROMPT.replace("ECDSA", "ECDSA\u202e"), PROMPT.replace("ECDSA", "x" * 3000),
    "WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED!", "WARNING: REVOKED HOST KEY DETECTED!",
    "Please type 'yes', 'no' or the fingerprint: ", "Are you sure you want to continue connecting (yes/no)? ",
    "Accept updated hostkeys? (yes/no): ",
    PROMPT.replace("established.", "established\nbut keys of different type are already known for this host."),
    PROMPT.replace("This key is", "Matching host key fingerprint found in DNS.\nThis key is"),
    PROMPT.replace("This key is", "+---[ECDSA 256]---+\n|       *         |\nThis key is"),
])
def test_unrepresentable_or_stale_trust_question_is_refused(prompt):
    with pytest.raises(ValueError, match=r"^Unsupported SSH host-key question\. Review the host key before reconnecting\.$"):
        parse(prompt.encode())


@pytest.mark.parametrize("prompt", [
    "(user@target.test) " + PROMPT, "(user@[::1]:22) " + PROMPT,
    "target@host's password: ", "Enter passphrase for key 'example': ",
    "Enter PIN for authenticator: ", "Touch the security key.", "Verification code: ",
])
def test_other_authentication_methods_cannot_become_a_challenge(prompt):
    assert parse(prompt.encode()) is None


@pytest.mark.parametrize("prior_name", [False, True])
def test_installed_openssh_passes_exact_first_use_argument(tmp_path, prior_name):
    # Capture the question from the actual helper argv and reject immediately.
    with ExitStack() as stack:
        route = Route(tmp_path, stack, hops=0)
        _, server, _, _, identity = route.nodes[-1]
        if prior_name:
            route.known.write_text("old-alias " + server.host_key.get_name() + " " + server.host_key.get_base64() + "\n")
        before = route.known.read_bytes() if route.known.exists() else None
        capture = tmp_path / "question"
        script = tmp_path / "askpass"
        script.write_text('#!/bin/sh\nprintf %s "$1" > "$CAPTURE"\nexit 1\n')
        script.chmod(0o700)
        result = subprocess.run(
            ["/usr/bin/ssh", "-F", str(route.config), "destination", "exit"],
            env=dict(os.environ, SSH_ASKPASS=str(script), SSH_ASKPASS_REQUIRE="force", LC_ALL="C", CAPTURE=str(capture)),
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=8,
        )
        assert result.returncode == 255
        prompt = capture.read_bytes()
        challenge = parse(prompt)
        assert challenge == Challenge(identity, "ECDSA", fingerprint(server.host_key))
        assert (b"following other names/addresses" in prompt) == prior_name
        assert "old-alias" not in repr(challenge) and str(tmp_path) not in repr(challenge)
        assert (route.known.read_bytes() if route.known.exists() else None) == before
        assert server.password_attempts == 0


@pytest.mark.parametrize(("entries", "valid"), [
    (["    ~/.ssh/known_hosts:2: [hashed name]"], True),
    (["    /file:1: old"] * 8 + ["    (23 additional names omitted)"], True),
    (["    /file:1: old"] * 9, False),
    (["    /file:1: old", "    (23 additional names omitted)"], False),
    (["    /file:1: old", "WARNING: changed key"], False),
    (["    /file:1: old\x1b[31m"], False),
    (["    /file:1: old\u202e"], False),
])
def test_prior_name_context_has_bounded_sanitized_grammar(entries, valid):
    context = "This host key is known by the following other names/addresses:\n" + "\n".join(entries)
    prompt = PROMPT.replace("This key is not known by any other names.", context).encode()
    if valid:
        assert parse(prompt) == Challenge("[127.0.0.1]:2222", "ECDSA", FP)
    else:
        with pytest.raises(ValueError):
            parse(prompt)
