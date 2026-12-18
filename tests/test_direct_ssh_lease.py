"""Direct/trust preparation contracts using local synthetic OpenSSH -G only."""
import os
from pathlib import Path
from unittest.mock import Mock

import pytest

from ophion.config import HostEntry
from ophion.linked_ssh import LinkedConfigError, LinkedSSHError, ManualNativeRequired, prepare, prepare_direct, prepare_manual


@pytest.fixture
def configs(tmp_path):
    path = tmp_path/'config'
    path.write_text('Host *\n StrictHostKeyChecking ask\n User synthetic_user\n Port 2222\n')
    path.chmod(0o600)
    return dict(user_config=path, system_config=tmp_path/'missing')


@pytest.fixture
def reviewed(monkeypatch):
    import ophion.linked_ssh as module
    info = os.stat('/usr/bin/ssh')
    check = Mock(return_value=info)
    monkeypatch.setattr(module, 'password_client_supported', check)
    return info, check


@pytest.mark.parametrize('mode', ['direct', 'manual', 'linked'])
@pytest.mark.parametrize('password', ['yes', 'no'])
def test_ordered_endpoints_and_single_reviewed_identity(mode, password, configs, reviewed):
    info, check = reviewed
    destination = HostEntry('destination.invalid', id='dest', options={'PasswordAuthentication': password})
    if mode == 'direct':
        lease = prepare_direct(destination, **configs)
        expected = (('destination.invalid', 2222, 'synthetic_user'),)
    elif mode == 'manual':
        destination.options['ProxyJump'] = 'jump1.invalid,other@jump2.invalid:2203'
        lease = prepare_manual(destination, **configs)
        expected = (('jump1.invalid', 2222, 'synthetic_user'), ('jump2.invalid', 2203, 'other'),
                    ('destination.invalid', 2222, 'synthetic_user'))
    else:
        hops = [HostEntry('jump1.invalid', id='one'), HostEntry('jump2.invalid', id='two', options={'User': 'other', 'Port': '2203'})]
        destination.metadata['proxy_jump_ids'] = ['one', 'two']
        destination.options['ProxyCommand'] = '/usr/bin/false'
        lease = prepare(destination, hops, **configs)
        expected = (('jump1.invalid', 2222, 'synthetic_user'), ('jump2.invalid', 2203, 'other'),
                    ('destination.invalid', 2222, 'synthetic_user'))
    with lease:
        assert lease.endpoints == expected
        assert lease.destination_endpoint == expected[-1]
        assert lease.trust_client is info
        check.assert_called_once_with(lease.argv[0])
        if lease.password_client is not None:
            assert lease.password_client is lease.trust_client
        if password == 'no' and mode in {'direct', 'manual'}:
            assert not any(lease.password_prompts)
            assert lease.password_client is None
        if password == 'yes':
            assert lease.password_client is info
        if mode == 'direct':
            assert lease.proxy_commands == ()
            assert lease.argv[-1] == 'destination.invalid'
    assert not lease.directory.exists()


def test_direct_effective_options_preserved(configs, reviewed):
    configs['user_config'].write_text('Host target\n HostName effective.invalid\n User file_user\n Port 2201\n'
                                     'Host *\n StrictHostKeyChecking yes\n ConnectTimeout 7\n')
    destination = HostEntry('target', options={'User': 'explicit_user', 'Port': '2209', 'IdentityFile': '/synthetic/key'})
    before = dict(destination.options)
    with prepare_direct(destination, **configs) as lease:
        assert lease.endpoints == (('effective.invalid', 2209, 'explicit_user'),)
        assert lease.destination_timeout == 7
        assert 'IdentityFile "/synthetic/key"' in (lease.directory/'leg-0.conf').read_text()
        assert destination.options == before


@pytest.mark.parametrize('directive', ['ProxyJump inherited.invalid', 'ProxyCommand /usr/bin/false',
    'Match host *\n User other', 'ForwardX11Trusted yes'])
@pytest.mark.parametrize('where', ['user', 'system', 'include'])
def test_direct_never_discards_inherited_routes_or_unsupported_config(configs, tmp_path, reviewed, directive, where):
    if where == 'include':
        path = tmp_path/'include'
        configs['user_config'].write_text(f'Include "{path}"\n')
    else:
        path = configs[where + '_config']
    path.write_text('Host *\n ' + directive + '\n')
    path.chmod(0o600)
    with pytest.raises(ManualNativeRequired):
        prepare_direct(HostEntry('target'), **configs)


@pytest.mark.parametrize('destination', [HostEntry('target', protocol='sftp'),
    HostEntry('target', metadata={'proxy_jump_ids': []}),
    HostEntry('target', options={'ProxyJump': 'jump'}),
    HostEntry('target', options={'ProxyCommand': '/usr/bin/false'}),
    HostEntry('target', options={'User': 'unsafe;user'}),
    HostEntry('target', options={'UnknownSyntheticOption': 'yes'})])
def test_invalid_or_explicit_routed_direct_input_fails_closed(destination, configs):
    with pytest.raises(LinkedConfigError):
        prepare_direct(destination, **configs)


