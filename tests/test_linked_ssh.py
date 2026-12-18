"""Private linked configs and real nonvisual OpenSSH route conversations."""
from contextlib import ExitStack
import os
from pathlib import Path
import stat
import subprocess

import pexpect
import pytest

from ophion.config import HostEntry
from ophion.linked_ssh import LinkedConfigError, LinkedSSHError, prepare
from tests.test_proxyjump_route import Route


@pytest.fixture(autouse=True)
def private_fixture_files():
    old = os.umask(0o077)
    try:
        yield
    finally:
        os.umask(old)


def hosts(route):
    result = []
    for index, (name, server, user, _password, identity) in enumerate(route.nodes):
        result.append(HostEntry(name, id=f'linked-{index}', options={
            'HostName': '127.0.0.1', 'User': user, 'Port': str(server.port), 'HostKeyAlias': identity}))
    result[-1].metadata['proxy_jump_ids'] = [h.id for h in result[:-1]]
    result[-1].options['ProxyCommand'] = '/usr/bin/false'
    return result[-1], result[:-1]


def lease_for(route):
    destination, hops = hosts(route)
    return route.stack.enter_context(prepare(destination, hops, user_config=route.config,
                                             system_config=route.root/'no-global-config'))


def start(route, lease):
    env = dict(os.environ, HOME=str(route.root), LC_ALL='C', SSH_ASKPASS_REQUIRE='never')
    for name in ('SSHPASS', 'SSH_ASKPASS', 'SSH_AUTH_SOCK'):
        env.pop(name, None)
    process = pexpect.spawn(lease.argv[0], [*lease.argv[1:], 'printf OPHION_ROUTE_OK'],
                            env=env, encoding='utf-8', timeout=8, echo=False)
    route.stack.callback(process.close, force=True)
    return process


@pytest.mark.parametrize('count', [1, 2])
def test_real_linked_hops_preserve_independent_accounts_and_trust(tmp_path, count):
    with ExitStack() as stack:
        route = Route(tmp_path, stack, hops=count, aliases=True)
        lease = lease_for(route)
        assert stat.S_IMODE(lease.directory.stat().st_mode) == 0o700
        assert all(stat.S_IMODE(p.stat().st_mode) == 0o600 for p in lease.directory.iterdir())
        process = start(route, lease)
        for index in range(count + 1):
            route.trust(process, index)
            route.authenticate(process, index)
        route.success(process)
        route.keys(range(count + 1))
        before = route.known.read_bytes()
        process = start(route, lease)
        for index in range(count + 1):
            route.authenticate(process, index)
        route.success(process, attempts=2)
        assert route.known.read_bytes() == before
    assert not lease.directory.exists()
    lease.close()


@pytest.mark.parametrize('kind', ['cancel', 'strict', 'batch', 'changed', 'revoked'])
def test_real_first_hop_denial_never_contacts_destination(tmp_path, kind):
    with ExitStack() as stack:
        route = Route(tmp_path, stack, aliases=True)
        if kind in {'strict', 'batch'}:
            route.config.write_text(route.config.read_text().replace('StrictHostKeyChecking ask',
                'StrictHostKeyChecking yes' if kind == 'strict' else 'BatchMode yes'))
        if kind in {'changed', 'revoked'}:
            route.seed(0, wrong=kind == 'changed')
            if kind == 'revoked':
                route.known.write_text('@revoked ' + route.known.read_text())
        before = route.known.read_bytes() if route.known.exists() else b''
        process = start(route, lease_for(route))
        if kind == 'cancel':
            route.trust(process, 0, 'no')
        process.expect(pexpect.EOF)
        process.close()
        assert process.exitstatus != 0
        assert (route.known.read_bytes() if route.known.exists() else b'') == before
        assert all(server.password_attempts == server.sessions_opened == 0
                   for _name, server, _user, _password, _identity in route.nodes)


def simple(tmp_path):
    user = tmp_path/'config'
    user.write_text('Host *\n StrictHostKeyChecking yes\n')
    destination = HostEntry('target.invalid', id='destination', metadata={'proxy_jump_ids': ['hop']},
                            options={'ProxyCommand': '/usr/bin/false'})
    hop = HostEntry('hop.invalid', id='hop')
    return destination, [hop], dict(user_config=user, system_config=tmp_path/'missing')


def effective(lease):
    result = subprocess.run([lease.argv[0], '-G', *lease.argv[1:]], capture_output=True, text=True, check=True)
    return result.stdout


