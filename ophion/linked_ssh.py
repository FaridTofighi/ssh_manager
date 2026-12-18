"""Private native OpenSSH route leases for validated Inventory links (no GTK).

Each leg retains its original command target and its own options. Unsupported
configuration is rejected before invoking ssh; no trust or authentication policy
is synthesized. Keep the lease alive until every child using it has exited.
"""
from __future__ import annotations

import glob
import os
import re
from pathlib import Path
import shlex
import shutil
import subprocess
import stat
import tempfile
from typing import Callable, Sequence

from .config import HostEntry
from .manual_jump import parse_chain, validate_native
from .linked_password_policy import password_client_supported, password_prompt
from .ssh_command import build_ssh_command, manual_jump
from .ssh_config_tokens import ConfigSyntaxError, Directive, parse_line
from .transfer.settings import TransferSettings


class LinkedSSHError(ValueError):
    """A linked route could not preserve its configuration safely."""


class LinkedConfigError(LinkedSSHError):
    """The configuration must change before preparing this route again."""


class ManualNativeRequired(LinkedSSHError):
    """Launch the original native -J terminal with no saved-password channel."""

    def __init__(self, *_args) -> None:
        super().__init__('This Manual route requires the original native OpenSSH configuration.')


_MAX_CONFIG_FILES = 128
_MAX_CONFIG_BYTES = 4 * 1024 * 1024
_MAX_FILE_BYTES = 1024 * 1024


class _Preparation:
    def __init__(self, cancelled: Callable[[], bool] | None) -> None:
        self.cancelled = cancelled
        self.manual = False
        self.files = 0
        self.bytes = 0
        self.locations: dict[Path, list[str]] = {}
        self.route_sources: dict[str, list[str]] = {}

    def check(self) -> None:
        if self.cancelled is not None and self.cancelled():
            raise LinkedSSHError('Linked-route preparation was cancelled.')

    def read(self, path: Path) -> str:
        self.check()
        self.files += 1
        if self.files > _MAX_CONFIG_FILES:
            raise LinkedConfigError('Too many expanded SSH configuration files.')
        # Opening a FIFO must not wait for a writer before checking its type.
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK), 'rb') as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid not in (0, os.getuid()) or info.st_mode & 0o022:
                raise LinkedConfigError('Unsafe ownership or permissions on SSH configuration.')
            raw = stream.read(min(_MAX_FILE_BYTES, _MAX_CONFIG_BYTES - self.bytes) + 1)
        self.bytes += len(raw)
        if len(raw) > _MAX_FILE_BYTES or self.bytes > _MAX_CONFIG_BYTES:
            raise LinkedConfigError('Expanded SSH configuration exceeds the byte limit.')
        self.check()
        return raw.decode('utf-8')


# Deliberately bounded: no Match exec, commands, forwarding, multiplexing or
# canonical second pass. Unknown directives fail closed rather than disappearing.
_ALLOWED = frozenset('''host hostname user port addressfamily bindaddress bindinterface
identityfile certificatefile identityagent identitiesonly pubkeyauthentication
passwordauthentication kbdinteractiveauthentication preferredauthentications
hostbasedauthentication gssapiauthentication gssapidelegatecredentials batchmode numberofpasswordprompts
stricthostkeychecking userknownhostsfile globalknownhostsfile hashknownhosts
checkhostip hostkeyalias hostkeyalgorithms revokedhostkeys verifyhostkeydns
updatehostkeys fingerprintHash visualhostkey casignaturealgorithms
pubkeyacceptedalgorithms hostbasedacceptedalgorithms requiredrsasize
ciphers macs kexalgorithms compression connecttimeout connectionattempts
serveraliveinterval serveralivecountmax tcpkeepalive loglevel rekeylimit
ipqos escapechar requesttty sendenv setenv addkeystoagent securitykeyprovider
proxycommand proxyjump proxyusefdpass forwardx11 forwardagent tunnel permitlocalcommand canonicalizehostname controlmaster controlpath controlpersist'''.lower().split())
_INERT = {'forwardx11': {'no', 'false'}, 'forwardagent': {'no', 'false'},
          'gssapidelegatecredentials': {'no', 'false'},
          'tunnel': {'no', 'false'}, 'permitlocalcommand': {'no', 'false'},
          'canonicalizehostname': {'no', 'false'}, 'controlmaster': {'no', 'false'},
          'controlpath': {'none'}, 'controlpersist': {'no', 'false', '0'}}