def test_unsupported_client_cannot_authorize_trust_or_password_channel(configs, monkeypatch):
    import ophion.linked_ssh as module
    checker = Mock(return_value=None)
    monkeypatch.setattr(module, 'password_client_supported', checker)
    with prepare_direct(HostEntry('target'), **configs) as lease:
        assert lease.trust_client is lease.password_client is None
        assert not any(lease.password_prompts)
        assert lease.endpoints == (('target', 2222, 'synthetic_user'),)
    checker.assert_called_once()


def test_cancelled_direct_preparation_creates_nothing(configs, monkeypatch):
    import ophion.linked_ssh as module
    create = Mock(side_effect=AssertionError('unexpected file creation'))
    monkeypatch.setattr(module.tempfile, 'mkdtemp', create)
    with pytest.raises(LinkedSSHError, match='cancelled'):
        prepare_direct(HostEntry('target'), cancelled=lambda: True, **configs)
    create.assert_not_called()


def test_direct_fallback_cleans_lease(configs, monkeypatch):
    import ophion.linked_ssh as module
    directories = []
    original = module.tempfile.mkdtemp
    def create(*args, **kwargs):
        result = original(*args, **kwargs)
        directories.append(Path(result))
        return result
    monkeypatch.setattr(module.tempfile, 'mkdtemp', create)
    configs['user_config'].write_text('Host *\n ProxyJump inherited.invalid\n')
    with pytest.raises(ManualNativeRequired):
        prepare_direct(HostEntry('target'), **configs)
    assert directories and all(not path.exists() for path in directories)


@pytest.mark.parametrize('reviewed_client', [True, False])
@pytest.mark.parametrize('policy', ['yes', 'ask', 'accept-new', 'no'])
def test_strict_policy_tightens_every_leg_without_weakening_yes(configs, monkeypatch, reviewed_client, policy):
    import subprocess
    import ophion.linked_ssh as module
    monkeypatch.setattr(module, 'password_client_supported', lambda program: os.stat(program) if reviewed_client else None)
    configs['user_config'].write_text('Host *\n StrictHostKeyChecking ' + policy + '\n')
    destination = HostEntry('target', options={'ProxyJump': 'jump1,jump2'})
    with prepare_manual(destination, **configs) as lease:
        for index, target in enumerate(('jump1', 'jump2', 'target')):
            result = subprocess.run([lease.argv[0], '-G', '-F', str(lease.directory/f'leg-{index}.conf'), target],
                                    capture_output=True, text=True, check=True, timeout=5)
            values = dict(line.split(' ', 1) for line in result.stdout.splitlines())
            assert values['stricthostkeychecking'] == ('true' if policy == 'yes' or not reviewed_client else 'ask')


@pytest.mark.parametrize('known', ['unknown', 'known', 'changed'])
def test_unreviewed_client_real_key_verification_never_adds_or_changes_keys(tmp_path, monkeypatch, known):
    import subprocess
    import ophion.linked_ssh as module
    from contextlib import ExitStack
    from tests.test_proxyjump_route import Route
    monkeypatch.setattr(module, 'password_client_supported', lambda _program: None)
    with ExitStack() as stack:
        route = Route(tmp_path, stack, hops=0, aliases=True)
        route.config.chmod(0o600)
        route.config.write_text(route.config.read_text().replace('StrictHostKeyChecking ask', 'StrictHostKeyChecking no'))
        if known != 'unknown':
            route.seed(0, wrong=known == 'changed')
        before = route.known.read_bytes() if route.known.exists() else b''
        lease = stack.enter_context(prepare_direct(HostEntry('destination'), user_config=route.config,
                                                  system_config=tmp_path/'missing'))
        result = subprocess.run([*lease.argv, 'true'], stdin=subprocess.DEVNULL, capture_output=True,
                                timeout=8, env={**os.environ, 'SSH_ASKPASS_REQUIRE': 'never'})
        assert result.returncode != 0  # No credentials supplied to this synthetic test.
        assert (route.known.read_bytes() if route.known.exists() else b'') == before
        assert route.nodes[0][1].password_attempts == (1 if known == 'known' else 0)
        assert route.nodes[0][1].sessions_opened == 0


def test_reviewed_client_permissive_policy_requires_explicit_native_decision(tmp_path, monkeypatch):
    import ophion.linked_ssh as module
    from contextlib import ExitStack
    from tests.test_proxyjump_route import Route
    from tests.test_linked_ssh import start
    import pexpect
    monkeypatch.setattr(module, 'password_client_supported', lambda program: os.stat(program))
    with ExitStack() as stack:
        route = Route(tmp_path, stack, hops=0, aliases=True)
        route.config.chmod(0o600)
        route.config.write_text(route.config.read_text().replace('StrictHostKeyChecking ask', 'StrictHostKeyChecking accept-new'))
        lease = stack.enter_context(prepare_direct(HostEntry('destination'), user_config=route.config,
                                                  system_config=tmp_path/'missing'))
        process = start(route, lease)
        route.trust(process, 0, 'no')
        process.expect(pexpect.EOF)
        process.close()
        assert process.exitstatus != 0
        assert not route.known.exists()
        assert route.nodes[0][1].password_attempts == 0