def test_include_scope_global_precedence_and_original_identity(tmp_path):
    destination, hops, options = simple(tmp_path)
    child = tmp_path/'child.conf'
    child.write_text('Host *\n User should_not_apply\n')
    options['user_config'].write_text(f'Host other.invalid\n Include "{child}"\n'
                                      'Host target.invalid\n User destination_user\n IdentityFile /synthetic/%n/key\n')
    system = tmp_path/'global'
    system.write_text('Host *\n User fallback_user\n StrictHostKeyChecking yes\n')
    options['system_config'] = system
    with prepare(destination, hops, **options) as lease:
        output = effective(lease)
        assert 'user destination_user\n' in output
        assert 'stricthostkeychecking true\n' in output
        assert 'identityfile /synthetic/%n/key\n' in output
        assert lease.argv[-1] == 'target.invalid'
        # Original mutation cannot change the attempt's config snapshot.
        options['user_config'].write_text('Host *\n StrictHostKeyChecking no\n')
        assert effective(lease) == output


@pytest.mark.parametrize('directive', ['Match exec true', 'LocalCommand touch /synthetic/file',
    'CanonicalizeHostname yes', 'ControlMaster auto', 'UserKnownHostsFile /tmp/a\x00b',
    'ProxyCommand /bin/false', 'ProxyJump other.invalid', 'IgnoreUnknown *'])
def test_unsupported_or_conflicting_original_configuration_is_rejected(tmp_path, directive):
    destination, hops, options = simple(tmp_path)
    options['user_config'].write_text('Host *\n ' + directive + '\n')
    with pytest.raises(LinkedSSHError):
        prepare(destination, hops, **options)


@pytest.mark.parametrize('change', ['missing-marker', 'wrong-marker', 'cycle', 'shell-target', 'secret', 'newline'])
def test_stale_or_unsafe_inventory_input_is_rejected(tmp_path, change):
    destination, hops, options = simple(tmp_path)
    if change == 'missing-marker':
        destination.metadata.clear()
    elif change == 'wrong-marker':
        destination.metadata['proxy_jump_ids'] = ['other']
    elif change == 'cycle':
        hops[0].id = destination.id
    elif change == 'shell-target':
        hops[0].options['hostname'] = '$(unsafe)'
    elif change == 'secret':
        hops[0].options['password'] = 'synthetic-private-value'
    else:
        hops[0].options['user'] = 'user\nProxyCommand unsafe'
    with pytest.raises(LinkedSSHError) as error:
        prepare(destination, hops, **options)
    assert 'synthetic-private-value' not in str(error.value)


def test_partial_preparation_cleans_private_files(tmp_path, monkeypatch):
    import ophion.linked_ssh as module
    destination, hops, options = simple(tmp_path)
    made = []
    original = module.tempfile.mkdtemp
    def created(**kwargs):
        value = original(dir=tmp_path, **kwargs)
        made.append(Path(value))
        return value
    monkeypatch.setattr(module.tempfile, 'mkdtemp', created)
    monkeypatch.setattr(module, '_effective', lambda *_: (_ for _ in ()).throw(LinkedSSHError('synthetic')))
    with pytest.raises(LinkedSSHError):
        prepare(destination, hops, **options)
    assert len(made) == 1 and not made[0].exists()


def test_expanded_links_and_existing_sentinel_insertion(tmp_path):
    from ophion.auth_flow import with_sentinel
    destination, hops, options = simple(tmp_path)
    inherited = HostEntry('first.invalid', id='first')
    hops[0].metadata['proxy_jump_ids'] = ['first']
    hops[0].options['ProxyCommand'] = '/usr/bin/false'
    with prepare(destination, [inherited, *hops], **options) as lease:
        extra = ['-o', 'PermitLocalCommand=yes', '-o', 'LocalCommand=true']
        assert with_sentinel(lease.argv, extra) == [lease.argv[0], *extra, *lease.argv[1:]]


@pytest.mark.parametrize('key,value', [('hostname', "bad'$(command)"), ('user', 'user;command'),
                                      ('port', '0'), ('port', '999999')])
def test_unsafe_effective_endpoint_rejected_before_shell_substitution(tmp_path, key, value):
    destination, hops, options = simple(tmp_path)
    options['user_config'].write_text(f'Host *\n {key} "{value}"\n')
    with pytest.raises(LinkedSSHError):
        prepare(destination, hops, **options)


def test_unreferenced_hop_and_invalid_explicit_port_are_rejected(tmp_path):
    destination, hops, options = simple(tmp_path)
    extra = HostEntry('unused.invalid', id='extra')
    with pytest.raises(LinkedSSHError):
        prepare(destination, [extra, *hops], **options)
    hops[0].options['Port'] = 'invalid'
    with pytest.raises(LinkedSSHError):
        prepare(destination, hops, **options)


