"""Real OpenSSH tty trust decisions across disposable loopback ProxyJump routes."""
from __future__ import annotations

import base64
from contextlib import ExitStack
import hashlib
import os
from pathlib import Path
import shutil

import paramiko
import pexpect
import pytest

from tests.fake_sftp import FakeSftpServer


def fingerprint(key):
    digest = hashlib.sha256(key.asbytes()).digest()
    return 'SHA256:' + base64.b64encode(digest).decode().rstrip('=')


class Route:
    def __init__(self, root: Path, stack: ExitStack, hops=1, aliases=False):
        self.root, self.stack, self.aliases = root, stack, aliases
        self.known = root / 'known_hosts'
        self.config = root / 'ssh_config'
        global_known = root / 'system_known_hosts'
        global_known.touch(mode=0o600)
        self.nodes = []
        for index in range(hops + 1):
            directory = root / str(index)
            directory.mkdir()
            user = f'route_user_{index}'
            password = f'synthetic-route-password-{index}'
            server = stack.enter_context(FakeSftpServer(directory, users={user: password}))
            name = f'hop{index}' if index < hops else 'destination'
            identity = f'synthetic-key-{index}' if aliases else f'[127.0.0.1]:{server.port}'
            self.nodes.append((name, server, user, password, identity))
        self.config.write_text(''.join(
            f'Host {name}\n HostName 127.0.0.1\n Port {server.port}\n User {user}\n'
            + (f' HostKeyAlias {identity}\n' if aliases else '')
            for name, server, user, _password, identity in self.nodes
        ) + f'''Host *
 UserKnownHostsFile "{self.known}"
 GlobalKnownHostsFile "{global_known}"
 StrictHostKeyChecking ask
 CheckHostIP no
 HashKnownHosts no
 UpdateHostKeys no
 IdentityAgent none
 PubkeyAuthentication no
 PreferredAuthentications password
 PasswordAuthentication yes
 NumberOfPasswordPrompts 1
 ConnectTimeout 3
 ConnectionAttempts 1
 LogLevel INFO
''')

    def seed(self, index, *, wrong=False):
        _name, server, _user, _password, identity = self.nodes[index]
        key = paramiko.ECDSAKey.generate() if wrong else server.host_key
        with self.known.open('a') as stream:
            stream.write(f'{identity} {key.get_name()} {key.get_base64()}\n')
        return key

    def start(self, *, original_wrapper=False):
        from ophion.gtkui.terminal.route_trust import interactive_command
        ssh = shutil.which('ssh')
        assert ssh, 'OpenSSH is mandatory for route integration'
        original = ['sshpass', '-e', ssh, '-F', str(self.config), '-J',
                    ','.join(node[0] for node in self.nodes[:-1]), 'destination', 'printf OPHION_ROUTE_OK']
        env = dict(os.environ, HOME=str(self.root), LC_ALL='C',
                   SSHPASS='synthetic-target-password-must-not-reach-hops',
                   SSH_ASKPASS='/bin/false', SSH_ASKPASS_REQUIRE='force')
        env.pop('SSH_AUTH_SOCK', None)
        argv, envv = interactive_command(original, [f'{key}={value}' for key, value in env.items()])
        assert argv == original[2:]
        environment = dict(item.split('=', 1) for item in envv)
        assert 'SSHPASS' not in environment
        assert environment['SSH_ASKPASS_REQUIRE'] == 'never'
        if original_wrapper:
            assert shutil.which('sshpass'), 'sshpass is mandatory for the pre-fix reproduction'
            argv, environment = original, env
        process = pexpect.spawn(argv[0], argv[1:], env=environment, encoding='utf-8',
                                timeout=8, echo=False)
        self.stack.callback(process.close, force=True)
        return process

    def trust(self, process, index, answer='yes'):
        _name, server, _user, _password, _identity = self.nodes[index]
        process.expect_exact('Are you sure you want to continue connecting')
        assert fingerprint(server.host_key) in process.before
        assert server.password_attempts == 0
        process.sendline(answer)

    def authenticate(self, process, index):
        _name, _server, user, password, identity = self.nodes[index]
        address = identity if self.aliases else '127.0.0.1'
        process.expect_exact(f"{user}@{address}'s password:")
        # A trusted route must not have silently asked another trust question.
        assert 'Are you sure you want to continue connecting' not in process.before
        process.sendline(password)

    def success(self, process, attempts=1):
        process.expect_exact('OPHION_ROUTE_OK')
        process.expect(pexpect.EOF)
        process.close()
        assert process.exitstatus == 0
        for _name, server, _user, _password, _identity in self.nodes:
            assert server.password_attempts == attempts
        for index, (_name, server, _user, _password, _identity) in enumerate(self.nodes):
            if index < len(self.nodes) - 1:
                assert server.sessions_opened == 0
                assert set(server.forwards.values()) == {('127.0.0.1', self.nodes[index + 1][1].port)}
            else:
                assert server.exec_commands == ['printf OPHION_ROUTE_OK'] * attempts

    def keys(self, expected):
        keys = paramiko.HostKeys(str(self.known)) if self.known.exists() else paramiko.HostKeys()
        assert set(keys.keys()) == {self.nodes[index][4] for index in expected}
        for index in expected:
            _name, server, _user, _password, identity = self.nodes[index]
            assert keys[identity][server.host_key.get_name()] == server.host_key