_APP = frozenset('tags tag environment owner service notes credential_id default_session_profile_id '
                 'session_profile_id permissions'.split())


# Report only actual SSH keywords. Unknown input can itself contain private text.
_NAMED_BLOCKED = frozenset("match localcommand remotecommand knownhostscommand ignoreunknown "
                           "pkcs11provider localforward remoteforward dynamicforward".split())


def _location(source: str, keyword: str) -> str:
    if keyword in _ALLOWED or keyword in _NAMED_BLOCKED or keyword == 'include':
        return f'{source} ({keyword})'
    return source


def _parse(line: str, source: str):
    try:
        return parse_line(line)
    except ConfigSyntaxError as exc:
        where = _location(source, exc.keyword or '')
        raise LinkedConfigError(f'{where}: invalid SSH directive syntax or quoting.') from None


def _check_option(directive: Directive, where: str, unsupported=LinkedConfigError) -> None:
    key, args = directive.keyword, directive.tokens
    if not args:
        raise LinkedConfigError(f'{where}: missing SSH option value.')
    if key not in _ALLOWED:
        if key == 'match':
            raise unsupported(f'{where}: conditional Match evaluation is unsupported in linked routes.')
        if key in {'localcommand', 'remotecommand', 'knownhostscommand', 'pkcs11provider'}:
            raise unsupported(f'{where}: command and provider execution is prohibited in linked routes.')
        raise unsupported(f'{where}: directive is outside the supported linked-route configuration.')
    if key in _INERT and (len(args) != 1 or args[0].lower() not in _INERT[key]):
        raise unsupported(f'{where}: linked routes require this option to be disabled.')
    if key == 'sendenv' and any(item not in {'LANG', 'LC_*', 'TERM', 'COLORTERM', 'NO_COLOR'} for item in args):
        raise unsupported(f'{where}: unsupported environment forwarding in linked route.')
    if key == 'permitlocalcommand':
        raise unsupported(f'{where}: explicit local-command policy is incompatible with the authentication sentinel.')
    if key == 'identityagent' and (len(args) != 1 or (args[0] != 'none' and (
            not args[0].startswith('/') or any(c in args[0] for c in '$%~')))):
        raise unsupported(f'{where}: dynamic identity-agent configuration is unsupported.')
    if key in {'setenv', 'securitykeyprovider'}:
        raise unsupported(f'{where}: environment or provider directives are unsupported in linked routes.')


def _included_files(patterns, root, preparation, where):
    if not patterns or not all(patterns):
        raise LinkedConfigError(f'{where}: missing SSH Include path.')
    for pattern in patterns:
        preparation.check()
        if '%' in pattern or '$' in pattern:
            raise (ManualNativeRequired if preparation.manual else LinkedConfigError)(f'{where}: dynamic SSH Include paths are unsupported.')
        # OpenSSH passes the decoded path to POSIX glob, which has another
        # escape layer. Python glob treats backslashes as filename characters.
        # Do not approximate escaped bracket expressions or POSIX classes.
        if ('[[:' in pattern or '[[.' in pattern or '[[=' in pattern or '[^' in pattern
                or re.search(r'(?<!\\)\[[^\]]*\\', pattern) or pattern.endswith('\\')):
            raise (ManualNativeRequired if preparation.manual else LinkedConfigError)(f'{where}: unsupported SSH Include glob expression.')
        try:
            expanded = root / Path(pattern).expanduser()
        except RuntimeError:
            raise LinkedConfigError(f'{where}: cannot resolve SSH Include path.') from None
        search = re.sub(r'\\(.)', lambda match: glob.escape(match[1]), str(expanded))
        matches = []
        for match in glob.iglob(search):
            preparation.check()
            matches.append(match)
            if len(matches) > _MAX_CONFIG_FILES - preparation.files:
                raise LinkedConfigError(f'{where}: Too many expanded SSH configuration files.')
        yield from sorted(matches)


