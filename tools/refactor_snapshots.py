#!/usr/bin/env python3
"""UI snapshots against an explicitly approved reference or the historical build (R11).

    tools/refactor_snapshots.py [check] [--tag TAG]    # exit 1 on a difference (TAG: pre-refactor)

``check --approved`` uses the committed active approval and its immutable image artifact.
``check --tag pre-refactor`` (also the CLI default) retains the historical source comparison.
``regenerate --tag FULL_COMMIT --output DIR`` reproduces approved source diagnostically.
The comparator and controlled current rendering are shared by all modes. See docs/refactor/baseline.md.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path
from typing import List, Tuple

try:
    from tools.snapshot_reference import active_reference, approved_manifest, materialize_artifact, verify_rendered
except ModuleNotFoundError:  # direct script invocation from tools/
    from snapshot_reference import active_reference, approved_manifest, materialize_artifact, verify_rendered

ROOT = Path(__file__).resolve().parents[1]
TOLERANCE = 0.01  # fraction of differing bytes per image: two renders of unchanged code differ by up to 0.45 %


def render(tree: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, str(ROOT / "tools" / "run_gtk_tests.py"), "--", sys.executable,
                    str(tree / "tools" / "ui_snapshots.py"), str(out)], check=True, cwd=tree,
                   stdout=subprocess.DEVNULL)


def export(tag: str, target: Path) -> None:
    archive = target.with_suffix(".tar")
    with archive.open("wb") as handle:
        subprocess.run(["git", "-C", str(ROOT), "archive", tag], check=True, stdout=handle)
    with tarfile.open(archive) as tar:
        tar.extractall(target, filter="data")
    archive.unlink()


def difference(a: Path, b: Path) -> Tuple[str, float]:
    """``(problem or "", fraction of differing bytes)``."""

    import gi

    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf

    if a.read_bytes() == b.read_bytes():
        return "", 0.0
    first, second = GdkPixbuf.Pixbuf.new_from_file(str(a)), GdkPixbuf.Pixbuf.new_from_file(str(b))
    if (first.get_width(), first.get_height()) != (second.get_width(), second.get_height()):
        return f"size {first.get_width()}x{first.get_height()} != {second.get_width()}x{second.get_height()}", 1.0
    pixels_a, pixels_b = first.get_pixels(), second.get_pixels()
    if len(pixels_a) != len(pixels_b):
        return "pixel formats differ", 1.0
    differing = sum(1 for x, y in zip(pixels_a, pixels_b) if x != y)
    return "", differing / max(1, len(pixels_a))


def compare(baseline: Path, current: Path) -> List[str]:
    problems: List[str] = []
    expected = sorted(p.name for p in baseline.glob("*.png"))
    found = sorted(p.name for p in current.glob("*.png"))
    if not expected:
        return ["the baseline rendered no images"]
    for name in sorted(set(expected) - set(found)):
        problems.append(f"{name}: not rendered any more")
    for name in sorted(set(found) - set(expected)):
        problems.append(f"{name}: new (not in the baseline)")
    for name in sorted(set(expected) & set(found)):
        problem, fraction = difference(baseline / name, current / name)
        if problem or fraction > TOLERANCE:
            problems.append(f"{name}: {problem or f'{fraction:.5%} of the bytes differ'}")
    return problems


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", nargs="?", choices=["check", "regenerate"], default="check")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--tag", default="pre-refactor")
    selection.add_argument("--approved", action="store_true")
    parser.add_argument("--output", type=Path, help="new directory for diagnostic source regeneration")
    args = parser.parse_args(argv)
    try:
        tag = active_reference(ROOT) if args.approved else args.tag
        manifest = None if tag == "pre-refactor" else approved_manifest(ROOT, tag)
        with tempfile.TemporaryDirectory(prefix="ophion-snapshots-") as tmp:
            work = Path(tmp)
            stored = manifest is not None and manifest["version"] == 2
            if stored:
                materialize_artifact(ROOT, manifest, work / "baseline")
            else:
                export(tag, work / "tree")
                render(work / "tree", work / "baseline")
                if manifest is not None:
                    verify_rendered(work / "baseline", manifest, reference=True)
            current = work / "current"
            if args.command == "regenerate":
                if manifest is None or not stored or args.output is None or args.output.exists():
                    raise ValueError("regeneration requires an approved artifact reference and a new --output directory")
                export(tag, work / "tree")
                current = args.output
                render(work / "tree", current)
            else:
                if args.output is not None:
                    raise ValueError("--output is only valid for diagnostic regeneration")
                render(ROOT, current)
            if manifest is not None:
                verify_rendered(current, manifest, reference=False)
            problems = compare(work / "baseline", current)
            count = len(list((work / "baseline").glob("*.png")))
    except (ValueError, OSError, subprocess.SubprocessError, tarfile.TarError, zipfile.BadZipFile,
            TypeError, KeyError, AttributeError, RuntimeError) as exc:
        print(f"snapshots: reference/capture FAILED: {exc}", file=sys.stderr)
        return 1

    for problem in problems:
        print(f"snapshots: {problem}")
    subject = "regenerated source (diagnostic)" if args.command == "regenerate" else "working tree"
    print(f"snapshots: {'FAILED' if problems else 'ok'} ({count} images, {tag} vs {subject})")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