@pytest.fixture
def route(tmp_path):
    with ExitStack() as stack:
        yield Route(tmp_path, stack)


def test_unknown_jump_and_target_require_separate_native_trust_and_passwords(route):
    process = route.start()
    for index in range(2):
        route.trust(process, index)
        route.authenticate(process, index)
    route.success(process)
    route.keys([0, 1])


def test_trusted_route_has_no_trust_prompt_and_uses_distinct_accounts(route):
    for index in range(2):
        route.seed(index)
    before = route.known.read_bytes()
    process = route.start()
    for index in range(2):
        route.authenticate(process, index)
    route.success(process)
    assert route.known.read_bytes() == before
    route.keys([0, 1])


@pytest.mark.parametrize('rejected', [0, 1])
def test_reject_unknown_key_never_authenticates_that_hop(route, rejected):
    process = route.start()
    for index in range(rejected):
        route.trust(process, index)
        route.authenticate(process, index)
    route.trust(process, rejected, 'no')
    process.expect(pexpect.EOF)
    process.close()
    assert process.exitstatus != 0
    assert 'Host key verification failed' in process.before
    for index in range(rejected, 2):
        assert route.nodes[index][1].password_attempts == 0
        assert route.nodes[index][1].sessions_opened == 0
    route.keys(range(rejected))


@pytest.mark.parametrize('changed', [0, 1])
def test_changed_key_is_blocked_without_overwriting_trust(route, changed):
    for index in range(2):
        route.seed(index, wrong=index == changed)
    before = route.known.read_bytes()
    process = route.start()
    for index in range(changed):
        route.authenticate(process, index)
    process.expect_exact('REMOTE HOST IDENTIFICATION HAS CHANGED')
    process.expect(pexpect.EOF)
    assert fingerprint(route.nodes[changed][1].host_key) in process.before
    process.close()
    assert process.exitstatus != 0
    assert route.known.read_bytes() == before
    for index in range(changed, 2):
        assert route.nodes[index][1].password_attempts == 0
        assert route.nodes[index][1].sessions_opened == 0


def test_host_key_alias_stores_exact_alias_for_jump_and_target(tmp_path):
    with ExitStack() as stack:
        route = Route(tmp_path, stack, aliases=True)
        process = route.start()
        for index in range(2):
            route.trust(process, index)
            route.authenticate(process, index)
        route.success(process)
        route.keys([0, 1])
        assert '[127.0.0.1]' not in route.known.read_text()


