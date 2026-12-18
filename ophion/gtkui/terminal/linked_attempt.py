"""An attempt owns its private OpenSSH configuration through cancellation or exit."""
from threading import Lock


class Attempt:
    def __init__(self):
        self.lock = Lock()
        self.closed = False
        self.lease = None
        self.has_bound_credential = False

    def retain(self, lease):
        with self.lock:
            if not self.closed:
                self.lease = lease
                return
        lease.close()

    def close(self):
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
