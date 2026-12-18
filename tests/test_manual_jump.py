"""Explicit Manual -J parsing and private preparation, using safe local ssh -G."""
import os
from pathlib import Path
import subprocess
from unittest.mock import Mock

import pytest

from ophion.config import HostEntry
from ophion.linked_ssh import LinkedConfigError, LinkedSSHError, ManualNativeRequired, prepare_manual
from ophion.manual_jump import parse_chain


@pytest.fixture
def config(tmp_path):
    path = tmp_path/'config'
    path.write_text('Host jump\n HostName jump.invalid\n User jump_config_user\n Port 2201\n'
                    'Host destination\n HostName destination.invalid\n User destination_user\n Port 2202\n'
                    'Host *\n StrictHostKeyChecking ask\n PasswordAuthentication yes\n')
    path.chmod(0o600)
    return dict(user_config=path, system_config=tmp_path/'missing')


def host(chain='jump', **options):
    return HostEntry('destination', options={'ProxyJump': chain, **options})


def effective(lease, index, target):
    result = subprocess.run([lease.argv[0], '-G', '-F', str(lease.directory/f'leg-{index}.conf'), target],
                            capture_output=True, text=True, timeout=5, check=True)
    return dict(line.split(' ', 1) for line in result.stdout.splitlines())


@pytest.mark.parametrize('chain,expected', [
    ('jump', [('jump', {})]),
    ('alice@jump:2200', [('jump', {'User': 'alice', 'Port': '2200'})]),
    ('ssh://al%69ce@jump:2200/', [('jump', {'User': 'alice', 'Port': '2200'})]),
    ('alice@[::1]:2200', [('::1', {'User': 'alice', 'Port': '2200'})]),
    ('ssh://alice@[2001:db8::1]:22', [('2001:db8::1', {'User': 'alice', 'Port': '22'})]),
    ('jump:ssh,other:', [('jump', {'Port': '22'}), ('other', {})]),
])
def test_parse_preserves_explicit_hop_semantics_without_inventory_ids(chain, expected):
    hops = parse_chain(chain)
    assert [(entry.alias, entry.options) for entry in hops] == expected
    assert all(entry.id == '' and entry.metadata == {} for entry in hops)


@pytest.mark.parametrize('chain', ['', 'none', 'jump,none', ',jump', 'jump,', 'jump,,other',
    'jump:0', 'jump:65536', 'jump:no-such-service', '-oProxyCommand=x', 'a;touch',
    'a$(id)', 'a`id`', 'a b', 'a\njump', 'a\x00jump', 'ssh://u%24ser@jump',
    'ssh://u%0a@jump', 'ssh://u%xx@jump', '@jump', 'jump#ignored', 'jump/extra',
    'ssh://jump/path', 'a@b@jump', '[::1', '::1', 'jump,'*17])
def test_invalid_or_injection_never_falls_back(chain, config):
    with pytest.raises(LinkedConfigError) as caught:
        prepare_manual(host(chain), **config)
    assert not isinstance(caught.value, ManualNativeRequired)


def test_per_leg_alias_options_user_port_and_only_destination_prompt(config, monkeypatch):
    import ophion.linked_ssh as module
    monkeypatch.setattr(module, 'password_client_supported', lambda program: os.stat(program))
    destination = host('explicit@jump:2222', IdentityFile='/synthetic/destination-key')
    with prepare_manual(destination, **config) as lease:
        hop = effective(lease, 0, 'explicit@jump')
        dest = effective(lease, 1, 'destination')
        assert (hop['hostname'], hop['user'], hop['port']) == ('jump.invalid', 'explicit', '2222')
        assert '/synthetic/destination-key' not in hop['identityfile']
        assert dest['identityfile'] == '/synthetic/destination-key'
        assert lease.destination_endpoint == ('destination.invalid', 2202, 'destination_user')
        assert lease.password_prompts == (None, "destination_user@destination.invalid's password: ")
        assert lease.proxy_commands[0][-1] == 'explicit@jump'
        assert destination.options['ProxyJump'] == 'explicit@jump:2222'
    assert not lease.directory.exists()


@pytest.mark.parametrize('chain', ['jump', 'ssh://alice@jump:2222', 'alice@[::1]:2222',
                                   'alice@[2001:db8::1]:2222', 'jump:ssh,other'])
def test_supported_native_grammar_creates_private_route(chain, config):
    with prepare_manual(host(chain), **config) as lease:
        assert len(lease.proxy_commands) == len(chain.split(','))
        assert lease.argv[1] == '-F'


@pytest.mark.parametrize('line', ['Match host *\n User synthetic', 'ControlMaster auto',
    'IdentityAgent $SSH_AUTH_SOCK', 'PermitLocalCommand no', 'Host destination\n ProxyJump inherited',
    'Host jump\n ProxyCommand /usr/bin/false'])