def test_real_independent_identity_files_and_fresh_leases(tmp_path):
    import paramiko
    with ExitStack() as stack:
        route = Route(tmp_path, stack, hops=2, aliases=True)
        destination, hops = hosts(route)
        route.config.write_text(route.config.read_text().replace('PubkeyAuthentication no',
                                                                 'PubkeyAuthentication yes')
                                .replace('PreferredAuthentications password',
                                         'PreferredAuthentications publickey'))
        for index, host in enumerate([*hops, destination]):
            key = paramiko.ECDSAKey.generate()
            path = tmp_path / f'identity {index}'
            key.write_private_key_file(str(path))
            path.chmod(0o600)
            route.nodes[index][1].authorized_key = key
            host.options.update(IdentityFile=str(path), IdentitiesOnly='yes')
        leases = []
        for attempt in range(2):
            lease = stack.enter_context(prepare(destination, hops, user_config=route.config,
                                                 system_config=tmp_path/'missing'))
            leases.append(lease)
            process = start(route, lease)
            if not attempt:
                for index in range(3):
                    route.trust(process, index)
            process.expect_exact('OPHION_ROUTE_OK')
            process.expect(pexpect.EOF)
            process.close()
            assert process.exitstatus == 0
            assert all(server.password_attempts == 0 for _name, server, _user, _password, _identity in route.nodes)
        assert leases[0].directory != leases[1].directory
        route.keys(range(3))
    assert all(not lease.directory.exists() for lease in leases)


def test_missing_config_and_default_system_locale_directives(tmp_path):
    destination, hops, options = simple(tmp_path)
    options['system_config'].write_text('Host *\n SendEnv LANG LC_* COLORTERM NO_COLOR\n HashKnownHosts yes\n')
    with prepare(destination, hops, **options) as lease:
        assert 'hashknownhosts yes\n' in effective(lease)


@pytest.mark.parametrize('included', [False, True])
def test_unsafe_original_configuration_permissions_cannot_be_laundered(tmp_path, included):
    destination, hops, options = simple(tmp_path)
    path = options['user_config']
    if included:
        nested = tmp_path/'nested'
        nested.write_text('Host *\n StrictHostKeyChecking yes\n')
        path.write_text(f'Include {nested}\n')
        path = nested
    path.chmod(0o666)
    with pytest.raises(LinkedSSHError, match='permissions'):
        prepare(destination, hops, **options)


@pytest.mark.parametrize('where', ['host', 'user', 'global'])
def test_explicit_no_localcommand_rejected_before_launch(tmp_path, where):
    destination, hops, options = simple(tmp_path)
    if where == 'host':
        destination.options['PermitLocalCommand'] = 'no'
    else:
        options['user_config' if where == 'user' else 'system_config'].write_text(
            'Host *\n PermitLocalCommand no\n')
    with pytest.raises(LinkedSSHError, match='sentinel'):
        prepare(destination, hops, **options)


def test_guard_required_for_every_linked_host(tmp_path):
    destination, hops, options = simple(tmp_path)
    destination.options.pop('ProxyCommand')
    with pytest.raises(LinkedSSHError, match='guard'):
        prepare(destination, hops, **options)


def test_cancel_native_prompt_ends_process_chain_before_lease_cleanup(tmp_path):
    import time
    with ExitStack() as stack:
        route = Route(tmp_path, stack, hops=2, aliases=True)
        lease = lease_for(route)
        process = start(route, lease)
        process.expect_exact('Are you sure you want to continue connecting')
        def children(pid):
            path = Path(f'/proc/{pid}/task/{pid}/children')
            return [int(value) for value in path.read_text().split()] if path.exists() else []
        pending = [process.pid]
        descendants = []
        while pending:
            descendants.extend(pending)
            pending = [child for pid in pending for child in children(pid)]
        assert len(descendants) >= 3
        process.sendcontrol('c')
        process.expect(pexpect.EOF)
        process.close()
        def running(pid):
            try:
                return Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()[0] != 'Z'
            except FileNotFoundError:
                return False
        deadline = time.monotonic() + 2
        while any(running(pid) for pid in descendants) and time.monotonic() < deadline:
            time.sleep(.02)
        assert not any(running(pid) for pid in descendants)
        assert all(server.password_attempts == 0 for _name, server, _user, _password, _identity in route.nodes)
        lease.close()
        assert not lease.directory.exists()


def test_native_sentinel_marks_destination_authentication_only(tmp_path):
    from ophion.auth_flow import sentinel_options, with_sentinel
    with ExitStack() as stack:
        route = Route(tmp_path, stack, aliases=True)
        lease = lease_for(route)
        marker = tmp_path/'destination-marker'
        extra, method = sentinel_options({}, marker)
        assert method == 'sentinel' and lease.sentinel_allowed
        lease.argv = with_sentinel(lease.argv, extra)
        process = start(route, lease)
        route.trust(process, 0)
        route.authenticate(process, 0)
        route.trust(process, 1)
        assert not marker.exists()
        route.authenticate(process, 1)
        route.success(process)
        assert marker.exists()


def test_foreign_config_owner_is_rejected(tmp_path, monkeypatch):
    import ophion.linked_ssh as module
    destination, hops, options = simple(tmp_path)
    real_fstat = module.os.fstat
    def foreign(fd):
        info = real_fstat(fd)
        values = list(info)
        values[4] = os.getuid() + 10000
        return os.stat_result(values)
    monkeypatch.setattr(module.os, 'fstat', foreign)
    with pytest.raises(LinkedSSHError, match='ownership'):
        prepare(destination, hops, **options)


