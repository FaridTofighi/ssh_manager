"""Recognize a bounded subset of OpenSSH portable V_10_0_P2 first-use questions.

sshconnect.c: check_host_key constructs the complete HOST_NEW/ASK question;
confirm accepts the displayed fingerprint verbatim. sshconnect2.c:
input_userauth_info_req prefixes every remote challenge with "(user@host) ".
The broker separately authenticates the executable, process and route leg.
"""
import ipaddress
import re
from typing import NamedTuple


class Challenge(NamedTuple):
    identity: str
    algorithm: str
    fingerprint: str


_HEADER = re.compile(
    rb"The authenticity of host '(?P<host>[A-Za-z0-9._:%\[\]-]{1,199}) "
    rb"\((?P<address>[A-Za-z0-9._:%\[\]-]{1,199}|<no hostip for proxy command>)\)' can't be established\."
)
_KEY = re.compile(
    rb"(?P<algorithm>RSA|ECDSA|ED25519|ECDSA-SK|ED25519-SK) key fingerprint is "
    rb"(?P<fingerprint>SHA256:[A-Za-z0-9+/]{42}[AEIMQUYcgkosw048])\."
)
_QUESTION = b"Are you sure you want to continue connecting (yes/no/[fingerprint])? "
_OTHER_NAME = re.compile(
    rb"    [A-Za-z0-9~/#_ .+-]{1,512}:[1-9][0-9]{0,9}: (?:[A-Za-z0-9._:%\[\],-]{1,255}|\[hashed name\])"
)
_ERROR = "Unsupported SSH host-key question. Review the host key before reconnecting."
_KBI = re.compile(rb"\([A-Za-z0-9._-]+@[A-Za-z0-9._:%\[\]-]+\) ")


def _identity(token: str, *, numeric: bool) -> bool:
    if token.startswith("["):
        port_pair = re.fullmatch(r"\[([^\[\]]+)\]:([1-9][0-9]{0,4})", token)
        if not port_pair or int(port_pair[2]) > 65535:
            return False
        token = port_pair[1]
    if not numeric and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9._-]*", token):
        return True
    try:
        ipaddress.ip_address(token)
    except ValueError:
        return False
    return True


def parse(prompt: bytes) -> Challenge | None:
    """Return a first-use request, None for other methods, or fail closed on ambiguous trust text."""
    if _KBI.match(prompt):
        return None
    lines = prompt.split(b"\n") if len(prompt) <= 8192 else []
    if 4 <= len(lines) <= 13 and lines[-1] == _QUESTION:
        header = _HEADER.fullmatch(lines[0])
        key = _KEY.fullmatch(lines[1])
        if header and key and _known_names(lines[2:-1]):
            host, address = (value.decode("ascii") for value in header.groups())
            if _identity(host, numeric=False) and (address == "<no hostip for proxy command>"
                                                   or _identity(address, numeric=True)):
                return Challenge(host, key["algorithm"].decode("ascii"), key["fingerprint"].decode("ascii"))
        raise ValueError(_ERROR)
    lower = prompt.lower()
    if any(marker in lower for marker in (
        b"authenticity of host", b"can't be established", b"key fingerprint is", b"continue connecting",
        b"please type 'yes'", b"remote host identification has changed",
        b"accept updated hostkeys?", b"revoked host key", b"marked as revoked", b"dns spoofing detected",
    )):
        raise ValueError(_ERROR)
    return None


def _known_names(lines: list[bytes]) -> bool:
    if lines == [b"This key is not known by any other names."]:
        return True
    if lines[0] != b"This host key is known by the following other names/addresses:":
        return False
    # other_hostkeys_message lists up to eight prior names. Verify the
    # grammar without retaining or displaying private Known Hosts paths.
    entries = lines[1:]
    if len(entries) == 9:
        if not re.fullmatch(rb"    \([1-9][0-9]{0,8} additional names omitted\)", entries[-1]):
            return False
        entries = entries[:-1]
    return 1 <= len(entries) <= 8 and all(_OTHER_NAME.fullmatch(row) for row in entries)