def _snapshot(path: Path, include_root: Path, directory: Path, preparation: _Preparation,
              source: str, seen: tuple[Path, ...] = ()) -> tuple[str, list[str]]:
    preparation.check()
    if not path.exists():
        return '', []
    resolved = path.resolve()
    if resolved in seen or len(seen) >= 16:
        raise LinkedConfigError(f'{source}: recursive SSH configuration includes are unsupported.')
    try:
        contents = preparation.read(path)
    except LinkedConfigError as error:
        raise LinkedConfigError(f'{source}: {error}') from None
    except (OSError, UnicodeError):
        raise LinkedSSHError(f'{source}: could not read linked-route SSH configuration.') from None

    result, origins = [], []
    # Split physical lines only. Unicode separators in a value are not SSH directives.
    for number, line in enumerate(contents.replace('\r\n', '\n').split('\n'), 1):
        preparation.check()
        where = f'{source}, line {number}'
        directive = _parse(line, where)
        if directive is None:
            continue
        key = directive.keyword
        where = _location(where, key)
        if key == 'include':
            for match in _included_files(directive.tokens, include_root, preparation, where):
                nested, locations = _snapshot(Path(match), include_root, directory, preparation,
                                              f'{where}, included file', (*seen, resolved))
                preparation.check()
                fd, name = tempfile.mkstemp(prefix='include-', suffix='.conf', dir=directory)
                with os.fdopen(fd, 'w', encoding='utf-8') as stream:
                    stream.write(nested)
                preparation.locations[Path(name)] = locations
                result.append('Include ' + _quoted(name))
                origins.append(where)
            continue
        if key in {'proxycommand', 'proxyjump'}:
            # OpenSSH takes command options from the RAW remainder. A quoted
            # "none" or ProxyCommand none followed by a comment is not disabled.
            # Preserve first-value/Host scope without copying a user's command.
            if not directive.raw_arguments:
                raise LinkedConfigError(f'{where}: missing SSH route value.')
            disabled = directive.raw_arguments.strip(' \t').lower() == 'none'
            if disabled:
                line = key + ' none'
            else:
                preparation.route_sources.setdefault(key, []).append(where)
                line = ('ProxyCommand /usr/bin/false' if key == 'proxycommand'
                        else 'ProxyJump ophion-linked-conflict.invalid')
        else:
            _check_option(directive, where, ManualNativeRequired if preparation.manual else LinkedConfigError)
            line = key + ' ' + _option_arguments(directive)
        result.append(line)
        origins.append(where)
    return ''.join(line + '\n' for line in result), origins


def _quoted(value: str) -> str:
    if any(c in value for c in '\r\n\x00'):
        raise LinkedConfigError('Invalid linked-route option value.')
    return '"' + value.replace('\\', '\\\\').replace('"', '\\"') + '"'


def _option_arguments(directive: Directive) -> str:
    # Quoting token-by-token preserves empty arguments, leading equals signs
    # and escaped trailing spaces even after an inline comment is removed.
    return ' '.join(_quoted(token) for token in directive.tokens)


def _leg(host: HostEntry, *, marker: bool, scope: str) -> tuple[str, str]:
    if marker and host.option('proxycommand', 'proxy_command') != '/usr/bin/false':
        raise LinkedConfigError('Linked-route guard is missing or changed.')
    options = {}
    for raw_key, raw_value in host.options.items():
        key = str(raw_key).lower()
        where = _location(scope + ' Inventory options', key)
        if key in _APP:
            continue
        value = str(raw_value)
        if any(ord(c) < 32 or ord(c) == 127 for c in key + value):
            raise LinkedConfigError(f'{where}: invalid control character in linked-route option.')
        if key in {'proxycommand', 'proxy_command'} and marker and value == '/usr/bin/false':
            continue
        if key == 'host':
            key = 'hostname'
        if key in options:
            raise LinkedConfigError(f'{where}: duplicate SSH option in linked route.')
        if key not in _ALLOWED:
            raise LinkedConfigError(f'{where}: unsupported Inventory SSH option.')
        if key == 'port' and (not value.isascii() or not value.isdecimal() or len(value) > 5 or not 1 <= int(value) <= 65535):
            raise LinkedConfigError(f'{where}: invalid linked-route port.')
        if key in {'proxycommand', 'proxyjump'} and value.lower() != 'none':
            raise LinkedConfigError(f'{where}: explicit route conflicts with Inventory links.')
        # -i is a single literal filename. Other -o arguments already have
        # OpenSSH option syntax. Remove comments only from the latter.
        if key not in {'hostname', 'user', 'port', 'identityfile'}:
            directive = _parse(key + '=' + value, where)
            _check_option(directive, where)
            value = _option_arguments(directive) if key not in {'proxycommand', 'proxyjump'} else 'none'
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
        raise LinkedConfigError(f'{scope}: unsupported linked-route SSH target.')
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
            raise LinkedConfigError('Conflicting linked-route option.')
        index += 2
    return target, ''.join(line + '\n' for line in lines)


