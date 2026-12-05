"""The Credential Vault and its converter are gone: the word appears nowhere but approved immutable source history and the changelog.

This is the one test file that has to spell the word: the guard's pattern, and the name of the file an
old installation may still have (``vault.json``), which must be ignored.
"""

import hashlib
import re
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tests.gtk_window_fixture import display_available

ROOT = Path(__file__).resolve().parents[1]
WORD = re.compile(r"vault", re.IGNORECASE)
LEFTOVER = "vault.json"

# Owner-approved P/A reconciliation, 2026-12-04. This is the original owner message,
# not active product documentation. Both the body and its provenance must remain immutable.
ARCHIVE = Path("docs/specifications/environments-v3.md")
SOURCE_SHA256 = "1599a2886e00439b6f4c2443201ba861487f8d4936bd7956cb8d39c6954e7739"
ARCHIVE_SHA256 = '149bca57227b190bc4b7a4ab23c7ad9ec47a304fd7594603a19e5b772b2a1ee7'
PROVENANCE = '<!-- Provenance: owner-supplied message, 2026-12-03T12:25:07.794Z; task 01a23ba6-60e8-79b2-ae8d-b8e22a4cf31d. -->\n<!-- SHA-256 of the exact original message body between markers: 1599a2886e00439b6f4c2443201ba861487f8d4936bd7956cb8d39c6954e7739 -->\n'
HISTORICAL_LINE = '1. **No plaintext secrets, no secret-handling changes.** Environments are not secrets. Do not touch `aead.py`, `keybox.py`, `secure_store.py`, `unlock.py` (tests assert they are byte-identical). Never rename keybox/crypto/format identifiers: `FORMAT = "ssh-manager-keybox"`, HKDF info `ssh-manager/{name}/v1`, keyring service `ssh-manager`, export formats `ssh-manager-export` / `ssh-manager-export-encrypted` (`tests/refactor/test_persistence_golden.py` freezes them). Do not touch legacy-vault conversion code.'


def approved_archive_line(text: str) -> int:
    """Validate the one authorized archive before allowing its one historical occurrence."""
    begin = "<!-- BEGIN ORIGINAL SOURCE -->\n"
    end = "\n<!-- END ORIGINAL SOURCE -->"
    if text.count(begin) != 1 or text.count(end) != 1:
        raise ValueError("original source markers changed")
    prefix, rest = text.split(begin)
    body, _suffix = rest.split(end)
    if prefix != PROVENANCE:
        raise ValueError("historical provenance changed")
    if hashlib.sha256(body.encode("utf-8")).hexdigest() != SOURCE_SHA256:
        raise ValueError("original source body changed")
    if len(WORD.findall(text)) != 1 or text.splitlines().count(HISTORICAL_LINE) != 1:
        raise ValueError("historical occurrence or count changed")
    if hashlib.sha256(text.encode("utf-8")).hexdigest() != ARCHIVE_SHA256:
        raise ValueError("archive container changed")
    return text.splitlines().index(HISTORICAL_LINE) + 1


class NoVaultLeftTests(unittest.TestCase):
    def scan(self, paths) -> list:
        found = []
        for path in paths:
            relative = path.relative_to(ROOT)
            text = path.read_bytes().decode("utf-8")
            allowed_line = None
            if relative == ARCHIVE:
                try:
                    allowed_line = approved_archive_line(text)
                except ValueError as exc:
                    found.append(f"{relative}: invalid historical archive: {exc}")
            for number, line in enumerate(text.splitlines(), start=1):
                if WORD.search(line) and number != allowed_line:
                    found.append(f"{path.relative_to(ROOT)}:{number}: {line.strip()}")
        return found

    def test_code_and_ui_strings(self) -> None:
        found = self.scan(sorted((ROOT / "ophion").rglob("*.py")) + sorted((ROOT / "tools").rglob("*.py")))
        self.assertEqual(found, [], "\n".join(found))

    def test_docs(self) -> None:
        """Scan every document; validate the exact owner-approved historical archive."""

        found = self.scan(sorted((ROOT / "docs").rglob("*.md")) + [ROOT / "README.md"])
        self.assertEqual(found, [], "\n".join(found))


