"""Stored approvals separate image authenticity from source rendering repeatability."""
import hashlib
import io
import json
import subprocess
import zipfile
from pathlib import Path
from unittest import mock

import pytest

from tools import refactor_snapshots as snapshots
from tools import snapshot_reference as references
from tests.test_snapshot_reference import SOURCE, approved_load, png


@pytest.fixture
def artifact(tmp_path):
    image = tmp_path / "sample.png"
    png(image)
    raw = image.read_bytes()
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(references.SCENES):
            archive.writestr(name, raw)
    payload = buffer.getvalue()
    manifest = dict(version=2, source_commit=SOURCE,
                    artifact=dict(path=f"tests/refactor/snapshot-artifacts/{SOURCE}.zip",
                                  sha256=hashlib.sha256(payload).hexdigest()),
                    images={name: dict(width=2, height=2, sha256=hashlib.sha256(raw).hexdigest())
                            for name in references.SCENES})
    record = dict(version=1, active_source=SOURCE,
                  references={SOURCE: dict(decision="owner-approved", provenance="Synthetic test approval")})
    files = approved_load((manifest, record))
    files[manifest["artifact"]["path"]] = payload
    return manifest, files


def read_files(files):
    def read(_root, path):
        if path not in files:
            raise ValueError("missing committed snapshot artifact")
        return files[path]
    return read


def test_active_approval_and_stored_images(artifact, tmp_path):
    manifest, files = artifact
    with mock.patch.object(references, "committed_bytes", side_effect=read_files(files)), \
            mock.patch.object(references.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, SOURCE)):
        assert references.active_reference(tmp_path) == SOURCE
        assert references.approved_manifest(tmp_path, SOURCE) == manifest
        references.materialize_artifact(tmp_path, manifest, tmp_path / "reference")
    references.verify_rendered(tmp_path / "reference", manifest, reference=True)


@pytest.mark.parametrize("active", [None, "HEAD", "main", "a" * 7, "b" * 40])
def test_active_missing_mutable_or_unapproved_never_renders(artifact, active):
    _, files = artifact
    record = json.loads(files[references.APPROVAL_PATH])
    record["active_source"] = active
    files[references.APPROVAL_PATH] = json.dumps(record).encode()
    with mock.patch.object(references, "committed_bytes", side_effect=read_files(files)), \
            mock.patch.object(references.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, active)), \
            mock.patch.object(snapshots, "render") as render:
        assert snapshots.main(["check", "--approved"]) == 1
    render.assert_not_called()


@pytest.mark.parametrize("mutation", ["missing", "corrupt", "substituted", "scene", "extra", "duplicate",
                                     "traversal", "symlink", "dimension", "pixels", "crc"])
def test_artifact_integrity_rejects_tampering(artifact, tmp_path, mutation):
    manifest, files = artifact
    path = manifest["artifact"]["path"]
    if mutation == "missing":
        files.pop(path)
    elif mutation in ("corrupt", "substituted"):
        files[path] = b"corrupted" if mutation == "corrupt" else files[path] + b"substituted"
    else:
        buffer = io.BytesIO()
        names = sorted(references.SCENES)
        raw = (tmp_path / "sample.png").read_bytes()
        with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as archive:
            for index, name in enumerate(names):
                if index == 0 and mutation == "scene":
                    continue
                if index == 0 and mutation == "traversal":
                    name = "../" + name
                if index == 0 and mutation in ("dimension", "pixels"):
                    png(tmp_path / "different.png", width=3 if mutation == "dimension" else 2, color=0xffffffff)
                    data = (tmp_path / "different.png").read_bytes()
                else:
                    data = raw
                if index == 0 and mutation == "symlink":
                    entry = zipfile.ZipInfo(name)
                    entry.external_attr = 0o120777 << 16
                    archive.writestr(entry, data)
                else:
                    archive.writestr(name, data)
            if mutation == "duplicate":
                with pytest.warns(UserWarning):
                    archive.writestr(names[0], raw)
            if mutation == "extra":
                archive.writestr("extra.png", raw)
        payload = buffer.getvalue()
        if mutation == "crc":
            position = payload.index(raw)
            payload = payload[:position] + bytes([payload[position] ^ 1]) + payload[position + 1:]
        files[path] = payload
        manifest["artifact"]["sha256"] = hashlib.sha256(payload).hexdigest()
    with mock.patch.object(references, "committed_bytes", side_effect=read_files(files)):
        with pytest.raises((ValueError, zipfile.BadZipFile)):
            references.materialize_artifact(tmp_path, manifest, tmp_path / "reference")


@pytest.mark.parametrize("mutation", ["source", "path", "hash", "unapproved"])
def test_artifact_approval_binding(artifact, mutation):
    manifest, files = artifact
    record = json.loads(files[references.APPROVAL_PATH])
    if mutation == "source":
        manifest["source_commit"] = "b" * 40
    elif mutation == "path":
        manifest["artifact"]["path"] = "../candidate.zip"
    elif mutation == "hash":
        manifest["artifact"]["sha256"] = "invalid"
    else:
        record["references"][SOURCE]["decision"] = "candidate"
    files.update(approved_load((manifest, record)))
    with mock.patch.object(references, "committed_bytes", side_effect=read_files(files)), \
            mock.patch.object(references.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, SOURCE)):
        with pytest.raises(ValueError):
            references.approved_manifest(Path("/synthetic"), SOURCE)


