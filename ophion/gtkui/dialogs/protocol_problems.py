"""Navigation targets for existing protocol validator messages; no validation rules.

Validators return untranslated messages. Match those before translation and leave
unknown messages on the aggregate error page rather than guessing a field.
"""

from __future__ import annotations


def rdp_problem_target(problem: str) -> tuple[str, str]:
    """Return the page and existing control attribute for one RDP problem."""

    for prefix, page, control in (
        ("The resolution must be between ", "rdp_display", "width"),
        ("The domain contains ", "rdp", "domain"),
        ("Shared folder name '", "rdp_devices", "drive_view"),
        ("Two shared folders have the same name.", "rdp_devices", "drive_view"),
        ("The gateway user name ", "rdp_connection", "gw_user"),
        ("Enter the gateway host, ", "rdp_connection", "gw_host"),
        ("The gateway host name ", "rdp_connection", "gw_host"),
        ("The load-balance information ", "rdp_connection", "load_balance"),
        ("Use either an RD Gateway ", "rdp_connection", "via_ssh"),
        ("The MAC address for Wake-on-LAN ", "rdp_connection", "wol_mac"),
        ("Wake-on-LAN packets go ", "rdp_connection", "wol_broadcast"),
        ("The Hyper-V VM id ", "rdp_connection", "vm_id"),
        ("Monitors must be numbers ", "rdp_display", "monitors"),
        ("Extra options ", "rdp_connection", "extra_args"),
        ("Every extra option ", "rdp_connection", "extra_args"),
    ):
        if problem.startswith(prefix):
            return page, control
    if problem.startswith("'") and "': " in problem:
        return "rdp_devices", "drive_view"
    if problem.startswith("'") and any(message in problem for message in (
        "' cannot be set here (", "' is not on the list of allowed options.",
        "' has a value that is not allowed.",
    )):
        return "rdp_connection", "extra_args"
    return "rdp", ""


def transfer_problem_target(problem: str) -> tuple[str, str]:
    """Return the page and existing control attribute for one transfer problem."""

    for prefix, control in (
        ("Choose the CA certificate file, ", "ca_file"),
        ("Unknown text encoding '", "encoding"),
        ("Use a port range like ", "active_ports"),
    ):
        if problem.startswith(prefix):
            return "transfer", control
    return "transfer", ""
