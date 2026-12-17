"""Storage fields shared by route validation, the Store and portable imports."""
import re

FIELD = "proxy_jump_ids"
REFS = "proxy_jump_refs"
GUARD = "/usr/bin/false"
MAX_HOPS = 16

_ROUTE_OPTIONS = {"proxyjump", "proxy_jump", "jump_host", "proxycommand", "proxy_command"}


def guarded(protocol, options):
    routes = [(key, value) for key, value in options.items()
              if str(key).strip().lower() in _ROUTE_OPTIONS]
    return protocol == "ssh" and routes == [("proxycommand", GUARD)]


def valid_ids(ids):
    return (isinstance(ids, list) and 0 < len(ids) <= MAX_HOPS
            and all(isinstance(key, str) and re.fullmatch(r"[0-9a-f]{32}", key) for key in ids)
            and len(set(ids)) == len(ids))
