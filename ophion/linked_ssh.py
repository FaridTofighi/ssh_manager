"""Private native OpenSSH route leases for validated Inventory links (no GTK).

Each leg retains its original command target and its own options. Unsupported
configuration is rejected before invoking ssh; no trust or authentication policy
is synthesized. Keep the lease alive until every child using it has exited.
"""
from __future__ import annotations

import glob
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import stat
import tempfile
from typing import Callable, Sequence

from .config import HostEntry, split_config_directive
from .ssh_command import build_ssh_command
from .transfer.settings import TransferSettings


class LinkedSSHError(ValueError):
    """A linked route could not preserve its configuration safely."""


_MAX_CONFIG_FILES = 128
_MAX_CONFIG_BYTES = 4 * 1024 * 1024
_MAX_FILE_BYTES = 1024 * 1024


class _Preparation:
    def __init__(self, cancelled: Callable[[], bool] | None) -> None:
        self.cancelled = cancelled
        self.files = 0
        self.bytes = 0

    def check(self) -> None:
        if self.cancelled is not None and self.cancelled():
            raise LinkedSSHError('Linked-route preparation was cancelled.')

    def read(self, path: Path) -> str:
        self.check()
        self.files += 1
        if self.files > _MAX_CONFIG_FILES:
            raise LinkedSSHError('Too many expanded SSH configuration files.')
        # Opening a FIFO must not wait for a writer before checking its type.
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK), 'rb') as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid not in (0, os.getuid()) or info.st_mode & 0o022:
                raise LinkedSSHError('Unsafe ownership or permissions on SSH configuration.')
            raw = stream.read(min(_MAX_FILE_BYTES, _MAX_CONFIG_BYTES - self.bytes) + 1)
        self.bytes += len(raw)
        if len(raw) > _MAX_FILE_BYTES or self.bytes > _MAX_CONFIG_BYTES:
            raise LinkedSSHError('Expanded SSH configuration exceeds the byte limit.')
        self.check()
        return raw.decode('utf-8')


# Deliberately bounded: no Match exec, commands, forwarding, multiplexing or
# canonical second pass. Unknown directives fail closed rather than disappearing.
_ALLOWED = frozenset('''host hostname user port addressfamily bindaddress bindinterface
identityfile certificatefile identityagent identitiesonly pubkeyauthentication
passwordauthentication kbdinteractiveauthentication preferredauthentications
hostbasedauthentication gssapiauthentication batchmode numberofpasswordprompts
stricthostkeychecking userknownhostsfile globalknownhostsfile hashknownhosts
checkhostip hostkeyalias hostkeyalgorithms revokedhostkeys verifyhostkeydns
updatehostkeys fingerprintHash visualhostkey casignaturealgorithms
pubkeyacceptedalgorithms hostbasedacceptedalgorithms requiredrsasize
ciphers macs kexalgorithms compression connecttimeout connectionattempts
serveraliveinterval serveralivecountmax tcpkeepalive loglevel rekeylimit
ipqos escapechar requesttty sendenv setenv addkeystoagent securitykeyprovider
proxycommand proxyjump proxyusefdpass forwardx11 forwardagent tunnel permitlocalcommand canonicalizehostname controlmaster controlpath controlpersist'''.lower().split())
_INERT = {'forwardx11': {'no', 'false'}, 'forwardagent': {'no', 'false'},
          'tunnel': {'no', 'false'}, 'permitlocalcommand': {'no', 'false'},
          'canonicalizehostname': {'no', 'false'}, 'controlmaster': {'no', 'false'},
          'controlpath': {'none'}, 'controlpersist': {'no', 'false', '0'}}
_APP = frozenset('tags tag environment owner service notes credential_id default_session_profile_id '
                 'session_profile_id permissions'.split())


