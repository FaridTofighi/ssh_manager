"""Restricted explicit OpenSSH -J syntax and a local, non-connecting oracle."""
from __future__ import annotations

import re
import socket
import subprocess
from urllib.parse import unquote

from .config import HostEntry


_ERROR = 'Invalid or unsafe explicit Manual ProxyJump route.'


def parse_chain(chain: str) -> tuple[HostEntry, ...]:
    """Preserve aliases and explicit user/port; never assign Inventory identities."""
    if (not chain or len(chain) > 8192 or len(chain.split(',')) > 16
            or not re.fullmatch(r'[a-zA-Z0-9._:@\[\]/%,+-]+', chain)):
        raise ValueError(_ERROR)
    hosts = []
    for item in chain.split(','):
        if item.lower() == 'none':
            raise ValueError(_ERROR)
        uri = item.startswith('ssh://')
        text = item[6:] if uri else item
        if uri and text.endswith('/'):
            text = text[:-1]
        if '/' in text:
            raise ValueError(_ERROR)
        user, separator, address = text.rpartition('@')
        if not separator:
            address = text
        if uri:
            if re.search(r'%(?![a-fA-F0-9]{2})', user):
                raise ValueError(_ERROR)
            user = unquote(user, errors='strict')
        match = re.fullmatch(r'(\[[a-zA-Z0-9:._-]+\]|[a-zA-Z0-9._-]+)(?::([a-zA-Z0-9-]*))?', address)
        if not match or (separator and (not user or not re.fullmatch(r'[a-zA-Z0-9._-]+', user))):
            raise ValueError(_ERROR)
        alias, port = match.groups()
        alias = alias.removeprefix('[').removesuffix(']')
        if alias.startswith('-') or user.startswith('-'):
            raise ValueError(_ERROR)
        options = {'User': user} if separator else {}
        if port:
            try:
                number = int(port) if port.isdecimal() else socket.getservbyname(port, 'tcp')
            except (ValueError, OSError):
                raise ValueError(_ERROR) from None
            if not 1 <= number <= 65535:
                raise ValueError(_ERROR)
            options['Port'] = str(number)
        hosts.append(HostEntry(alias, options=options))
    return tuple(hosts)


def validate_native(program: str, config: str, chain: str, target: str) -> None:
    """Use only /dev/null or the caller's restricted private config, never raw config."""
    result = subprocess.run([program, '-G', '-F', config, '-J', chain, target],
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, timeout=10)
    if result.returncode:
        raise ValueError(_ERROR)