def test_two_jump_hops_each_require_their_own_key_and_account(tmp_path):
    with ExitStack() as stack:
        route = Route(tmp_path, stack, hops=2)
        process = route.start()
        for index in range(3):
            route.trust(process, index)
            route.authenticate(process, index)
        route.success(process)
        route.keys([0, 1, 2])


@pytest.mark.parametrize('unknown', [0, 1])
def test_only_unknown_route_member_requires_native_trust(route, unknown):
    route.seed(1 - unknown)
    process = route.start()
    for index in range(2):
        if index == unknown:
            route.trust(process, index)
        route.authenticate(process, index)
    route.success(process)
    route.keys([0, 1])


@pytest.mark.parametrize('revoked', [0, 1])
def test_revoked_key_refuses_authentication_without_rewriting_file(route, revoked):
    for index in range(2):
        route.seed(index)
    lines = route.known.read_text().splitlines(keepends=True)
    lines[revoked] = '@revoked ' + lines[revoked]
    route.known.write_text(''.join(lines))
    before = route.known.read_bytes()
    process = route.start()
    for index in range(revoked):
        route.authenticate(process, index)
    process.expect_exact('REVOKED HOST KEY DETECTED')
    process.expect(pexpect.EOF)
    process.close()
    assert process.exitstatus != 0
    assert route.known.read_bytes() == before
    for index in range(revoked, 2):
        assert route.nodes[index][1].password_attempts == 0
        assert route.nodes[index][1].sessions_opened == 0


@pytest.mark.parametrize('policy', ['StrictHostKeyChecking yes', 'BatchMode yes'])
def test_explicit_noninteractive_trust_policy_remains_fail_closed(route, policy):
    route.config.write_text(route.config.read_text().replace('StrictHostKeyChecking ask', policy))
    process = route.start()
    process.expect(pexpect.EOF)
    output = process.before
    process.close()
    assert process.exitstatus != 0
    assert 'Host key verification failed' in output
    assert 'Are you sure you want to continue connecting' not in output
    assert "'s password:" not in output
    assert not route.known.exists()
    for _name, server, _user, _password, _identity in route.nodes:
        assert server.password_attempts == 0
        assert server.sessions_opened == 0


def test_hashed_known_hosts_reused_on_reconnect_without_new_trust(route):
    route.config.write_text(route.config.read_text().replace('HashKnownHosts no', 'HashKnownHosts yes'))
    process = route.start()
    for index in range(2):
        route.trust(process, index)
        route.authenticate(process, index)
    route.success(process)
    before = route.known.read_bytes()
    keys = paramiko.HostKeys(str(route.known))
    assert len(keys) == 2
    assert all(identity.startswith('|1|') for identity in keys)
    for _name, server, _user, _password, identity in route.nodes:
        assert identity not in route.known.read_text()
        assert keys.lookup(identity)[server.host_key.get_name()] == server.host_key
    process = route.start()
    for index in range(2):
        route.authenticate(process, index)
    route.success(process, attempts=2)
    assert route.known.read_bytes() == before


def test_known_hosts_write_failure_warns_without_claiming_persistence(route):
    # A directory is unwritable as a host-key file even under a privileged test runner.
    route.known.mkdir()
    process = route.start()
    for index in range(2):
        route.trust(process, index)
        process.expect_exact('Failed to add the host to the list of known hosts')
        assert str(route.known) in process.before + process.readline()
        route.authenticate(process, index)
    route.success(process)
    assert route.known.is_dir()
    assert list(route.known.iterdir()) == []


def test_original_sshpass_wrapper_cannot_offer_unknown_jump_trust(route):
    process = route.start(original_wrapper=True)
    process.expect(pexpect.EOF)
    output = process.before
    process.close()
    assert process.exitstatus != 0
    assert 'OPHION_ROUTE_OK' not in output
    assert not route.known.exists()
    for _name, server, _user, _password, _identity in route.nodes:
        assert server.password_attempts == 0
        assert server.sessions_opened == 0
    assert 'Host key verification failed' in output or process.exitstatus == 6
