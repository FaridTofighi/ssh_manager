"""Opt-in recovery candidates using the existing ui_snapshots renderer.

These are supplemental characterization scenes, never an approved-reference set.
Importing this module has no GTK/profile side effects. The registrar receives the
existing renderer's isolated application and helpers. No operations are submitted.
"""
from __future__ import annotations

import base64
import json
import struct
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


@dataclass(frozen=True)
class RecoveryScene:
    surface: str
    theme: str
    density: str

    @property
    def name(self) -> str:
        return f"recovery-{self.surface}-{self.theme}-{self.density}"


SURFACES = (
    "credentials", "quick-connect-unselected", "quick-connect-selected",
    "run-command-empty", "run-command-populated", "ssh-keys", "known-hosts", "tunnels",
    "deploy", "destination", "move", "export", "native-import-file", "native-import-options",
    "settings-environments", "host-tags",
)
RECOVERY_SCENES = tuple(RecoveryScene(surface, theme, density) for surface in SURFACES
                        for theme in ("light", "dark") for density in ("compact", "comfortable"))
CREDENTIAL_METADATA = (
    ("review-ops", "Operations — production", "deploy"),
    ("review-audit", "Audit <read only>", "auditor"),
    ("review-unicode", "آزمایش · staging", "reviewer"),
)


def public_key_line() -> str:
    """A deterministic public-only Ed25519 blob; no private key is created."""
    name = b"ssh-ed25519"
    blob = struct.pack(">I", len(name)) + name + struct.pack(">I", 32) + bytes(range(32))
    return "ssh-ed25519 " + base64.b64encode(blob).decode("ascii") + " synthetic-review"


def forbidden_operation(*_args, **_kwargs):
    raise AssertionError("Recovery snapshot attempted an operation or network connection")


def _credentials(root: Path):
    from ophion.credentials import CredentialStore
    from ophion.secure_store import InMemoryKeyring, SecureStore

    path = root / "credential-metadata.json"
    path.write_text(json.dumps({"credentials": [dict(id=cid, name=name, username=user)
                                               for cid, name, user in CREDENTIAL_METADATA], "bindings": {}}))
    return CredentialStore(SecureStore(InMemoryKeyring()), path)


def _key(root: Path, renderer):
    from ophion.ssh_keys import KeyInfo, fingerprint_sha256

    line = public_key_line()
    return KeyInfo(renderer.SnapshotPath(root / "id_review_ed25519"), "ed25519", 256,
                   fingerprint_sha256(line), "synthetic-review", False, True, line, "openssh")


def _quick(window, selected: bool):
    from ophion.gtkui.dialogs.quick_connect import QuickConnectDialog
    from ophion.gtkui.quick_connect import CredentialChoice

    choices = tuple(CredentialChoice(*row) for row in CREDENTIAL_METADATA)
    dialog = QuickConnectDialog(window, credentials=lambda: choices,
                                manage_credentials=forbidden_operation, validate=lambda _request: None)
    dialog.target.set_text("review.example.test")
    dialog.auth_source.buttons["saved"].set_active(True)
    if selected:
        assert dialog.credential_list.select_value(choices[0].id)
    assert dialog.credential_list.selected() == ((choices[0].id, False) if selected else None)
    assert len(dialog.credential_list.store) == len(choices)
    return dialog, {"credential_id": choices[0].id if selected else None, "rows": len(choices)}


def _run_command(window, populated: bool):
    from ophion.gtkui.dialogs.multirun import MultiRunDialog
    from ophion.multirun import engine as run

    keys = list(window.multirun.host_by_key())[:2]
    dialog = MultiRunDialog(window, window.multirun, keys if populated else ())
    # Real jobs deliver after the dialog is shown. Gtk.Stack cannot select a
    # still-invisible child, so establish that same lifecycle before results.
    dialog.show_all()
    if not populated:
        assert not dialog.run_button.get_sensitive() and not dialog.results.results
        return dialog, {"targets": 0, "results": 0, "run_enabled": False}
    targets = window.multirun.targets(keys)
    dialog.set_command("printf 'Synthetic review output\\n'")
    dialog.results.reset(targets)
    results = [run.HostResult(target.key, target.alias, target.group,
                             status=run.SUCCESS if index == 0 else run.FAILED,
                             exit_code=0 if index == 0 else 1, duration=0.2,
                             stdout="Synthetic review output\n" if index == 0 else "",
                             stderr="Synthetic permission failure\n" if index else "")
               for index, target in enumerate(targets)]
    dialog.results.update(results)
    # Completed-job metadata only, as in legacy transfer-state fixture injection.
    dialog.job = SimpleNamespace(done=True)
    dialog.progress.set_fraction(1.0)
    dialog.progress.set_text("2 of 2 hosts · synthetic results")
    dialog._sync()
    assert dialog.results.select(keys[1])
    dialog.results.output_tabs.set_current_page(1)
    assert len(dialog.results.results) == 2 and dialog.result_buttons["rerun_failed"].get_sensitive()
    assert dialog.results.presentation.stack.get_visible_child_name() == "results"
    return dialog, {"targets": 2, "results": 2, "states": [result.status for result in results]}