def _checked_line(line: str) -> None:
    key, value = split_config_directive(line)
    if not key or key.startswith('#'):
        return
    key = key.lower()
    if key not in _ALLOWED or value is None:
        raise LinkedSSHError('Unsupported SSH configuration in linked route.')
    if key in _INERT and value.strip().lower() not in _INERT[key]:
        raise LinkedSSHError('Existing route, canonicalization or multiplexing conflicts with linked route.')
    if key == 'sendenv' and any(item not in {'LANG', 'LC_*', 'TERM', 'COLORTERM', 'NO_COLOR'}
                                 for item in value.split()):
        raise LinkedSSHError('Unsupported environment forwarding in linked route.')
    if key == 'permitlocalcommand':
        raise LinkedSSHError('Explicit local-command policy is incompatible with the authentication sentinel.')
    if key == 'identityagent':
        parts = shlex.split(value)
        if len(parts) != 1 or (parts[0] != 'none' and (not parts[0].startswith('/')
                or any(c in parts[0] for c in '$%~'))):
            raise LinkedSSHError('Dynamic identity-agent configuration is unsupported.')
    if key in {'setenv', 'securitykeyprovider'}:
        raise LinkedSSHError('Environment or provider directives are unsupported in linked routes.')


def _snapshot(path: Path, include_root: Path, directory: Path, preparation: _Preparation,
              seen: tuple[Path, ...] = ()) -> str:
    preparation.check()
    if not path.exists():
        return ''
    resolved = path.resolve()
    if resolved in seen or len(seen) >= 16:
        raise LinkedSSHError('Recursive SSH configuration includes are unsupported.')
    try:
        source = preparation.read(path)
    except (OSError, UnicodeError):
        raise LinkedSSHError('Could not read linked-route SSH configuration.') from None
    if any(ord(c) < 32 and c not in '\n\t' for c in source):
        raise LinkedSSHError('Invalid linked-route SSH configuration.')
    result = []
    for line in source.splitlines():
        preparation.check()
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        # Do not copy comments or guess OpenSSH quoting/escape semantics.
        if '#' in line:
            raise LinkedSSHError('Inline comment or hash syntax is unsupported in linked configurations.')
        key, value = split_config_directive(line)
        if key.lower() in {'proxycommand', 'proxyjump'} and (value or '').lower() != 'none':
            # Retain native conditional/first-value selection without copying
            # arbitrary commands or their potentially secret arguments.
            line = ('ProxyCommand /usr/bin/false' if key.lower() == 'proxycommand'
                    else 'ProxyJump ophion-linked-conflict.invalid')
        if key.lower() == 'include':
            try:
                patterns = shlex.split(value or '', comments=True)
            except ValueError:
                raise LinkedSSHError('Invalid SSH Include directive.') from None
            for pattern in patterns:
                preparation.check()
                if '%' in pattern or '$' in pattern:
                    raise LinkedSSHError('Dynamic SSH Include paths are unsupported.')
                expanded = Path(pattern).expanduser()
                if not expanded.is_absolute():
                    expanded = include_root / expanded
                matches = []
                for match in glob.iglob(str(expanded)):
                    preparation.check()
                    matches.append(match)
                    if len(matches) > _MAX_CONFIG_FILES - preparation.files:
                        raise LinkedSSHError('Too many expanded SSH configuration files.')
                for match in sorted(matches):
                    nested = _snapshot(Path(match), include_root, directory, preparation, (*seen, resolved))
                    preparation.check()
                    fd, name = tempfile.mkstemp(prefix='include-', suffix='.conf', dir=directory)
                    with os.fdopen(fd, 'w', encoding='utf-8') as stream:
                        stream.write(nested)
                    result.append('Include ' + _quoted(name) + '\n')
        else:
            _checked_line(line)
            result.append(line + '\n')
    return ''.join(result)


def _quoted(value: str) -> str:
    if any(c in value for c in '\r\n\x00'):
        raise LinkedSSHError('Invalid linked-route option value.')
    return '"' + value.replace('\\', '\\\\').replace('"', '\\"') + '"'