def test_real_sftp_inventory_hop_uses_ssh_forwarding(tmp_path):
    from ophion.transfer.settings import TransferSettings
    with ExitStack() as stack:
        route = Route(tmp_path, stack, aliases=True)
        destination, hops = hosts(route)
        hops[0].protocol = 'sftp'
        hops[0].metadata['transfer'] = TransferSettings(initial_remote_dir='/synthetic/files').to_json()
        lease = stack.enter_context(prepare(destination, hops, user_config=route.config,
                                            system_config=tmp_path/'missing'))
        process = start(route, lease)
        for index in range(2):
            route.trust(process, index)
            route.authenticate(process, index)
        route.success(process)
        route.keys(range(2))
        assert hops[0].protocol == 'sftp'


@pytest.mark.parametrize('protocol,destination_leg', [
    ('ftp', False), ('ftps', False), ('rdp', False), ('sftp', True), ('unknown', False)])
def test_non_ssh_routes_rejected_before_preparation(tmp_path, protocol, destination_leg):
    destination, hops, options = simple(tmp_path)
    (destination if destination_leg else hops[0]).protocol = protocol
    with pytest.raises(LinkedSSHError, match='SSH destinations'):
        prepare(destination, hops, **options)


@pytest.mark.parametrize('settings', [{'anonymous': True}, {'timeout_connect': 99},
    {'keepalive_s': 10}, {'tls_verify': 'insecure'}, {'password': 'synthetic-secret'},
    {'future_auth_provider': 'synthetic-provider'}, {'timeout_read': '60'}, []])
def test_incompatible_sftp_metadata_is_not_discarded(tmp_path, settings):
    destination, hops, options = simple(tmp_path)
    hops[0].protocol = 'sftp'
    hops[0].metadata['transfer'] = settings
    with pytest.raises(LinkedSSHError, match='Incompatible SFTP'):
        prepare(destination, hops, **options)


def test_snapshot_drops_comments_in_top_level_and_include(tmp_path):
    destination, hops, options = simple(tmp_path)
    child = tmp_path/'child.conf'
    child.write_text('# synthetic-include-secret\nHost *\n HashKnownHosts yes\n')
    options['user_config'].write_text(f'# synthetic-main-secret\nInclude "{child}"\n')
    with prepare(destination, hops, **options) as lease:
        snapshots = ''.join(path.read_text() for path in lease.directory.iterdir())
        assert 'synthetic-main-secret' not in snapshots
        assert 'synthetic-include-secret' not in snapshots
        assert 'hashknownhosts yes\n' in effective(lease)


@pytest.mark.parametrize('directive', [
    'SetEnv TOKEN="synthetic#secret" # synthetic-comment-secret',
    'LocalCommand echo "synthetic#secret" # synthetic-comment-secret'])
def test_secret_bearing_inactive_directives_never_written(tmp_path, monkeypatch, directive):
    import ophion.linked_ssh as module
    destination, hops, options = simple(tmp_path)
    options['user_config'].write_text('Host inactive.invalid\n ' + directive + '\n')
    writes = []
    original = Path.write_text
    def record(path, value, *args, **kwargs):
        writes.append(value)
        return original(path, value, *args, **kwargs)
    monkeypatch.setattr(Path, 'write_text', record)
    def no_command(*args, **kwargs):
        pytest.fail('Rejected source must not reach OpenSSH evaluation')
    monkeypatch.setattr(module, '_effective', no_command)
    with pytest.raises(LinkedSSHError):
        prepare(destination, hops, **options)
    assert not writes


@pytest.mark.parametrize('key', ['ProxyCommand', 'ProxyJump'])
@pytest.mark.parametrize('active', [False, True])
def test_imported_route_values_are_redacted_but_effective_conflicts_rejected(tmp_path, key, active):
    destination, hops, options = simple(tmp_path)
    scope = '*' if active else '*.onion'
    options['user_config'].write_text(
        f'Host {scope}\n {key} synthetic-route-secret\nHost *\n HashKnownHosts yes\n')
    if active:
        with pytest.raises(LinkedSSHError, match='Effective SSH route'):
            prepare(destination, hops, **options)
    else:
        with prepare(destination, hops, **options) as lease:
            snapshots = ''.join(path.read_text() for path in lease.directory.iterdir())
            assert 'synthetic-route-secret' not in snapshots
            assert 'hashknownhosts yes\n' in effective(lease)
            assert ('ProxyCommand /usr/bin/false' if key == 'ProxyCommand' else
                    'ProxyJump ophion-linked-conflict.invalid') in snapshots