def _known_hosts(window, root: Path, renderer, stack: ExitStack):
    from ophion.gtkui.dialogs.known_hosts import KnownHostsDialog

    path = root / "known_hosts"
    path.write_text("review.example.test " + public_key_line() + "\n")
    def immediate(work, *, on_result, **_kwargs):
        on_result(work())
    stack.enter_context(patch("ophion.gtkui.dialogs.known_hosts.run_task", side_effect=immediate))
    dialog = KnownHostsDialog(window, renderer.SnapshotPath(path),
                             [("review-host", "Review host", "review.example.test", 22)])
    renderer._wait_snapshot_ready(lambda: not dialog.loading, "synthetic known hosts rows")
    # KnownHostsFile normalizes Path subclasses. Keep physical file I/O in the
    # sandbox while its public status uses the existing stable display path.
    dialog.file.path = renderer.SnapshotPath(path)
    dialog._refilter()
    dialog.tree.get_selection().select_path(0)
    assert len(dialog.entries) == 1 and len(dialog.store) == 1
    assert str(renderer._SANDBOX) not in dialog.status.get_text()
    return dialog, {"rows": 1, "fingerprint": dialog.entries[0].fingerprint,
                    "display_path": str(dialog.file.path)}


def _tunnels(window, stack: ExitStack):
    from ophion.gtkui.dialogs.tunnels import TunnelsDialog
    from ophion.tunnels.engine import STOPPED, TunnelStatus
    from ophion.tunnels.model import Forward, set_forwards

    host = next(iter(window.multirun.host_by_key().values()))
    forward = Forward(id="review-forward", name="Database review", bind_port=15432,
                      dest_host="database.example.test", dest_port=5432, note="Synthetic stopped forward")
    host.metadata = set_forwards(host.metadata, [forward])
    stack.enter_context(patch.object(window.tunnels.manager, "status", return_value=TunnelStatus(STOPPED)))
    dialog = TunnelsDialog(window, window.tunnels)
    # The renderer must call Gtk.Container.add when restoring the dialog;
    # this name is a domain action on TunnelsDialog, never a container method.
    add_action = stack.enter_context(patch.object(dialog, "add", side_effect=forbidden_operation))
    stack.callback(add_action.assert_not_called)
    assert dialog.select(window.tunnels.host_key(host), forward.id)
    assert dialog.selected()[1].id == forward.id
    return dialog, {"rows": 1, "state": STOPPED, "started": False}


def _native_import(window, credentials, root: Path, options: bool, stack: ExitStack):
    from ophion.gtkui.dialogs.native_import import NativeImportDialog, Step
    from ophion.importers.native import FileGroup, FileHost, NativeDocument
    from ophion.inventory.manager import StoreConfigManager
    from ophion.inventory.store import InventoryStore

    store = InventoryStore(root / "inventory.db")
    stack.callback(store.close)
    manager = StoreConfigManager(store)
    assert manager.create_parent_group("Review destination")
    dialog = NativeImportDialog(window, manager, credentials, report_dir=root / "reports",
                                choose_file=forbidden_operation)
    document = NativeDocument(1, "synthetic-review", "2026-12-12T00:00:00Z", "all",
                              [FileGroup((0,), "Review inventory", hosts=[
                                  FileHost("review-import", "review-host", "ssh", "review.example.test", 22,
                                           "reviewer")])], {}, [], "ok", [], size=512)
    dialog.source_path = root / "synthetic.ophion"
    dialog._on_read(document, None)
    if options:
        dialog._enter_options()
    assert dialog.step == (Step.OPTIONS if options else Step.FILE)
    assert dialog.document.hosts()[0].hostname == "review.example.test" and dialog.report is None
    return dialog, {"step": dialog.step.name, "hosts": 1, "submitted": False}