@pytest.mark.parametrize("failure", [None, "artifact", "render", "comparator"])
def test_stored_check_never_regenerates_or_falls_back(artifact, failure):
    manifest, _ = artifact
    with mock.patch.object(snapshots, "approved_manifest", return_value=manifest), \
            mock.patch.object(snapshots, "materialize_artifact") as materialize, \
            mock.patch.object(snapshots, "export") as export, \
            mock.patch.object(snapshots, "render") as render, \
            mock.patch.object(snapshots, "verify_rendered"), \
            mock.patch.object(snapshots, "compare", return_value=["pixel failure"] if failure == "comparator" else []):
        if failure == "artifact":
            materialize.side_effect = ValueError("corrupt artifact")
        elif failure == "render":
            render.side_effect = subprocess.CalledProcessError(19, "render")
        assert snapshots.main(["check", "--tag", SOURCE]) == (1 if failure else 0)
    export.assert_not_called()
    assert render.call_count == (0 if failure == "artifact" else 1)


def test_regeneration_is_diagnostic_and_exports_original_source(artifact, tmp_path):
    manifest, _ = artifact
    with mock.patch.object(snapshots, "approved_manifest", return_value=manifest), \
            mock.patch.object(snapshots, "materialize_artifact"), \
            mock.patch.object(snapshots, "export") as export, \
            mock.patch.object(snapshots, "render") as render, \
            mock.patch.object(snapshots, "verify_rendered") as verify, \
            mock.patch.object(snapshots, "compare", return_value=[]):
        assert snapshots.main(["regenerate", "--tag", SOURCE, "--output", str(tmp_path / "new")]) == 0
    assert export.call_args.args[0] == SOURCE
    assert render.call_args.args[0] == export.call_args.args[1]
    assert verify.call_args.kwargs == {"reference": False}


def test_gate_default_requires_committed_active_reference():
    from tests.test_refactor_gate import StaticGateTests
    case = StaticGateTests()
    case.setUp()
    try:
        case.tool("ruff"); case.tool("mypy")
        case.script("python3", f'''if [ "$1" = "tools/refactor_snapshots.py" ]; then
printf '%s\\n' "$@" > "{case.root / 'snapshot.args'}"
echo 'missing committed active reference'
exit 1
fi
echo '2022 passed, 1 skipped'
''')
        output = case.run_gate("active reference", 1, "--quick", "--snapshots")
        assert "missing committed active reference" in output
        assert (case.root / "snapshot.args").read_text().splitlines() == [
            "tools/refactor_snapshots.py", "check", "--approved"]
    finally:
        case.doCleanups()


def test_artifact_available_in_clean_checkout_without_external_evidence(artifact, tmp_path):
    repository = tmp_path / "repository"
    repository.mkdir()

    def git(*args):
        return subprocess.check_output(["git", "-C", str(repository), *args], stderr=subprocess.STDOUT).decode().strip()

    git("init", "-q")
    git("config", "user.name", "Synthetic fixture")
    git("config", "user.email", "fixture@example.invalid")
    git("config", "commit.gpgsign", "false")
    (repository / "source.txt").write_text("synthetic source\n")
    git("add", "source.txt")
    git("commit", "-qm", "synthetic source")
    source = git("rev-parse", "HEAD")
    manifest, files = artifact
    payload = files[manifest["artifact"]["path"]]
    manifest["source_commit"] = source
    manifest["artifact"]["path"] = f"tests/refactor/snapshot-artifacts/{source}.zip"
    raw = json.dumps(manifest).encode()
    record = dict(version=1, active_source=source, references={source: dict(
        decision="owner-approved", provenance="Synthetic fixture only", manifest_sha256=hashlib.sha256(raw).hexdigest())})
    tracked = {references.APPROVAL_PATH: json.dumps(record).encode(),
               f"tests/refactor/snapshot-manifests/{source}.json": raw, manifest["artifact"]["path"]: payload}
    for name, data in tracked.items():
        target = repository / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    git("add", *tracked)
    git("commit", "-qm", "synthetic approval")
    checkout = tmp_path / "checkout"
    subprocess.run(["git", "clone", "--quiet", "--no-local", str(repository), str(checkout)], check=True)
    assert references.active_reference(checkout) == source
    approved = references.approved_manifest(checkout, source)
    # Working-file substitution is never used as approval or artifact content.
    (checkout / manifest["artifact"]["path"]).write_bytes(b"unapproved working change")
    references.materialize_artifact(checkout, approved, tmp_path / "reference")
    references.verify_rendered(tmp_path / "reference", approved, reference=True)