def test_unsupported_local_configuration_requests_original_native_route(config, line):
    config['user_config'].write_text(config['user_config'].read_text() + '\nHost *\n' + line + '\n')
    with pytest.raises(ManualNativeRequired) as caught:
        prepare_manual(host(), **config)
    assert str(caught.value) == 'This Manual route requires the original native OpenSSH configuration.'


@pytest.mark.parametrize('kind', ['quote', 'permissions', 'cancelled', 'invalid-effective'])
def test_unsafe_or_cancelled_is_not_native_fallback(config, kind):
    if kind == 'quote':
        config['user_config'].write_text('Host *\n IdentityFile "unclosed\n')
    elif kind == 'permissions':
        config['user_config'].chmod(0o666)
    elif kind == 'cancelled':
        config['cancelled'] = lambda: True
    else:
        config['user_config'].write_text('Host *\n HostName unsafe;name\n')
    with pytest.raises(LinkedSSHError) as caught:
        prepare_manual(host(), **config)
    assert not isinstance(caught.value, ManualNativeRequired)


@pytest.mark.parametrize('chain,alias', [('jump,jump', 'destination'), ('destination', 'destination')])
def test_native_loop_rejection_is_not_bypassed(tmp_path, chain, alias):
    path = tmp_path/'empty'
    path.touch(mode=0o600)
    destination = HostEntry(alias, options={'ProxyJump': chain})
    with pytest.raises(LinkedConfigError, match='OpenSSH rejected'):
        prepare_manual(destination, user_config=path, system_config=tmp_path/'missing')


def test_invalid_chain_rejected_before_unsupported_config_fallback(config, monkeypatch):
    config['user_config'].write_text('Match exec false\n User synthetic\n')
    with pytest.raises(LinkedConfigError):
        prepare_manual(host('jump:0'), **config)


def test_native_fallback_cleans_partial_files(config, monkeypatch):
    import ophion.linked_ssh as module
    directories = []
    original = module.tempfile.mkdtemp
    def created(*args, **kwargs):
        result = original(*args, **kwargs)
        directories.append(Path(result))
        return result
    monkeypatch.setattr(module.tempfile, 'mkdtemp', created)
    config['user_config'].write_text('Match host *\n User synthetic\n')
    with pytest.raises(ManualNativeRequired):
        prepare_manual(host(), **config)
    assert directories and all(not item.exists() for item in directories)


def test_missing_chain_or_proxycommand_never_creates_direct_lease(config):
    for destination in (HostEntry('destination'), host(ProxyCommand='none'),
                        host(proxy_jump='other'), host(ProxyCommand='command')):
        with pytest.raises(LinkedConfigError):
            prepare_manual(destination, **config)


def test_cancelled_does_no_subprocess_or_temp_files(config, monkeypatch):
    import ophion.linked_ssh as module
    run = Mock(side_effect=AssertionError('unexpected process'))
    monkeypatch.setattr(module.subprocess, 'run', run)
    monkeypatch.setattr(module.tempfile, 'mkdtemp', run)
    with pytest.raises(LinkedSSHError, match='cancelled'):
        prepare_manual(host(), cancelled=lambda: True, **config)
    run.assert_not_called()


@pytest.mark.parametrize('chain', ['ssh://alice@[::1]:2222', 'ssh://alice@[2001:db8::1]:2222/'])
def test_uri_ipv6_follows_installed_openssh_rejection(config, chain):
    native = subprocess.run(['ssh', '-G', '-F', '/dev/null', '-J', chain, 'destination.invalid'],
                            capture_output=True, text=True, timeout=5)
    if native.returncode:
        with pytest.raises(LinkedConfigError, match='OpenSSH rejected'):
            prepare_manual(host(chain), **config)
    else:
        with prepare_manual(host(chain), **config) as lease:
            assert len(lease.proxy_commands) == 1


@pytest.mark.parametrize('count', [1, 2])
def test_real_manual_chain_preserves_alias_trust_and_independent_accounts(tmp_path, count):
    from contextlib import ExitStack
    from tests.test_proxyjump_route import Route
    from tests.test_linked_ssh import start
    with ExitStack() as stack:
        route = Route(tmp_path, stack, hops=count, aliases=True)
        route.config.chmod(0o600)
        chain = ','.join(node[0] for node in route.nodes[:-1])
        destination = host(chain)
        lease = stack.enter_context(prepare_manual(destination, user_config=route.config,
                                                   system_config=tmp_path/'missing'))
        assert all(value is None for value in lease.password_prompts[:-1])
        process = start(route, lease)
        for index in range(count + 1):
            route.trust(process, index)
            route.authenticate(process, index)
        route.success(process)
        route.keys(range(count + 1))
        assert destination.id == '' and destination.metadata == {}
    assert not lease.directory.exists()


def test_unsupported_native_client_disables_every_saved_prompt(config, monkeypatch):
    import ophion.linked_ssh as module
    monkeypatch.setattr(module, 'password_client_supported', lambda _program: None)
    with prepare_manual(host(), **config) as lease:
        assert lease.password_prompts == (None, None)
        assert lease.password_client is None


