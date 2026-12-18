"""Owner-thread watches for a single VTE child's private OpenSSH auth channel."""
from __future__ import annotations

import os
from pathlib import Path
import shlex
import sys

from gi.repository import GLib

from ...i18n import _
from ...linked_auth_channel import Channel, owner_identity


class PasswordRequests:
    def __init__(self, lease, prompts, resolve, stopped):
        # OpenSSH requires an executable askpass path. Pass no secret or
        # capability in this shim; only the broker can authorize the caller.
        helper = Path(__file__).resolve().parents[2] / 'linked_askpass.py'
        self.wrapper = lease.directory / 'askpass'
        command = shlex.join([sys.executable, '-I', str(helper)])
        with self.wrapper.open('x', encoding='utf-8') as stream:
            stream.write('#!/bin/sh\nexec ' + command + ' "$@"\n')
        self.wrapper.chmod(0o700)
        self.socket_path = lease.directory / 'auth.sock'
        self.channel = Channel(lease.directory, getattr(lease, 'trust_client', None) or lease.password_client, prompts, resolve,
                               proxy_commands=lease.proxy_commands)
        self.stopped = stopped
        self.watch = 0
        self.timeout = 0
        self.verification = None

    def verify_hosts(self, tab, endpoints, check):
        from .native_trust import Verification

        self.verification = Verification(tab, endpoints, check, self._deadline)
        self.channel.trust = self.verification.request
        self.channel.trust_error = self.verification.unrecognized

    def _deadline(self):
        if self.timeout:
            GLib.source_remove(self.timeout)
        self.timeout = GLib.timeout_add_seconds(300, self._expired)

    def environment(self, envv):
        remove = {'SSH_ASKPASS', 'SSH_ASKPASS_REQUIRE', 'SSH_ASKPASS_PROMPT',
                  'OPHION_LINKED_SOCKET', 'OPHION_LINKED_OWNER', 'SSHPASS',
                  'SHELL', 'PATH', 'BASH_ENV', 'ENV', 'SHELLOPTS', 'SSH_SK_PROVIDER'}
        # The local shell runs only the generated proxy and login marker.
        # Keep the agent socket, but exclude shell hooks and loader overrides.
        env = [item for item in envv if item.partition('=')[0] not in remove and not item.startswith('LD_')]
        return [*env, 'SHELL=/bin/sh', f'PATH={os.defpath}', f'SSH_ASKPASS={self.wrapper}', 'SSH_ASKPASS_REQUIRE=force',
                f'OPHION_LINKED_SOCKET={self.socket_path}', f'OPHION_LINKED_OWNER={owner_identity()}']

    def started(self, pid):
        if self.channel is None or self.watch:
            return
        try:
            if not self.channel.bind_root(pid):
                self.stopped()
                return
            self.watch = GLib.io_add_watch(self.channel.fileno(), GLib.PRIORITY_DEFAULT,
                                           GLib.IO_IN, self._serve)
            self._deadline()
        except (ValueError, OSError):
            self.stopped()

    def _serve(self, _source, _condition):
        if self.channel is None:
            return GLib.SOURCE_REMOVE
        self.channel.serve()
        return self.channel is not None

    def _expired(self):
        self.timeout = 0
        if self.verification is not None and self.verification.pending is not None:
            try:
                self.channel.stop_bound_child()
            finally:
                self.verification.failed(_("The time to verify this SSH host key expired."))
        else:
            self.stopped()
        return GLib.SOURCE_REMOVE

    def close(self):
        if self.watch:
            GLib.source_remove(self.watch)
            self.watch = 0
        if self.timeout:
            GLib.source_remove(self.timeout)
            self.timeout = 0
        if self.verification is not None:
            self.verification.close()
            self.verification = None
        if self.channel is not None:
            self.channel.close()
            self.channel = None
