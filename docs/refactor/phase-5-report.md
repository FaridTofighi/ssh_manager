# Phase 5 report — typed views and Result, introduced, not migrated (R15)

Branch `refactor/architecture`, from `refactor-phase-4-done` (13a1d5c) to `refactor-phase-5-done`.
Prerequisite gate on 13a1d5c: ok (1892 passed, 1 skipped). It ran alone, before any change.

## Commits

| Commit | Subject | Gate | Suite |
|---|---|---|---|
| 553b201 | refactor(5.1): typed read-only host views (ophion/hostmodel.py) | ok | 1898 passed, 1 skipped (+6) |
| 9375a20 | refactor(5.2): Result, an (ok, message) tuple with an optional code | ok | 1901 passed, 1 skipped (+3) |
| f4a40ff | refactor(5.3): design note for a typed host model | `--quick` ok; then `--phase-end` ok (snapshots, benchmarks) | 1901 passed, 1 skipped |
| (this commit) | refactor(5.4): phase 5 and final reports | `--quick` (docs) | — |

No commit failed its gate.

The 5.1 gate ran only after 5.2's files had been prepared. My chain script stopped after the 5.1 commit
(`$2: unbound variable` in its gate helper, `set -u`), was fixed, and gated 5.1 first. Nothing was committed
in between.

## 5.1 `ophion/hostmodel.py`

Frozen, read-only dataclasses, type-checked with mypy strict:

* **`SshSettings.from_entry`:** `hostname`, `port`, `user`, `identity_file`, `proxy_jump` and `proxy_command`
  through `HostEntry.option` (any key case; empty = `None`). It also has `target` (the host name, else the
  alias) and `port_number` (a valid port, else the protocol's default), exactly as `host_connection_params`.
* **`TransferSettings.from_entry`:** `metadata["transfer"]` through the existing
  `transfer.settings.TransferSettings.from_json`, with the same warnings. Lists become tuples and `extra` a
  read-only mapping.
* **`HostFacts.from_entry`:**
  * identity: alias, id, protocol and groups;
  * `title` (`display_title()`);
  * `tags` (the comma-separated `tags` option, as `details_presenter.host_tags`);
  * `environment` and `notes` (as the details panel shows them).

**Tests** (`tests/test_hostmodel.py`, 6):
* Equality with the existing accessors over the 9 hosts of `tests/refactor/fixtures/rich.ophion` plus 600
  generated hosts (seeded). The generated ones cover key spellings in every case, blank and empty values,
  invalid ports, every protocol, and `transfer` values that are valid, invalid, unknown-keyed or not a dict.
* Immutability.
* A guard that **no module of `ophion/` imports them** ("no existing call site changed").

Mutation check: each of five deliberate deviations makes the tests fail. They were a wrong `target`, a fixed port
22, unstripped tags, dropped warnings and `hostname` without the `host` spelling.

## 5.2 `ophion/results.py`

`Result(ok, message, code="")` is a `tuple` subclass of exactly two items, with `code` as an attribute that is not
part of the tuple:
* unpacking, `== (True, "x")` (both ways), hashing, indexing, slicing and `isinstance(…, tuple)` behave as with
  the managers' tuples;
* `ok` is coerced to `bool`;
* `copy`, `deepcopy` and `pickle` keep the code;
* `ok` / `message` properties and `success()` / `failure()` helpers.

`tests/test_results.py` has 3 tests. `StoreConfigManager` and `ConfigManager` still return plain tuples.

## 5.3 Design note

`docs/refactor/typed-host-model.md` covers:
* today's free-form `options` / `metadata`, with the keys the code reads;
* the target model;
* a gated plan: views, then round-trip tests over every storage form, then readers, then writers, then a
  schema change only with a version bump;
* the risks (lossy round trips, per-reader defaults, user-owned OpenSSH files, security);
* the decision for the owner.

**The migration is not started.**

## Metrics, benchmarks, snapshots, cross-version

* **Metrics:** only two modules were added, so the metrics are as at the end of Phase 4 (see `final-report.md`).
* **Benchmarks:** the phase-end gate passed them (median of 7 alternating rounds), and every metric is within
  ±3 % of `pre-refactor` (numbers in `final-report.md`).
* **Snapshots and cross-version harness:** ok at every gate.

## Test edits (R4), found bugs (R3), deviations

* **Test edits:** none. Two new test files (9 tests).
* **Found bugs:** none new.
* **Deviation:** the spec names the view `TransferSettings`, the same name as the existing
  `ophion.transfer.settings.TransferSettings`. The view keeps the spec's name in its own module, and its
  docstring says how it relates to the existing class.
