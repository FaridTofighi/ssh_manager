"""Optional feature references require committed approval; the historical default stays available."""
import hashlib
import json
import subprocess
from pathlib import Path
from unittest import mock

import pytest

from tools import refactor_snapshots as snapshots
from tools import snapshot_reference as references

SOURCE = "a" * 40


def png(path, width=2, color=0x111111ff):
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf

    image = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, True, 8, width, 2)
    image.fill(color)
    image.savev(str(path), "png", [], [])


@pytest.fixture
def approval(tmp_path):
    image = tmp_path / "sample.png"
    png(image)
    entry = dict(sha256=hashlib.sha256(image.read_bytes()).hexdigest(), width=2, height=2)
    manifest = dict(version=1, source_commit=SOURCE, images={n: dict(entry) for n in references.SCENES})
    record = dict(version=1, references={SOURCE: dict(decision="owner-approved", provenance="Synthetic test decision")})
    return manifest, record


def approved_load(approval):
    manifest, record = approval
    raw = json.dumps(manifest).encode()
    record["references"][SOURCE]["manifest_sha256"] = hashlib.sha256(raw).hexdigest()
    return {references.APPROVAL_PATH: json.dumps(record).encode(),
            f"tests/refactor/snapshot-manifests/{SOURCE}.json": raw}


def load(approval, *, files=None, resolved=SOURCE):
    files = approved_load(approval) if files is None else files

    def read(_root, path):
        if path not in files:
            raise ValueError("missing committed approval/manifest")
        return files[path]

    with mock.patch.object(references, "committed_bytes", side_effect=read), \
            mock.patch.object(references.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, resolved)):
        return references.approved_manifest(Path("/synthetic"), SOURCE)


def test_valid_approved_immutable_reference(approval):
    assert load(approval) == approval[0]


@pytest.mark.parametrize("ref", ["feature/environments", "HEAD", "abc123", "", "A" * 40])
def test_mutable_or_abbreviated_reference_rejected(ref):
    with pytest.raises(ValueError, match="immutable"):
        references.approved_manifest(Path("/synthetic"), ref)


def test_unknown_commit_rejected(approval):
    with pytest.raises(ValueError, match="unknown"):
        load(approval, resolved="b" * 40)


def test_missing_approval_rejected(approval):
    with pytest.raises(ValueError, match="missing committed"):
        load(approval, files={})


def test_unapproved_reference_rejected(approval):
    approval[1]["references"][SOURCE]["decision"] = "candidate"
    with pytest.raises(ValueError, match="no owner approval"):
        load(approval)


def test_missing_manifest_rejected(approval):
    files = approved_load(approval)
    files.pop(f"tests/refactor/snapshot-manifests/{SOURCE}.json")
    with pytest.raises(ValueError, match="missing committed"):
        load(approval, files=files)


def test_manifest_hash_mismatch_rejected(approval):
    files = approved_load(approval)
    files[f"tests/refactor/snapshot-manifests/{SOURCE}.json"] += b" "
    with pytest.raises(ValueError, match="hash mismatch"):
        load(approval, files=files)


@pytest.mark.parametrize("change", ["missing", "extra", "substitution", "source", "dimensions", "hash"])
def test_manifest_contract_rejected(approval, change):
    manifest = approval[0]
    images = manifest["images"]
    name = next(iter(images))
    if change in ("missing", "substitution"):
        images.pop(name)
    if change in ("extra", "substitution"):
        images["unexpected.png"] = dict(sha256="a" * 64, width=2, height=2)
    if change == "source":
        manifest["source_commit"] = "b" * 40
    if change == "dimensions":
        images[name]["width"] = True
    if change == "hash":
        images[name]["sha256"] = "not-a-hash"
    with pytest.raises(ValueError):
        load(approval)


def test_approval_reads_head_not_working_file(tmp_path):
    (tmp_path / "approval.json").write_text("unapproved working data")
    with mock.patch.object(references.subprocess, "run", return_value=subprocess.CompletedProcess([], 1, b"")) as run:
        with pytest.raises(ValueError):
            references.committed_bytes(tmp_path, "approval.json")
    assert run.call_args.args[0][-1] == "HEAD:approval.json"


@pytest.mark.parametrize("mutation", ["none", "missing", "extra", "dimension", "pixels"])
def test_rendered_reference_manifest_integrity(approval, tmp_path, mutation):
    manifest = load(approval)
    directory = tmp_path / "baseline"
    directory.mkdir()
    raw = (tmp_path / "sample.png").read_bytes()
    for name in references.SCENES:
        (directory / name).write_bytes(raw)
    selected = directory / sorted(references.SCENES)[0]
    if mutation == "missing":
        selected.unlink()
    elif mutation == "extra":
        (directory / "extra.png").write_bytes(raw)
    elif mutation == "dimension":
        png(selected, width=3)
    elif mutation == "pixels":
        png(selected, color=0xffffffff)
    if mutation == "none":
        references.verify_rendered(directory, manifest, reference=True)
    else:
        with pytest.raises(ValueError):
            references.verify_rendered(directory, manifest, reference=True)