def _leg(host: HostEntry, *, marker: bool) -> tuple[str, str]:
    if marker and host.option('proxycommand', 'proxy_command') != '/usr/bin/false':
        raise LinkedSSHError('Linked-route guard is missing or changed.')
    options = {}
    for raw_key, raw_value in host.options.items():
        key = str(raw_key).strip().lower()
        if key in options:
            raise LinkedSSHError('Duplicate SSH option in linked route.')
        value = str(raw_value)
        if key == 'port' and (not value.isascii() or not value.isdecimal() or not 1 <= int(value) <= 65535):
            raise LinkedSSHError('Invalid linked-route port.')
        if any(ord(c) < 32 for c in key + value):
            raise LinkedSSHError('Invalid linked-route option value.')
        if key in _APP:
            continue
        if key in {'proxycommand', 'proxy_command'} and marker and value == '/usr/bin/false':
            continue
        if key == 'host':
            key = 'hostname'
        if key not in _ALLOWED or key == 'host':
            raise LinkedSSHError('Unsupported SSH option in linked route.')
        if key in {'proxycommand', 'proxyjump'} and value.lower() != 'none':
            raise LinkedSSHError('Explicit route conflicts with Inventory links.')
        _checked_line(key + ' ' + value)
        options[key] = value
    clean = HostEntry(host.alias, options=options, protocol='ssh')
    try:
        command = build_ssh_command(clean)
    except ValueError:
        raise LinkedSSHError('Linked routes require SSH hosts.') from None
    target = command[-1]
    # These targets become ProxyCommand shell arguments and OpenSSH %n. No
    # percent expansion, option injection, or shell syntax is admitted.
    if not target or target.startswith('-') or any(c not in
            'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-@[]:' for c in target):
        raise LinkedSSHError('Unsupported linked-route SSH target.')
    lines = []
    index = 1
    while index < len(command) - 1:
        flag, value = command[index:index + 2]
        if flag == '-p':
            lines.append('Port ' + value)
        elif flag == '-i':
            lines.append('IdentityFile ' + _quoted(value))
        elif flag == '-o':
            key, _, value = value.partition('=')
            lines.append(key + ' ' + value)
        else:
            raise LinkedSSHError('Conflicting linked-route option.')
        index += 2
    return target, '\n'.join(lines) + '\n'


class Lease:
    """One attempt's private files; close only after its subprocesses have exited."""

    def __init__(self, directory: Path, argv: list[str]) -> None:
        self.directory = directory
        self.argv = argv
        self._closed = False
        self.sentinel_allowed = True
        self.destination_endpoint: tuple[str, int, str] | None = None

    def close(self) -> None:
        if not self._closed:
            shutil.rmtree(self.directory)
            self._closed = True

    def __enter__(self) -> Lease:
        return self

    def __exit__(self, *_args) -> None:
        self.close()


