"""Optional benchmark evidence preserves the original measurements and verdict."""

import json

import pytest

from tools import refactor_bench as bench


@pytest.mark.parametrize("current,expected", [(100.0, 0), (120.0, 1)])
def test_report_retains_every_round_and_unchanged_thresholds(tmp_path, monkeypatch, current, expected):
    report = tmp_path / "measurements.json"
    monkeypatch.setenv("OPHION_BENCH_REPORT", str(report))
    calls = []

    def measure(tree, startup):
        round_index = len(calls) // 2
        calls.append((tree, startup))
        return {"synthetic metric": (current if tree == bench.ROOT else 100.0) + round_index}

    monkeypatch.setattr(bench, "measure", measure)
    monkeypatch.setattr(bench, "export", lambda _tag, _target: None)
    assert bench.main(["check"]) == expected
    data = json.loads(report.read_text())
    assert len(calls) == 2 * bench.ROUNDS == 14
    assert all(calls[index][0] == bench.ROOT for index in range(1, 14, 2))
    assert data["reference"] == "pre-refactor"
    assert data["reference_rounds"] == [{"synthetic metric": 100.0 + index} for index in range(7)]
    assert data["current_rounds"] == [{"synthetic metric": current + index} for index in range(7)]
    assert data["reference_medians"] == {"synthetic metric": 103.0}
    assert data["current_medians"] == {"synthetic metric": current + 3}
    assert data["repeat"] == 5
    assert data["limit"] == 1.10
    assert data["floor_ms"] == 5.0
    assert bool(data["failures"]) == bool(expected)


def test_floor_and_relative_threshold_both_remain_required():
    assert bench.check({"small": 6.0}, {"small": 2.0}) == []
    assert bench.check({"large": 109.0}, {"large": 100.0}) == []
    assert bench.check({"large": 111.0}, {"large": 100.0})