def build_dialog(scene: RecoveryScene, window, root: Path, renderer, stack: ExitStack):
    """Build retained production dialogs with public metadata and synthetic outcomes."""
    credentials = _credentials(root)
    surface = scene.surface
    if surface == "credentials":
        from ophion.gtkui.dialogs.credentials import CredentialManagerDialog
        dialog = CredentialManagerDialog(window, credentials)
        dialog.select_id(CREDENTIAL_METADATA[0][0])
        assert len(credentials.list()) == 3
        return dialog, {"rows": 3, "secret_count": 0}
    if surface.startswith("quick-connect-"):
        return _quick(window, surface.endswith("-selected"))
    if surface.startswith("run-command-"):
        return _run_command(window, surface.endswith("-populated"))
    if surface in {"ssh-keys", "deploy"}:
        key = _key(root, renderer)
        stack.enter_context(patch.object(window.ssh_keys, "ssh_dir",
                                        renderer.SnapshotPath(renderer._SANDBOX / "home" / ".ssh")))
        for name, value in (("keys", [key]), ("usage", {}), ("missing_references", {}),
                            ("has_saved_passphrase", False)):
            stack.enter_context(patch.object(window.ssh_keys, name, return_value=value))
        if surface == "ssh-keys":
            from ophion.gtkui.dialogs.ssh_keys import SshKeysDialog
            dialog = SshKeysDialog(window, window.ssh_keys, select=str(key.path))
            assert dialog.selected() == key
            assert str(renderer._SANDBOX) not in dialog.status.get_text()
        else:
            from ophion.gtkui.dialogs.ssh_keys_deploy import DeployKeyDialog
            dialog = DeployKeyDialog(window, window, key, list(window.multirun.host_by_key())[:2])
            assert dialog.selected_key() == key and dialog.job is None
        return dialog, {"keys": 1, "fingerprint": key.fingerprint, "submitted": False,
                        "display_path": str(key.path)}
    if surface == "known-hosts":
        return _known_hosts(window, root, renderer, stack)
    if surface == "tunnels":
        return _tunnels(window, stack)
    if surface in {"destination", "move"}:
        from ophion.gtkui.dialogs.group_picker import GroupPickerDialog
        dialog = GroupPickerDialog(window, window.manager, "Move Hosts" if surface == "move" else "Choose destination",
                                   allow_new_child=True, initial_parent="staging", initial_child="hosts.conf",
                                   accept_label="_Move" if surface == "move" else "_Choose")
        if surface == "move":
            dialog.configure_operation((("Host", "web-01"), ("Current location", "production / web.conf")),
                                       lambda _destination: None)
        assert dialog.selected() == ("staging", "hosts.conf", False)
        return dialog, {"destination": list(dialog.selected()), "submitted": False}
    if surface == "export":
        from ophion.gtkui.dialogs.native_export import NativeExportDialog
        dialog = NativeExportDialog(window, group_label="production / web.conf", host_count=2, scope="hosts")
        assert dialog.values()[0] == "hosts" and dialog.values()[2] is None
        return dialog, {"scope": "hosts", "password": None, "submitted": False}
    if surface.startswith("native-import-"):
        return _native_import(window, credentials, root, surface.endswith("-options"), stack)
    if surface == "settings-environments":
        from ophion.gtkui.controllers.environment_settings import attach_page
        from ophion.gtkui.dialogs.preferences import PreferencesDialog
        dialog = PreferencesDialog(window, True, 1.0, 11, window._settings)
        page = attach_page(window, dialog)
        assert page is not None
        dialog.layout.show_page("environments")
        return dialog, {"page": "environments", "submitted": False}
    if surface == "host-tags":
        from ophion.gtkui.dialogs.host_dialog import HostDialog
        host = renderer._first_host(window)
        dialog = HostDialog(window, host, credentials=credentials.list(), metadata=host.metadata,
                            profiles=window._profiles)
        dialog.layout.show_page("tags")
        assert dialog.environment_entry.get_text() == host.metadata.get("environment", "")
        return dialog, {"page": "tags", "environment": dialog.environment_entry.get_text(), "submitted": False}
    raise ValueError(f"Unknown recovery scene: {surface}")


def register(app, base: Path, out_dir: Path, scenario, renderer) -> None:
    """Append only opt-in names; all captures use the original snapshot implementation."""
    for scene in RECOVERY_SCENES:
        @scenario(scene.name)
        def capture(scene=scene):
            root = renderer._SANDBOX / scene.name
            root.mkdir()
            window = None
            dialog = None
            with ExitStack() as stack:
                # Deny actual connects and engine starts, even if a future constructor
                # unexpectedly submits an operation. GTK/D-Bus use native local I/O.
                for target in ("socket.create_connection", "socket.socket.connect",
                               "ophion.multirun.engine.MultiRun.start", "ophion.ssh_keys.DeployRun.start",
                               "ophion.tunnels.engine.TunnelManager.start"):
                    stack.enter_context(patch(target, side_effect=forbidden_operation))
                try:
                    window = renderer._make_window(app, base, scene.theme == "dark", scene.density)
                    stack.enter_context(patch.object(window.multirun, "connect", side_effect=forbidden_operation))
                    dialog, state = build_dialog(scene, window, root, renderer, stack)
                    renderer._pump()
                    path = out_dir / f"{scene.name}.png"
                    renderer.capture_dialog(dialog, path)
                    dialog = None
                    if not path.is_file():
                        raise RuntimeError(f"Recovery capture did not produce {path.name}")
                    (out_dir / f"{scene.name}.json").write_text(json.dumps({
                        "scene": scene.name, "surface": scene.surface, "theme": scene.theme,
                        "density": scene.density, "state": state, "operations_submitted": False,
                        "capture": "ui_snapshots.capture_dialog / Gtk.OffscreenWindow",
                    }, indent=2) + "\n")
                finally:
                    if dialog is not None:
                        dialog.destroy()
                    if window is not None:
                        window.destroy()
