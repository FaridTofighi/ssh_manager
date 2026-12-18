"""Bound the native askpass operation to reviewed OpenSSH request semantics."""
from __future__ import annotations

import os
from pathlib import Path
import re
import subprocess

from .linked_auth_channel import supported


def password_client_supported(program: str) -> os.stat_result | None:
    """Check on the preparation worker. An unknown client retains native TTY auth."""
    if not supported():
        return None
    try:
        path = Path(program)
        info = path.stat()
        if path != Path('/usr/bin/ssh').resolve() or info.st_uid != 0 or info.st_mode & 0o022:
            return None
        version = subprocess.run([program, '-V'], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.PIPE, timeout=3, check=True)
        if (version.stderr.split(maxsplit=1)[0].rstrip(b',') == b'OpenSSH_10.0p2'
                and os.path.samestat(info, path.stat())):
            return info
    except (OSError, IndexError, subprocess.SubprocessError):
        pass
    return None


def password_prompt(options: dict[str, list[str]]) -> str | None:
    """Match the whole local userauth_passwd request, never terminal output.

    In portable 10.0p2 input_userauth_info_req always prepends '(' to a
    server challenge. Trust, key passphrase, PIN and password-change requests
    also have distinct client-controlled wording. Only restricted account
    and host strings are eligible. The IPC layer independently proves the
    helper's parent, executable and full SSH leg ancestry for this attempt.
    """
    if (options.get('stricthostkeychecking') not in (['true'], ['yes'], ['ask'])
            or options.get('batchmode') != ['no'] or options.get('passwordauthentication') != ['yes']):
        return None
    methods = options.get('preferredauthentications')
    if methods and 'password' not in methods[0].split(','):
        return None
    user = options['user'][0]
    host = options.get('hostkeyalias', options['hostname'])[0]
    if not re.fullmatch(r'[a-zA-Z0-9._-]+', user) or not re.fullmatch(r'[a-zA-Z0-9._:\[\]-]+', host):
        return None
    return f"{user}@{host}'s password: "
