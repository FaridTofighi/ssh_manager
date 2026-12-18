"""Bridge one process-proven OpenSSH question to its attempt's owner window."""
from __future__ import annotations

from ...connection_failure import Failure
from ...i18n import _
from ..dialogs import ssh_trust
from . import connection_lifecycle


class Verification:
    def __init__(self, tab, endpoints, check, reset_deadline):
        self.tab = tab
        self.attempt = tab._linked_attempt
        self.generation = tab._connection_generation
        self.terminal = tab._terminal
        self.endpoints = endpoints
        self.check = check
        self.reset_deadline = reset_deadline
        self.pending = None
        self.dismiss = None
        self.leg = None

    def close(self):
        self.pending = None
        self.leg = None
        dismiss, self.dismiss = self.dismiss, None
        if dismiss is not None:
            dismiss()

    def failed(self, reason):
        if (self.tab._destroyed or self.tab._linked_attempt is not self.attempt
                or self.tab._terminal is not self.terminal or self.tab._connection_generation is not self.generation):
            self.attempt.close()
            return
        scope = ("" if self.leg is None else "destination" if self.leg == len(self.endpoints) - 1
                 else _("ProxyJump {position}").format(position=self.leg + 1))
        failure = Failure("trust", _("SSH host verification stopped"), reason,
                          _("Verify the host identity before starting a new connection."), reason,
                          retry_allowed=False, trust_scope=scope)
        connection_lifecycle.failed(self.tab, failure)

    def unrecognized(self, leg):
        self.leg = leg
        self.failed(_("OpenSSH asked a host-key question that this client cannot safely confirm. "
                      "Verify the key independently using the configured Known Hosts policy."))

    def request(self, leg, challenge, deliver):
        try:
            self.check()
        except Exception:
            deliver(False)
            self.failed(_("The SSH connection changed before host verification."))
            return
        if self.pending is not None or not 0 <= leg < len(self.endpoints):
            deliver(False)
            return
        token = self.pending = object()
        self.leg = leg
        self.reset_deadline()
        previous = self.attempt.auth_notice
        self.attempt.auth_notice = _("Waiting for SSH host verification")
        self.tab._set_status(self.attempt.auth_notice, False)

        def decide(accepted):
            if self.pending is not token:
                return
            # Rechecking the source can throw on workspace close or deletion.
            # Deny that original helper even if the UI was held open throughout.
            try:
                self.check()
            except Exception:
                deliver(False)
                if self.tab._linked_attempt is self.attempt:
                    self.failed(_("The SSH connection changed during host verification."))
                return
            self.pending = None
            self.dismiss = None
            if accepted is not True:
                deliver(False)
                self.failed(_("The SSH host key was rejected."))
            elif not deliver(True):
                self.failed(_("The requesting SSH process is no longer awaiting this fingerprint."))
            else:
                self.leg = None
                self.attempt.auth_notice = previous
                self.reset_deadline()
                self.tab._set_status("Connecting…", False)

        try:
            dismiss = ssh_trust.request(self.tab, self.endpoints, leg, challenge, decide)
        except Exception:
            decide(False)
            return
        if self.pending is token:
            self.dismiss = dismiss
        else:
            dismiss()  # The window may have closed during presentation.