@pytest.mark.parametrize("mutation", ["dimension", "pixels"])
def test_existing_comparator_still_fails_dimensions_and_pixels(tmp_path, mutation):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir(); b.mkdir()
    png(a / "scene.png")
    png(b / "scene.png", width=3 if mutation == "dimension" else 2, color=0xffffffff)
    assert snapshots.compare(a, b)
    assert snapshots.TOLERANCE == .01


def test_default_keeps_historical_reference_without_approval():
    with mock.patch.object(snapshots, "approved_manifest") as approve, \
            mock.patch.object(snapshots, "export") as export, mock.patch.object(snapshots, "render"), \
            mock.patch.object(snapshots, "compare", return_value=[]):
        assert snapshots.main(["check"]) == 0
    approve.assert_not_called()
    assert export.call_args.args[0] == "pre-refactor"


def test_explicit_reference_validates_before_render_and_compares(approval):
    with mock.patch.object(snapshots, "approved_manifest", return_value=approval[0]) as approve, \
            mock.patch.object(snapshots, "export") as export, mock.patch.object(snapshots, "render") as render, \
            mock.patch.object(snapshots, "verify_rendered") as verify, \
            mock.patch.object(snapshots, "compare", return_value=["pixel difference"]):
        assert snapshots.main(["check", "--tag", SOURCE]) == 1
    approve.assert_called_once_with(snapshots.ROOT, SOURCE)
    assert export.call_args.args[0] == SOURCE
    assert render.call_count == verify.call_count == 2


@pytest.mark.parametrize("failure", ["approval", "export", "render", "verify"])
def test_failure_never_falls_back_to_working_tree(approval, failure):
    with mock.patch.object(snapshots, "approved_manifest", return_value=approval[0]) as approve, \
            mock.patch.object(snapshots, "export") as export, mock.patch.object(snapshots, "render") as render, \
            mock.patch.object(snapshots, "verify_rendered") as verify, \
            mock.patch.object(snapshots, "compare") as compare:
        {"approval": approve, "export": export, "render": render, "verify": verify}[failure].side_effect = ValueError(failure)
        assert snapshots.main(["check", "--tag", SOURCE]) == 1
    compare.assert_not_called()
    assert render.call_count <= 1
    if failure == "approval":
        export.assert_not_called()


@pytest.mark.parametrize("source,status", [("pre-refactor", 0), (SOURCE, 0), (SOURCE, 19)])
def test_enclosing_gate_forwards_reference_and_failure(source, status):
    # Reuse the existing synthetic shell harness; do not alter Package Q's checks.
    from tests.test_refactor_gate import StaticGateTests

    case = StaticGateTests()
    case.setUp()
    try:
        case.tool("ruff")
        case.tool("mypy")
        case.script("python3", f'''if [ "$1" = "tools/refactor_snapshots.py" ]; then
printf '%s\\n' "$@" > "{case.root / 'snapshot.args'}"
echo 'synthetic snapshot diagnostic'
exit {status}
fi
echo '2022 passed, 1 skipped'
''')
        args = ["--quick", "--snapshots"] if source == "pre-refactor" else ["--quick", f"--snapshot-reference={source}"]
        output = case.run_gate("reference forwarding", 1 if status else 0, *args)
        assert (case.root / "snapshot.args").read_text().splitlines() == [
            "tools/refactor_snapshots.py", "check", "--tag", source]
        if status:
            assert "synthetic snapshot diagnostic" in output and "FAILED" in output
    finally:
        case.doCleanups()


def test_actual_unapproved_head_does_not_render():
    source = subprocess.check_output(["git", "-C", str(snapshots.ROOT), "rev-parse", "HEAD"], text=True).strip()
    with mock.patch.object(snapshots, "render") as render:
        assert snapshots.main(["check", "--tag", source]) == 1
    render.assert_not_called()


def test_valid_feature_reference_can_pass(approval):
    with mock.patch.object(snapshots, "approved_manifest", return_value=approval[0]), \
            mock.patch.object(snapshots, "export"), mock.patch.object(snapshots, "render"), \
            mock.patch.object(snapshots, "verify_rendered"), mock.patch.object(snapshots, "compare", return_value=[]):
        assert snapshots.main(["check", "--tag", SOURCE]) == 0


def test_render_integrity_rejects_empty_manifest_even_with_complete_files(tmp_path):
    for name in references.SCENES:
        (tmp_path / name).touch()
    with pytest.raises(ValueError, match="missing or substitutes"):
        references.verify_rendered(tmp_path, {"images": {}}, reference=True)