def _effective(ssh: str, config: Path, target: str) -> dict[str, list[str]]:
    try:
        result = subprocess.run([ssh, '-G', '-F', str(config), target], stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        raise LinkedSSHError('Could not validate linked-route SSH configuration.') from None
    if result.returncode:
        raise LinkedSSHError('OpenSSH rejected linked-route configuration.')
    values: dict[str, list[str]] = {}
    for line in result.stdout.splitlines():
        key, _, value = line.partition(' ')
        values.setdefault(key, []).append(value)
    return values


def _validate_endpoint(values: dict[str, list[str]]) -> None:
    for key in ('hostname', 'user'):
        items = values.get(key, [])
        if len(items) != 1 or not items[0] or items[0].startswith('-') or any(
                c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-:' for c in items[0]):
            raise LinkedSSHError('Unsafe effective SSH endpoint in linked route.')
    ports = values.get('port', [])
    if len(ports) != 1 or not ports[0].isascii() or not ports[0].isdecimal() or not 1 <= int(ports[0]) <= 65535:
        raise LinkedSSHError('Invalid effective SSH port in linked route.')


def _explicit_legs(destination: HostEntry, hops: Sequence[HostEntry]) -> list[tuple[str, str]]:
    ids = [host.id for host in hops]
    if destination.protocol != 'ssh' or any(host.protocol not in {'ssh', 'sftp'} for host in hops):
        raise LinkedSSHError('Linked terminal routes require SSH destinations and SSH-capable hops.')
    for host in hops:
        if host.protocol == 'sftp':
            transfer = host.metadata.get('transfer', {})
            defaults = TransferSettings().to_json()
            file_only = {'initial_remote_dir', 'initial_local_dir', 'show_hidden', 'preserve_mtime',
                         'upload_atomic', 'follow_symlinks', 'ascii_extensions', 'transfer_mode'}
            if not isinstance(transfer, dict) or any(key not in defaults or
                    (key not in file_only and (type(value) is not type(defaults[key]) or value != defaults[key]))
                    for key, value in transfer.items()):
                raise LinkedSSHError('Incompatible SFTP transport settings in linked route.')
    if (not ids or not all(ids) or len(set(ids)) != len(ids) or not destination.id
            or destination.id in ids):
        raise LinkedSSHError('Linked-route identities are missing, stale or cyclic.')
    # The caller owns authoritative graph resolution. Validate that every direct
    # edge is represented in the supplied order, including inherited hop links.
    for index, host in enumerate((*hops, destination)):
        links = host.metadata.get('proxy_jump_ids', [])
        if not isinstance(links, list) or any(not isinstance(item, str) for item in links):
            raise LinkedSSHError('Invalid linked-route metadata.')
        positions = [ids.index(item) if item in ids else -1 for item in links]
        if positions != sorted(set(positions)) or any(pos < 0 or pos >= index for pos in positions):
            raise LinkedSSHError('Linked-route references do not match the resolved order.')
        if host is destination and (not positions or positions[-1] != len(hops) - 1):
            raise LinkedSSHError('Linked-route destination does not match the resolved order.')
    referenced = {item for host in (*hops, destination) for item in host.metadata.get('proxy_jump_ids', [])}
    if referenced != set(ids):
        raise LinkedSSHError('Unreferenced hosts in linked route.')
    return [_leg(host, marker=bool(host.metadata.get('proxy_jump_ids'))) for host in (*hops, destination)]


def validate_explicit(destination: HostEntry, hops: Sequence[HostEntry]) -> None:
    """Validate Inventory inputs only; no files, processes or effective-config claims."""
    _explicit_legs(destination, hops)


def prepare(destination: HostEntry, hops: Sequence[HostEntry], *,
            user_config: Path | None = None, system_config: Path | None = None,
            ssh: str | None = None, cancelled: Callable[[], bool] | None = None) -> Lease:
    """Validate ordered IDs and return an unstarted native route/file lease.

    Config paths default to the normal user/system files; explicit paths support
    isolated profiles/tests. Match and executable/dynamic directives are rejected.
    Neither credentials nor known-hosts files are read or changed by this helper.
    """
    preparation = _Preparation(cancelled)
    preparation.check()
    legs = _explicit_legs(destination, hops)
    program = shutil.which(ssh or 'ssh')
    if program is None:
        raise LinkedSSHError('OpenSSH is unavailable.')
    program = str(Path(program).resolve())
    user = Path(user_config) if user_config is not None else Path.home() / '.ssh' / 'config'
    system = Path(system_config) if system_config is not None else Path('/etc/ssh/ssh_config')
    preparation.check()
    directory = Path(tempfile.mkdtemp(prefix='ophion-linked-'))
    lease = Lease(directory, [])
    try:
        if any(c == '%' or ord(c) < 32 for c in str(directory) + program):
            raise LinkedSSHError('Unsupported linked-route temporary path.')
        original = 'Host *\n' + _snapshot(user, Path.home() / '.ssh', directory, preparation)
        original += '\nHost *\n' + _snapshot(system, Path('/etc/ssh'), directory, preparation)
        previous: tuple[Path, str] | None = None
        for index, (target, explicit) in enumerate(legs):
            preparation.check()
            path = directory / f'leg-{index}.conf'
            base = 'Host *\n' + explicit + original
            path.touch(mode=0o600)
            path.write_text(base, encoding='utf-8')
            preparation.check()
            before = _effective(program, path, target)
            preparation.check()
            _validate_endpoint(before)
            lease.destination_endpoint = (before['hostname'][0], int(before['port'][0]), before['user'][0])
            if before.get('proxyusefdpass', ['no']) != ['no']:
                raise LinkedSSHError('File descriptor proxying is unsupported in linked routes.')
            if any(value.lower() != 'none' for key in ('proxyjump', 'proxycommand')
                   for value in before.get(key, [])):
                raise LinkedSSHError('Effective SSH route conflicts with Inventory links.')
            if previous is not None:
                prior_path, prior_target = previous
                proxy = shlex.join([program, '-F', str(prior_path), '-W', '[%h]:%p', prior_target])
                preparation.check()
                path.write_text('Host *\nProxyCommand ' + proxy + '\n' + base, encoding='utf-8')
                preparation.check()
                after = _effective(program, path, target)
                preparation.check()
                for key in ('proxycommand', 'proxyjump'):
                    before.pop(key, None)
                    after.pop(key, None)
                if before != after:
                    raise LinkedSSHError('Linked route changed unrelated SSH options.')
            previous = (path, target)
        lease.argv = [program, '-F', str(path), target]
        preparation.check()
        return lease
    except BaseException:
        lease.close()
        raise
