"""An attempt owns its private OpenSSH configuration through cancellation or exit."""
from threading import Lock


class Attempt:
    def __init__(self):
        self.lock = Lock()
        self.closed = False
        self.lease = None
        self.has_bound_credential = False
        self.auth_notice = None
        self.direct = False
        self.trust_names = ()
        self.password_requests = None

    def finish_passwords(self):
        if self.password_requests is not None:
            self.password_requests.close()
            self.password_requests = None

    def retain(self, lease):
        with self.lock:
            if not self.closed:
                self.lease = lease
                return
        lease.close()

    def close(self):
        self.finish_passwords()
        with self.lock:
            self.closed = True
            lease, self.lease = self.lease, None
        if lease is not None:
            lease.close()


def release(tab):
    attempt = getattr(tab, "_linked_attempt", None)
    if isinstance(attempt, Attempt):
        tab._linked_attempt = None
        attempt.close()


def finish_passwords(tab):
    attempt = getattr(tab, "_linked_attempt", None)
    if isinstance(attempt, Attempt):
        attempt.finish_passwords()