class HistoricalArchiveGuardTests(unittest.TestCase):
    def scan_text(self, relative: Path, text: str) -> list:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            with mock.patch(__name__ + ".ROOT", root):
                return NoVaultLeftTests().scan([path])

    def test_exact_authorized_archive(self) -> None:
        text = (ROOT / ARCHIVE).read_text(encoding="utf-8")
        self.assertEqual(self.scan_text(ARCHIVE, text), [])
        self.assertEqual(text.splitlines()[approved_archive_line(text) - 1], HISTORICAL_LINE)
        body = text.split("<!-- BEGIN ORIGINAL SOURCE -->\n")[1].split("\n<!-- END ORIGINAL SOURCE -->")[0]
        self.assertEqual(hashlib.sha256(body.encode("utf-8")).hexdigest(), SOURCE_SHA256)
        self.assertTrue(text.startswith(PROVENANCE))

    def test_additional_occurrence_inside_or_outside_body_fails(self) -> None:
        text = (ROOT / ARCHIVE).read_text(encoding="utf-8")
        for changed in (text.replace("<!-- END ORIGINAL SOURCE -->", "vault\n<!-- END ORIGINAL SOURCE -->"),
                        text + "\nvault\n"):
            with self.subTest(changed=changed[-80:]):
                self.assertTrue(self.scan_text(ARCHIVE, changed))

    def test_unexpected_body_change_fails_even_without_prohibited_word(self) -> None:
        text = (ROOT / ARCHIVE).read_text(encoding="utf-8")
        self.assertTrue(self.scan_text(ARCHIVE, text.replace("## 0. Hard constraints", "## 0. Changed constraints")))
        self.assertTrue(self.scan_text(ARCHIVE, text.replace("legacy-vault", "legacy")))

    def test_changed_provenance_or_container_fails(self) -> None:
        text = (ROOT / ARCHIVE).read_text(encoding="utf-8")
        for changed in (text.replace("owner-supplied message", "unverified message"), text + "\nchanged\n",
                        text.replace("\n", "\r\n")):
            with self.subTest(changed=changed[-80:]):
                self.assertTrue(self.scan_text(ARCHIVE, changed))

    def test_missing_or_duplicate_markers_fail(self) -> None:
        text = (ROOT / ARCHIVE).read_text(encoding="utf-8")
        for changed in (text.replace("<!-- BEGIN ORIGINAL SOURCE -->", ""),
                        text + "\n<!-- END ORIGINAL SOURCE -->"):
            with self.subTest(changed=changed[-80:]):
                self.assertTrue(self.scan_text(ARCHIVE, changed))

    def test_same_archive_at_another_path_is_not_exempt(self) -> None:
        text = (ROOT / ARCHIVE).read_text(encoding="utf-8")
        for path in (Path("docs/specifications/copy.md"), Path("docs/product.md")):
            with self.subTest(path=path):
                self.assertEqual(len(self.scan_text(path, text)), 1)

    def test_production_and_ui_terms_still_fail(self) -> None:
        for path in (Path("ophion/core.py"), Path("ophion/gtkui/dialogs/example.py"), Path("tools/example.py")):
            with self.subTest(path=path):
                self.assertEqual(self.scan_text(path, 'label = "VAULT"\n'), [f'{path}:1: label = "VAULT"'])

    def test_ordinary_scan_keeps_lines_case_insensitivity_and_clean_results(self) -> None:
        for path in (Path("docs/example.md"), Path("README.md")):
            with self.subTest(path=path):
                self.assertEqual(self.scan_text(path, "clean\nVaUlT\nlegacy-vault\n"),
                                 [f"{path}:2: VaUlT", f"{path}:3: legacy-vault"])
                self.assertEqual(self.scan_text(path, "Credentials and environments\n"), [])


