"""One real OpenSSH key/agent login and one native password login per route."""
from contextlib import ExitStack
import os
import subprocess
import unittest

import paramiko
import pexpect
import pytest

from ophion.linked_ssh import prepare
from tests.test_linked_ssh import hosts, start
from tests.test_proxyjump_route import Route
from tests.test_ssh_agent import private_agent


@pytest.mark.parametrize('key_leg', [0, 1], ids=['jump-key', 'destination-key'])
@pytest.mark.parametrize('agent', [False, True], ids=['identity-file', 'local-agent'])
def test_per_leg_key_auth_with_manual_password_peer(tmp_path, key_leg, agent):
    with ExitStack() as stack:
        route = Route(tmp_path, stack, aliases=True)
        route.config.chmod(0o600)
        destination, hops = hosts(route)
        key_host = [*hops, destination][key_leg]
        key = paramiko.ECDSAKey.generate()
        route.nodes[key_leg][1].authorized_key = key
        identity = tmp_path / 'identity'
        identity.touch(mode=0o600)
        key.write_private_key_file(str(identity))
        if agent:
            cleanup = unittest.TestCase()
            stack.callback(cleanup.doCleanups)
            sock = private_agent(cleanup)
            subprocess.run(['ssh-add', str(identity)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, check=True, timeout=5,
                           env={'SSH_AUTH_SOCK': sock, 'PATH': os.defpath, 'HOME': str(tmp_path)})
            identity.unlink()
            identity = tmp_path / 'identity.pub'
            identity.write_text(f'{key.get_name()} {key.get_base64()}\n')
            key_host.options['IdentityAgent'] = sock
        key_host.options.update(IdentityFile=str(identity), IdentitiesOnly='yes', PubkeyAuthentication='yes',
                                PreferredAuthentications='publickey', PasswordAuthentication='no')
        with prepare(destination, hops, user_config=route.config, system_config=tmp_path/'unused') as lease:
            child = start(route, lease)
            for index in range(2):
                route.trust(child, index)
                if index != key_leg:
                    route.authenticate(child, index)
            child.expect_exact('OPHION_ROUTE_OK')
            child.expect(pexpect.EOF)
            child.close()
            assert child.exitstatus == 0
        route.keys([0, 1])
        jump, target = (node[1] for node in route.nodes)
        assert [jump.password_attempts, target.password_attempts] == ([0, 1] if key_leg == 0 else [1, 0])
        assert set(jump.forwards.values()) == {('127.0.0.1', target.port)}
        assert jump.sessions_opened == 0 and target.exec_commands == ['printf OPHION_ROUTE_OK']