@pytest.mark.parametrize('phase', ['initial', 'include', 'leg-file', 'effective-1', 'effective-2', 'effective-3'])
def test_preparation_cancellation_stops_work_and_cleans_lease(tmp_path, monkeypatch, phase):
    import ophion.linked_ssh as module
    destination, hops, options = simple(tmp_path)
    child = tmp_path/'included'
    child.write_text('Host *\n')
    options['user_config'].write_text(f'Include "{child}"\n')
    cancelled = [phase == 'initial']
    directories, calls = [], []
    original_directory, original_read, original_write = module.tempfile.mkdtemp, module._Preparation.read, Path.write_text
    def directory(*args, **kwargs):
        result = original_directory(*args, **kwargs)
        directories.append(Path(result))
        return result
    def read(state, path):
        result = original_read(state, path)
        if phase == 'include' and path == child:
            cancelled[0] = True
        return result
    def write(path, value, *args, **kwargs):
        result = original_write(path, value, *args, **kwargs)
        if phase == 'leg-file' and path.name == 'leg-0.conf':
            cancelled[0] = True
        return result
    def effective(*args):
        assert not cancelled[0]
        calls.append(args)
        if phase == f'effective-{len(calls)}':
            cancelled[0] = True
        return {'hostname': ['synthetic.invalid'], 'user': ['synthetic'], 'port': ['22']}
    monkeypatch.setattr(module.tempfile, 'mkdtemp', directory)
    monkeypatch.setattr(module._Preparation, 'read', read)
    monkeypatch.setattr(Path, 'write_text', write)
    monkeypatch.setattr(module, '_effective', effective)
    with pytest.raises(LinkedSSHError, match='cancelled'):
        prepare(destination, hops, cancelled=lambda: cancelled[0], **options)
    assert all(not path.exists() for path in directories)
    assert len(calls) == (int(phase[-1]) if phase.startswith('effective-') else 0)
    assert bool(directories) is (phase != 'initial')


@pytest.mark.parametrize('limit', ['files', 'bytes'])
def test_expanded_include_budget_counts_repeated_files(tmp_path, monkeypatch, limit):
    import ophion.linked_ssh as module
    destination, hops, options = simple(tmp_path)
    child = tmp_path/'included'
    child.write_text('#' + 'x'*90 + '\n')
    options['user_config'].write_text((f'Include "{child}"\n') * 4)
    monkeypatch.setattr(module, '_MAX_CONFIG_FILES', 3 if limit == 'files' else 128)
    byte_limit = options['user_config'].stat().st_size + 2 * child.stat().st_size
    monkeypatch.setattr(module, '_MAX_CONFIG_BYTES', byte_limit if limit == 'bytes' else 4*1024*1024)
    directories = []
    reads = []
    original_read = module._Preparation.read
    def read(state, path):
        reads.append(path)
        return original_read(state, path)
    original = module.tempfile.mkdtemp
    def directory(*args, **kwargs):
        result = original(*args, **kwargs)
        directories.append(Path(result))
        return result
    monkeypatch.setattr(module.tempfile, 'mkdtemp', directory)
    monkeypatch.setattr(module._Preparation, 'read', read)
    monkeypatch.setattr(module, '_effective', lambda *_: pytest.fail('Over-budget config reached OpenSSH'))
    with pytest.raises(LinkedSSHError, match='Too many|byte limit'):
        prepare(destination, hops, **options)
    assert directories and all(not path.exists() for path in directories)
    assert reads == [options['user_config']] + [child] * (2 if limit == 'files' else 3)


def test_fifo_config_rejected_without_waiting_for_writer(tmp_path):
    import sys
    fifo = tmp_path/'config-fifo'
    os.mkfifo(fifo, 0o600)
    script = '''
import sys
from pathlib import Path
from ophion.config import HostEntry
from ophion.linked_ssh import LinkedSSHError, prepare
hop = HostEntry('hop.invalid', id='hop')
dest = HostEntry('dest.invalid', id='dest', options={'ProxyCommand': '/usr/bin/false'},
                 metadata={'proxy_jump_ids': ['hop']})
try:
    prepare(dest, [hop], user_config=Path(sys.argv[1]), system_config=Path(sys.argv[2]))
except LinkedSSHError as exc:
    assert str(exc) == 'user SSH configuration: Unsafe ownership or permissions on SSH configuration.'
else:
    raise AssertionError('FIFO config accepted')
'''
    result = subprocess.run([sys.executable, '-c', script, str(fifo), str(tmp_path/'missing')],
                            capture_output=True, text=True, timeout=3)
    assert result.returncode == 0, result.stderr


def test_lease_destination_endpoint_uses_final_effective_configuration(tmp_path):
    destination, hops, options = simple(tmp_path)
    options['user_config'].write_text('Host hop.invalid\n HostName jump.invalid\n User jump_user\n Port 2201\n'
                                      'Host target.invalid\n HostName final.invalid\n User final_user\n Port 2207\n')
    with prepare(destination, hops, **options) as lease:
        assert lease.destination_endpoint == ('final.invalid', 2207, 'final_user')
        assert lease.argv[-1] == 'target.invalid'
        options['user_config'].write_text('Host *\n HostName changed.invalid\n')
        assert lease.destination_endpoint == ('final.invalid', 2207, 'final_user')


