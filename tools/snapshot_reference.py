"""Fail-closed approval checks for optional feature snapshot references (tooling only).

Approval and manifests must be recorded in HEAD, not supplied by an arbitrary working file.
The owner approval process is documented in docs/refactor/baseline.md. Git provenance is
an engineering trust boundary, not a cryptographic identity/signature of the owner.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import struct
import subprocess
import zipfile
from pathlib import Path

APPROVAL_PATH = "tests/refactor/snapshot-references.json"
SCENES = frozenset((
    'broadcast-strip-dark.png',
    'broadcast-strip-light.png',
    'broadcast-violet-dark.png',
    'broadcast-violet-light.png',
    'comfortable-session-dark.png',
    'compact-empty-dark.png',
    'compact-empty-light.png',
    'compact-focus.png',
    'compact-host-activity.png',
    'compact-host-details.png',
    'compact-narrow.png',
    'compact-session-dark.png',
    'compact-session-light.png',
    'dialog-config-viewer.png',
    'dialog-credentials.png',
    'dialog-host-password-notset-dark.png',
    'dialog-host-password-notset-light.png',
    'dialog-host-password-saved-dark.png',
    'dialog-host-password-saved-light.png',
    'dialog-host-rdp-compact.png',
    'dialog-host-rdp-connection-dark.png',
    'dialog-host-rdp-connection-light.png',
    'dialog-host-rdp-dark.png',
    'dialog-host-rdp-devices-dark.png',
    'dialog-host-rdp-devices-light.png',
    'dialog-host-rdp-display-dark.png',
    'dialog-host-rdp-display-light.png',
    'dialog-host-rdp-light.png',
    'dialog-host-transfer-dark.png',
    'dialog-host-transfer-light.png',
    'dialog-host.png',
    'dialog-password-retry-dark.png',
    'dialog-password-retry-light.png',
    'dialog-password-save-dark.png',
    'dialog-password-save-light.png',
    'dialog-rdp-diagnostics-dark.png',
    'dialog-rdp-diagnostics-light.png',
    'dialog-settings-file-transfer-dark.png',
    'dialog-settings-file-transfer-light.png',
    'dialog-settings-remote-desktop-dark.png',
    'dialog-settings-remote-desktop-light.png',
    'dialog-settings.png',
    'duplicate-session-dark-comfortable.png',
    'duplicate-session-dark-compact.png',
    'duplicate-session-light-comfortable.png',
    'duplicate-session-light-compact.png',
    'file-browser-dark-comfortable.png',
    'file-browser-dark-compact.png',
    'file-browser-light-comfortable.png',
    'file-browser-light-compact.png',
    'file-browser-log-dark.png',
    'file-browser-log-light.png',
    'file-browser-transfers-dark.png',
    'file-browser-transfers-light.png',
    'import-wizard-1-file-dark.png',
    'import-wizard-1-file-light.png',
    'import-wizard-2-options-dark.png',
    'import-wizard-2-options-light.png',
    'import-wizard-3-credentials-dark.png',
    'import-wizard-3-credentials-light.png',
    'import-wizard-4-review-dark.png',
    'import-wizard-4-review-light.png',
    'import-wizard-5-result-dark.png',
    'import-wizard-5-result-light.png',
    'inventory-store-dark.png',
    'inventory-store-light.png',
    'main-broadcast.png',
    'main-empty-dark.png',
    'main-empty-light.png',
    'main-hosts-dark.png',
    'main-hosts-light.png',
    'main-tile-mode.png',
    'main-two-tabs-dark.png',
    'main-two-tabs-light.png',
    'neutral-dark-match.png',
    'popovers-dark.png',
    'rdp-session-connected-dark.png',
    'rdp-session-connected-light.png',
    'rdp-session-connecting-dark.png',
    'rdp-session-connecting-light.png',
    'rdp-session-embedded-dark.png',
    'rdp-session-embedded-light.png',
    'rdp-session-failed-dark.png',
    'rdp-session-failed-light.png',
    'rdp-session-reconnecting-dark.png',
    'rdp-session-reconnecting-light.png',
    'relay-compact.png',
    'relay-dark.png',
    'relay-match.png',
    'sidebar-after-adwaita-dark-dark.png',
    'sidebar-after-adwaita-dark-light.png',
    'sidebar-after-adwaita-dark.png',
    'sidebar-after-adwaita-light.png',
    'sidebar-after-highcontrast-dark.png',
    'sidebar-after-highcontrast-light.png',
    'sidebar-collapsed-dark.png',
    'sidebar-collapsed-light.png',
    'split-two-panes-dark-comfortable.png',
    'split-two-panes-dark-compact.png',
    'split-two-panes-light-comfortable.png',
    'split-two-panes-light-compact.png',
    'tile-broadcast-dark-comfortable.png',
    'tile-broadcast-dark-compact.png',
    'tile-broadcast-light-comfortable.png',
    'tile-broadcast-light-compact.png',
    'tile-four-dark-comfortable.png',
    'tile-four-dark-compact.png',
    'tile-four-light-comfortable.png',
    'tile-four-light-compact.png',
    'tile-two-dark-comfortable.png',
    'tile-two-dark-compact.png',
    'tile-two-light-comfortable.png',
    'tile-two-light-compact.png',
    'toasts-dark.png',
    'tree-icons-dark-comfortable.png',
    'tree-icons-dark-compact.png',
    'tree-icons-light-comfortable.png',
    'tree-icons-light-compact.png',
))


def committed_bytes(root: Path, path: str) -> bytes:
    result = subprocess.run(["git", "-C", str(root), "show", f"HEAD:{path}"], capture_output=True)
    if result.returncode:
        raise ValueError(f"missing committed snapshot approval/manifest: {path}")
    return result.stdout


def approved_manifest(root: Path, source: str) -> dict:
    if not re.fullmatch(r"[0-9a-f]{40}", source):
        raise ValueError("feature reference requires a full immutable 40-character commit identity")
    result = subprocess.run(["git", "-C", str(root), "rev-parse", "--verify", f"{source}^{{commit}}"],
                            capture_output=True, text=True)
    if result.returncode or result.stdout.strip() != source:
        raise ValueError(f"unknown or non-commit feature reference: {source}")
    approvals = json.loads(committed_bytes(root, APPROVAL_PATH))
    if approvals.get("version") != 1:
        raise ValueError("unsupported snapshot approval version")
    record = approvals.get("references", {}).get(source)
    if not isinstance(record, dict) or record.get("decision") != "owner-approved" or not record.get("provenance"):
        raise ValueError(f"feature reference has no owner approval: {source}")
    raw = committed_bytes(root, f"tests/refactor/snapshot-manifests/{source}.json")
    if hashlib.sha256(raw).hexdigest() != record.get("manifest_sha256"):
        raise ValueError("approved snapshot manifest hash mismatch")
    manifest = json.loads(raw)
    if manifest.get("version") not in (1, 2) or manifest.get("source_commit") != source:
        raise ValueError("snapshot manifest version/source mismatch")
    if manifest["version"] == 2:
        artifact = manifest.get("artifact")
        if (not isinstance(artifact, dict)
                or artifact.get("path") != f"tests/refactor/snapshot-artifacts/{source}.zip"
                or not re.fullmatch(r"[0-9a-f]{64}", str(artifact.get("sha256", "")))):
            raise ValueError("invalid immutable snapshot artifact identity")
    entries = manifest.get("images")
    if not isinstance(entries, dict) or set(entries) != SCENES:
        raise ValueError("snapshot manifest must contain exactly the existing 118 scene names")
    for name, entry in entries.items():
        if (not isinstance(entry, dict) or not re.fullmatch(r"[0-9a-f]{64}", str(entry.get("sha256", "")))
                or any(type(entry.get(k)) is not int or entry[k] <= 0 for k in ("width", "height"))):
            raise ValueError(f"invalid snapshot manifest entry: {name}")
    return manifest


def active_reference(root: Path) -> str:
    """Resolve only the committed owner-selected reference; never guess a baseline."""
    approvals = json.loads(committed_bytes(root, APPROVAL_PATH))
    source = approvals.get("active_source")
    if approvals.get("version") != 1 or not isinstance(source, str) or not re.fullmatch(r"[0-9a-f]{40}", source):
        raise ValueError("no committed owner-approved active snapshot reference")
    return source


def materialize_artifact(root: Path, manifest: dict, directory: Path) -> None:
    """Read hash-bound images from HEAD, with no archive paths or fallback rendering."""
    artifact = manifest["artifact"]
    raw = committed_bytes(root, artifact["path"])
    if hashlib.sha256(raw).hexdigest() != artifact["sha256"]:
        raise ValueError("approved snapshot artifact hash mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        entries = archive.infolist()
        if len(entries) != len(SCENES) or {entry.filename for entry in entries} != SCENES:
            raise ValueError("snapshot artifact must contain exactly the 118 scene files")
        for entry in entries:
            if entry.is_dir() or (entry.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError("snapshot artifact contains a non-image entry")
        directory.mkdir(parents=True, exist_ok=False)
        for entry in entries:
            (directory / entry.filename).write_bytes(archive.read(entry))
    verify_rendered(directory, manifest, reference=True)


def verify_rendered(directory: Path, manifest: dict, *, reference: bool) -> None:
    images = manifest["images"]
    if set(images) != SCENES:
        raise ValueError("render manifest is missing or substitutes approved scenes")
    if {p.name for p in directory.glob("*.png")} != SCENES:
        raise ValueError("rendered scene inventory differs from the complete approved 118 scenes")
    if not reference:
        return  # dimensions and pixels of the current render use the unchanged comparator
    for name, entry in images.items():
        raw = (directory / name).read_bytes()
        if raw[:8] != b"\x89PNG\r\n\x1a\n" or len(raw) < 24:
            raise ValueError(f"invalid reference PNG: {name}")
        if struct.unpack(">II", raw[16:24]) != (entry["width"], entry["height"]):
            raise ValueError(f"reference dimension/manifest mismatch: {name}")
        if hashlib.sha256(raw).hexdigest() != entry["sha256"]:
            raise ValueError(f"reference image hash mismatch: {name}")