class Lease:
    """One attempt's private files; close only after its subprocesses have exited."""

    def __init__(self, directory: Path, argv: list[str]) -> None:
        self.directory = directory
        self.argv = argv
        self._closed = False
        self.sentinel_allowed = True
        self.password_prompts: tuple[str | None, ...] = ()
        self.password_client: os.stat_result | None = None
        self.trust_client: os.stat_result | None = None
        self.proxy_commands: tuple[tuple[str, ...], ...] = ()
        self.endpoints: tuple[tuple[str, int, str], ...] = ()
        self.destination_endpoint: tuple[str, int, str] | None = None
        self.destination_timeout: int | None = None

    def close(self) -> None:
        if not self._closed:
            shutil.rmtree(self.directory)
            self._closed = True

    def __enter__(self) -> Lease:
        return self

    def __exit__(self, *_args) -> None:
        self.close()


def _effective(ssh: str, config: Path, target: str, locations) -> dict[str, list[str]]:
    try:
        result = subprocess.run([ssh, '-G', '-F', str(config), target], stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        raise LinkedSSHError('Could not validate linked-route SSH configuration.') from None
    if result.returncode:
        # Extract only a diagnostic coordinate for a file we wrote. ssh stderr
        # itself can contain private option values, paths and command text.
        for diagnostic in result.stderr.split('\n'):
            match = re.match(r'^(.+?):? line (\d{1,9}):', diagnostic)
            if match:
                origins = locations.get(Path(match[1]), ())
                number = int(match[2])
                if 1 <= number <= len(origins):
                    raise LinkedConfigError(f'{origins[number - 1]}: OpenSSH rejected the directive value.')
        raise LinkedConfigError('OpenSSH rejected the effective SSH configuration.')
    values: dict[str, list[str]] = {}
    for line in result.stdout.split('\n'):
        if not line:
            continue
        key, _, value = line.partition(' ')
        values.setdefault(key, []).append(value)
    return values


def _validate_endpoint(values: dict[str, list[str]]) -> None:
    for key in ('hostname', 'user'):
        items = values.get(key, [])
        if len(items) != 1 or not items[0] or items[0].startswith('-') or any(
                c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-:' for c in items[0]):
            raise LinkedConfigError(f'Unsafe effective SSH {key} in linked route.')
    ports = values.get('port', [])
    if len(ports) != 1 or not ports[0].isascii() or not ports[0].isdecimal() or not 1 <= int(ports[0]) <= 65535:
        raise LinkedConfigError('Invalid effective SSH port in linked route.')


def _inspect(program, path, target, preparation, scope):
    try:
        effective = _effective(program, path, target, preparation.locations)
        _validate_endpoint(effective)
        return effective
    except LinkedConfigError as error:
        raise LinkedConfigError(f'While checking {scope}: {error}') from None


def _scope(index, hop_count):
    return 'SSH destination' if index == hop_count else f'ProxyJump hop {index + 1}'


def _explicit_legs(destination: HostEntry, hops: Sequence[HostEntry]) -> list[tuple[str, str]]:
    ids = [host.id for host in hops]
    if destination.protocol != 'ssh' or any(host.protocol not in {'ssh', 'sftp'} for host in hops):
        raise LinkedConfigError('Linked terminal routes require SSH destinations and SSH-capable hops.')
    for host in hops:
        if host.protocol == 'sftp':
            transfer = host.metadata.get('transfer', {})
            defaults = TransferSettings().to_json()
            file_only = {'initial_remote_dir', 'initial_local_dir', 'show_hidden', 'preserve_mtime',
                         'upload_atomic', 'follow_symlinks', 'ascii_extensions', 'transfer_mode'}
            if not isinstance(transfer, dict) or any(key not in defaults or
                    (key not in file_only and (type(value) is not type(defaults[key]) or value != defaults[key]))
                    for key, value in transfer.items()):
                raise LinkedConfigError('Incompatible SFTP transport settings in linked route.')
    if (not ids or not all(ids) or len(set(ids)) != len(ids) or not destination.id
            or destination.id in ids):
        raise LinkedConfigError('Linked-route identities are missing, stale or cyclic.')
    # The caller owns authoritative graph resolution. Validate that every direct
    # edge is represented in the supplied order, including inherited hop links.
    for index, host in enumerate((*hops, destination)):
        links = host.metadata.get('proxy_jump_ids', [])
        if not isinstance(links, list) or any(not isinstance(item, str) for item in links):
            raise LinkedConfigError('Invalid linked-route metadata.')
        positions = [ids.index(item) if item in ids else -1 for item in links]
        if positions != sorted(set(positions)) or any(pos < 0 or pos >= index for pos in positions):
            raise LinkedConfigError('Linked-route references do not match the resolved order.')
        if host is destination and (not positions or positions[-1] != len(hops) - 1):
            raise LinkedConfigError('Linked-route destination does not match the resolved order.')
    referenced = {item for host in (*hops, destination) for item in host.metadata.get('proxy_jump_ids', [])}
    if referenced != set(ids):
        raise LinkedConfigError('Unreferenced hosts in linked route.')
    return [_leg(host, marker=bool(host.metadata.get('proxy_jump_ids')),
                 scope=_scope(index, len(hops))) for index, host in enumerate((*hops, destination))]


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
    return _prepare_legs(legs, preparation, user_config, system_config, ssh)


def prepare_manual(destination: HostEntry, *, user_config: Path | None = None,
                   system_config: Path | None = None, ssh: str | None = None,
                   cancelled: Callable[[], bool] | None = None) -> Lease:
    """Prepare explicit Manual -J, or require its unchanged native TTY fallback."""
    preparation = _Preparation(cancelled)
    preparation.manual = True
    preparation.check()
    if destination.protocol != 'ssh' or 'proxy_jump_ids' in destination.metadata:
        raise LinkedConfigError('Manual ProxyJump requires an unlinked SSH destination.')
    jumps = [(key, value) for key, value in destination.options.items()
             if str(key).strip().lower() in {'proxyjump', 'proxy_jump', 'jump_host'}]
    chain = manual_jump(destination)
    if len(jumps) != 1 or not chain:
        raise LinkedConfigError('Manual ProxyJump requires exactly one explicit -J route and no ProxyCommand.')
    try:
        hops = parse_chain(chain)
    except ValueError:
        raise LinkedConfigError('Invalid or unsafe explicit Manual ProxyJump route.') from None
    clean = HostEntry(destination.alias, options={key: value for key, value in destination.options.items()
                                                 if key != jumps[0][0] and value is not None})
    legs = [_leg(host, marker=False, scope=_scope(index, len(hops)))
            for index, host in enumerate((*hops, clean))]
    prefixes = [','.join(chain.split(',')[:index]) for index in range(len(legs))]
    return _prepare_legs(legs, preparation, user_config, system_config, ssh, prefixes)


def prepare_direct(destination: HostEntry, *, user_config: Path | None = None,
                   system_config: Path | None = None, ssh: str | None = None,
                   cancelled: Callable[[], bool] | None = None) -> Lease:
    """Prepare one SSH leg; inherited routes require an explicit native fallback."""
    preparation = _Preparation(cancelled)
    preparation.manual = True  # Same native-only policy for unsupported local config.
    preparation.check()
    if destination.protocol != 'ssh' or 'proxy_jump_ids' in destination.metadata:
        raise LinkedConfigError('Direct preparation requires an unlinked SSH destination.')
    leg = _leg(destination, marker=False, scope='SSH destination')
    return _prepare_legs([leg], preparation, user_config, system_config, ssh)


def _prepare_legs(legs, preparation, user_config, system_config, ssh, manual_prefixes=None) -> Lease:
    program = shutil.which(ssh or 'ssh')
    if program is None:
        raise LinkedSSHError('OpenSSH is unavailable.')
    program = str(Path(program).resolve())
    if manual_prefixes is not None:
        preparation.check()
        # Grammar only: use a noncolliding synthetic -G target and no user config.
        probe = 'ophion-manual-validation.invalid'
        while any(target.rsplit('@', 1)[-1] == probe for target, _ in legs):
            probe = 'x-' + probe
        _manual_native(program, '/dev/null', manual_prefixes[-1], probe)
        preparation.check()
    user = Path(user_config) if user_config is not None else Path.home() / '.ssh' / 'config'
    system = Path(system_config) if system_config is not None else Path('/etc/ssh/ssh_config')
    preparation.check()
    directory = Path(tempfile.mkdtemp(prefix='ophion-linked-'))
    lease = Lease(directory, [])
    try:
        if any(c in '%$*?[]\\' or ord(c) < 32 for c in str(directory)) or any(
                c == '%' or ord(c) < 32 for c in program):
            raise LinkedConfigError('Unsupported linked-route temporary path.')
        user_text, user_lines = _snapshot(user, Path.home() / '.ssh', directory, preparation, 'user SSH configuration')
        system_text, system_lines = _snapshot(system, Path('/etc/ssh'), directory, preparation, 'system SSH configuration')
        original = 'Host *\n' + user_text + 'Host *\n' + system_text
        original_lines = ['user SSH configuration', *user_lines, 'system SSH configuration', *system_lines]
        lease.trust_client = password_client_supported(program)
        previous: tuple[Path, str] | None = None
        prompts = []
        proxy_commands = []
        for index, (target, explicit) in enumerate(legs):
            preparation.check()
            path = directory / f'leg-{index}.conf'
            base = 'Host *\n' + explicit + original
            path.touch(mode=0o600)
            path.write_text(base, encoding='utf-8')
            preparation.check()
            scope = _scope(index, len(legs) - 1)
            origins = [_location(scope + ' Inventory options', line.partition(' ')[0].lower())
                       for line in explicit.split('\n') if line]
            preparation.locations[path] = [scope, *origins, *original_lines]
            before = _inspect(program, path, target, preparation, scope)
            strict = before.get('stricthostkeychecking', ['ask'])[0]
            required = ('ask' if lease.trust_client else 'yes')
            if strict not in {'yes', 'true'} and (not lease.trust_client or strict != 'ask'):
                preparation.check()
                base = 'Host *\nStrictHostKeyChecking ' + required + '\n' + base
                path.write_text(base, encoding='utf-8')
                preparation.locations[path][:0] = [scope, scope]
                preparation.check()
                before = _inspect(program, path, target, preparation, scope)
            prompts.append(None if manual_prefixes is not None and index < len(legs) - 1 else password_prompt(before))
            preparation.check()
            lease.destination_endpoint = (before['hostname'][0], int(before['port'][0]), before['user'][0])
            lease.endpoints += (lease.destination_endpoint,)
            if index == len(legs) - 1:
                timeout = before.get('connecttimeout', ['none'])[0]
                if timeout.isascii() and timeout.isdecimal() and len(timeout) <= 10:
                    lease.destination_timeout = int(timeout) or None
            if before.get('proxyusefdpass', ['no']) != ['no']:
                raise (ManualNativeRequired if preparation.manual else LinkedConfigError)(f'{scope} (proxyusefdpass): file descriptor proxying is unsupported.')
            for key in ('proxyjump', 'proxycommand'):
                if before.get(key):
                    sources = preparation.route_sources.get(key, [])
                    origin = sources[0] if len(sources) == 1 else key
                    raise (ManualNativeRequired if preparation.manual else LinkedConfigError)(f'{scope}: Effective SSH route from {origin} conflicts with Inventory links.')
            if manual_prefixes is not None and manual_prefixes[index]:
                _manual_native(program, str(path), manual_prefixes[index], target)
                preparation.check()
            if previous is not None:
                prior_path, prior_target = previous
                prefix = (program, '-F', str(prior_path), '-W')
                proxy = shlex.join([*prefix, '[%h]:%p', prior_target])
                forward = f"[{before['hostname'][0]}]:{before['port'][0]}"
                proxy_commands.append((*prefix, forward, prior_target))
                preparation.check()
                path.write_text('Host *\nProxyCommand ' + proxy + '\n' + base, encoding='utf-8')
                preparation.check()
                preparation.locations[path][:0] = [scope, scope]
                after = _inspect(program, path, target, preparation, scope)
                preparation.check()
                for key in ('proxycommand', 'proxyjump'):
                    before.pop(key, None)
                    after.pop(key, None)
                if before != after:
                    raise LinkedConfigError('Linked route changed unrelated SSH options.')
            del preparation.locations[path]
            previous = (path, target)
        lease.argv = [program, '-F', str(path), target]
        lease.proxy_commands = tuple(proxy_commands)
        if any(prompts):
            lease.password_client = lease.trust_client
            if lease.password_client:
                lease.password_prompts = tuple(prompts)
        if manual_prefixes is not None and not lease.password_client:
            lease.password_prompts = tuple(None for _ in legs)
        preparation.check()
        return lease
    except BaseException:
        lease.close()
        raise


def _manual_native(program, config, chain, target):
    try:
        validate_native(program, config, chain, target)
    except ValueError:
        raise LinkedConfigError('OpenSSH rejected the explicit Manual ProxyJump route.') from None
    except (OSError, subprocess.SubprocessError):
        raise LinkedSSHError('Could not validate the explicit Manual ProxyJump route.') from None