def test_closing_native_pty_at_pending_hop_auth_ends_owned_descendants(tmp_path, monkeypatch):
    import signal
    import time
    from tests.fake_sftp import _Server
    empty_requests = []
    original_auth = _Server.check_auth_password
    def observe_auth(server, username, password):
        empty_requests.append(password == '')
        return original_auth(server, username, password)
    monkeypatch.setattr(_Server, 'check_auth_password', observe_auth)
    with ExitStack() as stack:
        route = Route(tmp_path, stack, hops=2, aliases=True)
        lease = lease_for(route)
        process = start(route, lease)
        route.trust(process, 0)
        process.expect_exact(f"{route.nodes[0][2]}@{route.nodes[0][4]}'s password:")
        def running(pid):
            try:
                return Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()[0] != 'Z'
            except FileNotFoundError:
                return False
        pending, owned = [process.pid], []
        while pending:
            owned.extend(pending)
            children = []
            for pid in pending:
                path = Path(f'/proc/{pid}/task/{pid}/children')
                if path.exists():
                    children.extend(int(value) for value in path.read_text().split())
            pending = children
        assert len(owned) >= 3
        # Emergency fixture cleanup only runs after the native-close assertion.
        def cleanup():
            for pid in owned:
                if running(pid):
                    try:
                        os.kill(pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
        stack.callback(cleanup)
        # Close only the controlling PTY master. pexpect.close() would send
        # additional signals and conceal whether native terminal teardown works.
        process.ptyproc.fileobj.close()
        process.ptyproc.closed = process.closed = True
        process.ptyproc.fd = process.child_fd = -1
        deadline = time.monotonic() + 2
        while any(running(pid) for pid in owned) and time.monotonic() < deadline:
            time.sleep(.02)
        assert not any(running(pid) for pid in owned), 'SSH descendants survived controlling PTY closure'
        process.isalive()  # reap the direct child only after observing termination
        # OpenSSH can submit an empty password when its native prompt sees EOF.
        assert all(empty_requests)
        assert len(empty_requests) == route.nodes[0][1].password_attempts
        assert all(server.password_attempts == 0 for _name, server, _user, _password, _identity in route.nodes[1:])
        assert all(server.sessions_opened == 0 for _name, server, _user, _password, _identity in route.nodes)
        lease.close()
        assert not lease.directory.exists()


@pytest.mark.parametrize('case', ['valid', 'sftp', 'protocol', 'transfer', 'ids', 'guard', 'policy'])
def test_validate_explicit_is_shared_and_performs_no_io(tmp_path, monkeypatch, case):
    import ophion.linked_ssh as module
    destination, hops, _options = simple(tmp_path)
    if case == 'sftp':
        hops[0].protocol = 'sftp'
    elif case == 'protocol':
        destination.protocol = 'sftp'
    elif case == 'transfer':
        hops[0].protocol = 'sftp'
        hops[0].metadata['transfer'] = {'anonymous': True}
    elif case == 'ids':
        destination.metadata['proxy_jump_ids'] = ['missing']
    elif case == 'guard':
        destination.options.clear()
    elif case == 'policy':
        hops[0].options['PermitLocalCommand'] = 'no'
    def no_io(*args, **kwargs):
        pytest.fail('Pure explicit validation performed filesystem/process work')
    monkeypatch.setattr(module.shutil, 'which', no_io)
    monkeypatch.setattr(module.tempfile, 'mkdtemp', no_io)
    monkeypatch.setattr(module.subprocess, 'run', no_io)
    monkeypatch.setattr(module.os, 'open', no_io)
    if case in {'valid', 'sftp'}:
        assert module.validate_explicit(destination, hops) is None
    else:
        with pytest.raises(LinkedSSHError) as explicit:
            module.validate_explicit(destination, hops)
        with pytest.raises(LinkedSSHError) as prepared:
            prepare(destination, hops)
        assert str(prepared.value) == str(explicit.value)


def native_options(program, config, target, *arguments):
    """Native oracle: expand configuration only, never start a connection."""
    result = subprocess.run([program, '-G', '-F', str(config), *arguments, target],
                            stdin=subprocess.DEVNULL, capture_output=True, text=True,
                            timeout=5, check=True)
    values = {}
    for line in result.stdout.splitlines():
        key, _, value = line.partition(' ')
        if key not in {'proxycommand', 'proxyjump'}:
            values.setdefault(key, []).append(value)
    return values


@pytest.mark.parametrize('directive', [
    'User harmless # synthetic-comment-secret',
    'IdentityFile "synthetic#filename"',
    "IdentityFile 'synthetic # filename' # synthetic-comment-secret",
    'IdentityFile synthetic#filename # synthetic-comment-secret',
    r'IdentityFile synthetic\#filename # synthetic-comment-secret',
    r'IdentityFile synthetic\ filename # synthetic-comment-secret',
    r'IdentityFile synthetic\ #filename # synthetic-comment-secret',
    r'IdentityFile synthetic\  # synthetic-comment-secret',
    'IdentityFile "synthetic\\\"filename" # synthetic-comment-secret',
    'HashKnownHosts = yes # synthetic-comment-secret',
    'UserKnownHostsFile "synthetic # known hosts" "other#known" # synthetic-comment-secret',
])
@pytest.mark.parametrize('scope', ['*', 'inactive.invalid'])
def test_valid_config_syntax_preserves_native_options_and_drops_comments(tmp_path, directive, scope):
    destination, hops, options = simple(tmp_path)
    options['user_config'].write_text(
        '# synthetic-full-comment-secret "unclosed\n'
        f'Host {scope} # synthetic-comment-secret\n {directive}\n')
    with prepare(destination, hops, **options) as lease:
        for index, host in enumerate([*hops, destination]):
            original = native_options(lease.argv[0], options['user_config'], host.alias)
            generated = native_options(lease.argv[0], lease.directory/f'leg-{index}.conf', host.alias)
            assert generated == original
        snapshots = ''.join(path.read_text() for path in lease.directory.iterdir())
        assert 'synthetic-comment-secret' not in snapshots
        assert 'synthetic-full-comment-secret' not in snapshots
        if 'filename' in directive:
            assert 'filename' in snapshots  # Literal path content is not a comment.


@pytest.mark.parametrize('filename,quoting', [
    ('included # config', 'double'), ('included # config', 'single'),
    ('included#config', 'bare'), ('included config', 'escaped-space'),
])
def test_quoted_include_snapshot_matches_native_for_each_leg(tmp_path, filename, quoting):
    destination, hops, options = simple(tmp_path)
    child = tmp_path/filename
    child.write_text('# synthetic-child-comment\nHost target.invalid\n'
                     ' User target_user # synthetic-inline-comment\n'
                     ' IdentityFile "synthetic # identity"\n'
                     'Host hop.invalid\n User hop_user\n')
    argument = str(child)
    if quoting == 'double':
        argument = f'"{argument}"'
    elif quoting == 'single':
        argument = f"'{argument}'"
    elif quoting == 'escaped-space':
        argument = argument.replace(' ', '\\ ')
    options['user_config'].write_text(f'Include {argument} # synthetic-include-comment\n'
                                      'Host *\n StrictHostKeyChecking yes\n')
    with prepare(destination, hops, **options) as lease:
        for index, host in enumerate([*hops, destination]):
            expected = native_options(lease.argv[0], options['user_config'], host.alias)
            assert native_options(lease.argv[0], lease.directory/f'leg-{index}.conf', host.alias) == expected
            assert expected['user'] == ['hop_user' if index == 0 else 'target_user']
        snapshots = ''.join(path.read_text() for path in lease.directory.iterdir())
        for comment in ('synthetic-child-comment', 'synthetic-inline-comment', 'synthetic-include-comment'):
            assert comment not in snapshots
        child.write_text('Host *\n User replacement_user\n')
        assert 'user target_user\n' in effective(lease)


@pytest.mark.parametrize('filename', ['synthetic # identity', 'synthetic"identity', r'synthetic\#identity'])
def test_inventory_identity_filename_is_literal_and_metadata_is_not_config(tmp_path, filename):
    destination, hops, options = simple(tmp_path)
    identity = str(tmp_path/filename)
    Path(identity).write_text('synthetic identity placeholder for configuration expansion\n')
    for host in [*hops, destination]:
        host.options['IdentityFile'] = identity
        host.options['notes'] = 'synthetic-private-note\nLocalCommand never-run'
        host.metadata['notes'] = 'synthetic-private-metadata # "'
    with prepare(destination, hops, **options) as lease:
        for index, host in enumerate([*hops, destination]):
            expected = native_options(lease.argv[0], options['user_config'], host.alias, '-i', identity)
            actual = native_options(lease.argv[0], lease.directory/f'leg-{index}.conf', host.alias)
            assert actual == expected
            assert actual['identityfile'] == [identity]
        snapshots = ''.join(path.read_text() for path in lease.directory.iterdir())
        assert 'synthetic-private-note' not in snapshots
        assert 'synthetic-private-metadata' not in snapshots
        assert 'never-run' not in snapshots


@pytest.mark.parametrize('source', ['user', 'system'])
@pytest.mark.parametrize('included', [False, True])
@pytest.mark.parametrize('directive', ['SetEnv TOKEN="synthetic#private-value"',
                                      'LocalCommand echo "synthetic#private-value"'])
def test_config_error_reports_source_line_directive_without_private_data(tmp_path, monkeypatch, source, included, directive):
    import ophion.linked_ssh as module
    destination, hops, options = simple(tmp_path)
    path = tmp_path/'synthetic-private-path'
    path.write_text('# discarded\nHost inactive.invalid\n ' + directive + '\n')
    if included:
        top = tmp_path/'outer-config'
        top.write_text(f'Include "{path}"\n')
        options[source + '_config'] = top
    else:
        options[source + '_config'] = path
    def no_effective(*args, **kwargs):
        pytest.fail('Forbidden directives reached native evaluation')
    monkeypatch.setattr(module, '_effective', no_effective)
    with pytest.raises(LinkedConfigError) as caught:
        prepare(destination, hops, **options)
    message = str(caught.value)
    assert source + ' SSH configuration' in message
    assert 'line 3' in message
    assert directive.split()[0].lower() in message.lower()
    assert 'synthetic#private-value' not in message + repr(caught.value)
    assert 'synthetic-private-path' not in message + repr(caught.value)
    if included:
        assert 'included file' in message


@pytest.mark.parametrize('index', [0, 1])
@pytest.mark.parametrize('key,value', [
    ('LocalCommand', 'echo "synthetic#private-value"'),
    ('SetEnv', 'TOKEN="synthetic#private-value"'),
    ('IdentityAgent', '$synthetic-private-value'),
    ('User', 'synthetic-private-value\nLocalCommand unsafe'),
    ('IdentityFile', 'synthetic-private-value\x00key'),
])
def test_unsafe_inventory_errors_identify_leg_without_copying_values(tmp_path, monkeypatch, index, key, value):
    import ophion.linked_ssh as module
    destination, hops, _options = simple(tmp_path)
    [hops[0], destination][index].options[key] = value
    def no_io(*args, **kwargs):
        pytest.fail('Invalid Inventory inputs reached filesystem or process work')
    monkeypatch.setattr(module.tempfile, 'mkdtemp', no_io)
    monkeypatch.setattr(module.subprocess, 'run', no_io)
    with pytest.raises(LinkedConfigError) as caught:
        prepare(destination, hops)
    message = str(caught.value)
    assert ('ProxyJump hop 1' if index == 0 else 'destination') in message
    assert key.lower() in message.lower()
    assert 'synthetic' not in message + repr(caught.value)


@pytest.mark.parametrize('key', ['ProxyCommand', 'ProxyJump'])
@pytest.mark.parametrize('value', ['none', '"none"', 'none # synthetic-comment-secret'])
def test_only_raw_none_disables_imported_route(tmp_path, key, value):
    destination, hops, options = simple(tmp_path)
    options['user_config'].write_text(f'Host *\n {key} {value}\n')
    if value == 'none':
        with prepare(destination, hops, **options) as lease:
            assert 'stricthostkeychecking' in effective(lease)
    else:
        with pytest.raises(LinkedSSHError, match='Effective SSH route') as caught:
            prepare(destination, hops, **options)
        assert 'synthetic-comment-secret' not in str(caught.value)


def test_native_rejection_points_to_original_include_line_without_stderr_values(tmp_path):
    destination, hops, options = simple(tmp_path)
    child = tmp_path/'synthetic-private-path'
    child.write_text('# discarded\nHost *\n Port synthetic-private-value\n')
    options['user_config'].write_text(f'# discarded\nInclude "{child}"\n')
    with pytest.raises(LinkedConfigError) as caught:
        prepare(destination, hops, **options)
    message = str(caught.value)
    assert 'user SSH configuration' in message
    assert 'included file' in message
    assert 'line 3' in message
    assert 'port' in message.lower()
    assert 'ProxyJump hop 1' in message
    assert 'synthetic-private' not in message + repr(caught.value)


@pytest.mark.parametrize('name, pattern', [('literal#name', r'literal\#name'),
                                         ('literal?name', r'literal\?name'),
                                         ('literal*name', r'literal\*name')])
def test_include_preserves_native_glob_escapes(tmp_path, name, pattern):
    destination, hops, options = simple(tmp_path)
    (tmp_path/name).write_text('Port 2237\n')
    options['user_config'].write_text(f'Include "{tmp_path / pattern}" # local comment\n')
    with prepare(destination, hops, **options) as lease:
        expected = native_options(lease.argv[0], options['user_config'], destination.alias)
        assert expected['port'] == ['2237']
        assert native_options(lease.argv[0], lease.directory/'leg-1.conf', destination.alias) == expected


def test_hash_in_active_command_is_redacted_and_identifies_shared_source(tmp_path):
    destination, hops, options = simple(tmp_path)
    options['system_config'].write_text('Host target.invalid\n ProxyCommand synthetic#private\n')
    with pytest.raises(LinkedConfigError) as error:
        prepare(destination, hops, **options)
    detail = str(error.value)
    assert 'SSH destination' in detail and 'system SSH configuration, line 2 (proxycommand)' in detail
    assert 'synthetic#private' not in detail