def labels_of(widget) -> list:
    from gi.repository import Gtk  # type: ignore

    found = []
    if isinstance(widget, Gtk.Label):
        found.append(widget.get_text())
    elif isinstance(widget, Gtk.Button) and widget.get_label():
        found.append(widget.get_label())
    if isinstance(widget, Gtk.Container):
        for child in widget.get_children():
            found.extend(labels_of(child))
    return found


@unittest.skipUnless(display_available(), "needs a display")
class LeftoverFileTests(unittest.TestCase):
    """An old ``vault.json`` still on disk is ignored: no crash, no dialog, no deletion."""

    def setUp(self) -> None:
        from tests.gtk_window_fixture import WindowSandbox

        self.sandbox = WindowSandbox()
        self.addCleanup(self.sandbox.close)
        self.config = self.sandbox.root / "config" / "ophion"
        self.config.mkdir(parents=True, exist_ok=True)
        self.leftover = self.config / LEFTOVER
        self.raw = b'{"version": 1, "salt": "c2FsdA==", "master_hash": "aGFzaA==", "data": "ZGF0YQ=="}'
        self.leftover.write_bytes(self.raw)

    def assert_untouched(self) -> None:
        self.assertEqual(self.leftover.read_bytes(), self.raw)
        self.assertEqual([p.name for p in self.config.iterdir() if p.name.startswith(LEFTOVER)], [LEFTOVER])

    @staticmethod
    def pump(seconds: float = 0.3) -> None:
        from gi.repository import GLib  # type: ignore

        end = time.monotonic() + seconds
        while time.monotonic() < end:
            GLib.MainContext.default().iteration(False)

    def test_the_start_up_decision_ignores_it(self) -> None:
        from ophion import unlock as U
        from ophion.settings import AppSettings

        settings = AppSettings(config_path=self.config / "settings.json")
        self.assertIs(U.decide(U.inspect(self.config, settings)), U.Startup.FIRST_RUN)
        self.sandbox.use_keybox("pw")
        self.assertIs(U.decide(U.inspect(self.config, settings)), U.Startup.UNLOCK)
        self.assert_untouched()

    def test_the_app_starts_without_a_dialog(self) -> None:
        from gi.repository import Gtk  # type: ignore

        from ophion import gtk_app
        from ophion.gtk_app import SSHManagerApplication
        from ophion.gtkui.unlock_flow import StartupResult
        from tests.gtk_window_fixture import shared_application

        app = SSHManagerApplication(base_dir=self.sandbox.base)
        dialogs = []
        # One registered GtkApplication per process (a second registration fails), and windows may only be
        # added to a registered one: the window do_activate() builds joins the tests' shared application.
        real_window = gtk_app.SSHManagerWindow
        with mock.patch("ophion.gtk_app.SSHManagerWindow",
                        side_effect=lambda _app, *args, **kwargs: real_window(shared_application(), *args, **kwargs)), \
                mock.patch("ophion.gtk_app.StartupFlow") as flow, \
                mock.patch.object(Gtk.Dialog, "run", lambda d: dialogs.append(d) or Gtk.ResponseType.CANCEL), \
                mock.patch.object(Gtk.Window, "present", lambda w: None):
            flow.return_value.run.return_value = StartupResult(passwords_off=True)
            app.do_activate()
            window = app._window
            self.addCleanup(window.destroy)
            self.pump()  # the idle callbacks of the start
            self.assertEqual(dialogs, [])
            window.app_dialogs.open_credentials()  # the Credentials manager offers nothing extra
        self.assertEqual(len(dialogs), 1)
        self.assertFalse([text for text in labels_of(dialogs[0]) if WORD.search(text)])
        self.assertFalse(hasattr(window, "legacy_migration"))
        self.assert_untouched()

    def test_the_security_page_has_no_row_for_it(self) -> None:
        from ophion.gtkui.dialogs.security_page import SecurityPage

        self.sandbox.use_keybox("pw")
        page = SecurityPage(self.sandbox.window.security, self.sandbox.window)
        self.addCleanup(page.destroy)
        self.assertFalse([text for text in labels_of(page) if WORD.search(text)])
        self.assertIsNone(page.leftovers_button)
        self.assert_untouched()


if __name__ == "__main__":
    unittest.main()