def test_match_exec_never_executed_by_preparation(config, tmp_path):
    sentinel = tmp_path/'must-not-exist'
    config['user_config'].write_text(f'Match exec "touch {sentinel}"\n User synthetic\n')
    with pytest.raises(ManualNativeRequired):
        prepare_manual(host(), **config)
    assert not sentinel.exists()


@pytest.mark.parametrize('line', ['Match', 'Host *\n User "invalid'])
def test_invalid_config_is_not_native_required(config, line):
    config['user_config'].write_text(line + '\n')
    with pytest.raises(LinkedConfigError):
        prepare_manual(host(), **config)


def test_effective_hop_matches_original_native_user_port_precedence(config):
    with prepare_manual(host('explicit@jump:2222'), **config) as lease:
        native = subprocess.run([lease.argv[0], '-G', '-F', str(config['user_config']),
                                 '-l', 'explicit', '-p', '2222', 'jump'],
                                capture_output=True, text=True, timeout=5, check=True)
        generated = subprocess.run([lease.argv[0], '-G', '-F', str(lease.directory/'leg-0.conf'),
                                    'explicit@jump'], capture_output=True, text=True, timeout=5, check=True)
        assert generated.stdout == native.stdout


@pytest.mark.parametrize('where', ['user', 'system', 'include'])
@pytest.mark.parametrize('directive', ['ForwardX11Trusted yes', 'UnknownSyntheticOption value'])
def test_well_formed_unknown_local_options_preserve_original_native_fallback(config, tmp_path, where, directive):
    if where == 'user':
        path = config['user_config']
    elif where == 'system':
        path = config['system_config']
    else:
        path = tmp_path/'included'
        config['user_config'].write_text(f'Include "{path}"\n')
    path.write_text('Host *\n ' + directive + '\n')
    path.chmod(0o600)
    with pytest.raises(ManualNativeRequired):
        prepare_manual(host(), **config)


@pytest.mark.parametrize('option', ['ForwardX11Trusted', 'UnknownSyntheticOption'])
def test_unknown_inventory_options_still_fail_closed(config, option):
    with pytest.raises(LinkedConfigError) as caught:
        prepare_manual(host(**{option: 'yes'}), **config)
    assert not isinstance(caught.value, ManualNativeRequired)


@pytest.mark.parametrize('line', ['UnknownSyntheticOption "unterminated', 'UnknownSyntheticOption',
                                 'User synthetic\x00value'])
def test_invalid_unknown_local_syntax_is_not_fallback(config, line):
    config['user_config'].write_text('Host *\n ' + line + '\n')
    with pytest.raises(LinkedConfigError):
        prepare_manual(host(), **config)


@pytest.mark.parametrize('jump_user,jump_port', [(None, None), (None, 2200), ('dest_user', 2200),
                                               ('other_user', 2200), ('dest_user', 2201)])
@pytest.mark.parametrize('prefix', ['', 'front,'])
def test_same_host_native_loop_rules_respect_explicit_jump_user_and_port(tmp_path, jump_user, jump_port, prefix):
    config = tmp_path/'config'
    config.write_text('Host *\n User dest_user\n Port 2200\n')
    config.chmod(0o600)
    chain = prefix + ((jump_user + '@') if jump_user else '') + 'shared.invalid'
    if jump_port is not None:
        chain += ':' + str(jump_port)
    native = subprocess.run(['ssh', '-G', '-F', str(config), '-J', chain, 'shared.invalid'],
                            capture_output=True, text=True, timeout=5)
    destination = HostEntry('shared.invalid', options={'ProxyJump': chain})
    if native.returncode:
        with pytest.raises(LinkedConfigError, match='OpenSSH rejected'):
            prepare_manual(destination, user_config=config, system_config=tmp_path/'missing')
    else:
        with prepare_manual(destination, user_config=config, system_config=tmp_path/'missing') as lease:
            assert lease.destination_endpoint == ('shared.invalid', 2200, 'dest_user')
            hop_index = len(chain.split(',')) - 1
            target = ((jump_user + '@') if jump_user else '') + 'shared.invalid'
            hop = effective(lease, hop_index, target)
            assert hop['user'] == (jump_user or 'dest_user')
            assert hop['port'] == str(jump_port or 2200)


def test_documented_default_gssapi_nondelegation_preserved(config):
    config['user_config'].write_text(config['user_config'].read_text() + '\nHost *\n GSSAPIDelegateCredentials no\n')
    with prepare_manual(host(), **config) as lease:
        assert effective(lease, 0, 'jump')['gssapidelegatecredentials'] == 'no'
        assert effective(lease, 1, 'destination')['gssapidelegatecredentials'] == 'no'
    config['user_config'].write_text('Host *\n GSSAPIDelegateCredentials yes\n')
    with pytest.raises(ManualNativeRequired):
        prepare_manual(host(), **config)
    with pytest.raises(LinkedConfigError):
        prepare_manual(host(GSSAPIDelegateCredentials='yes'), **config)
