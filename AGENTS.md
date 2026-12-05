# Ophion engineering instructions

Every coding session must read this file, applicable nested instructions, and the affected authoritative contracts before implementation. Ophion is an existing Python GTK3/VTE desktop product: preserve its architecture, Relay identity, interactions, security and user data.

## Authority and current scope

- Read [development state](docs/development-state.md) for the exact checkpoint, authorization, failures and next action. Do not infer authorization from a proposal or an earlier green checkpoint.
- The [master contract](docs/engineering/master-contract.md) preserves the complete owner's requirements and separately records approved amendments. Current authorization is **P → V0 → A only**; no B–F, Q or G6–G11 implementation, staging, commits, pushes or releases.
- Map each change and acceptance test to the [original Environment v3 specification](docs/specifications/environments-v3.md) and approved decisions. [Product documentation](docs/environments.md) describes implemented behaviour, not replacement requirements.
- Material architecture, API, persistence/migration, security, design-system/global-token/interaction, dependency/runtime, packaging/release, baseline or scope changes need explicit owner approval. Preserve existing edits; never reset, stash, restore or discard others' work without authorization.

## Engineering and product contracts

- Follow [architecture](docs/architecture.md), [UI architecture](docs/ui-architecture.md), [backend contract](docs/refactor/backend-contract.md) and [backend differences](docs/refactor/backend-differences.md). Core remains GTK-free. Keep controller/view/dialog boundaries, ControllerBase ports, terminal delegation, alias shims, public/private and patchable surfaces, exact signatures, size/private-access ratchets and persistence goldens.
- Follow supported Python versions and existing style, typing, exceptions, logging and resource patterns in `pyproject.toml` and adjacent code. Prefer focused explicit code and existing abstractions. No unrelated modernization, unjustified technical debt, broad `Any`, unexplained ignores or dependency additions. Do not suppress unexpected errors or hide failed persistence.
- Preserve the [Relay design system](docs/ui-design-system.md), semantic tokens, reusable components, both themes and densities. Preserve navigation, search, selection, expansion, scrolling, keyboard/focus, accessibility and session behaviour.
- Every changed user workflow needs UX acceptance covering information architecture, visual hierarchy, cognitive load, discoverability, consistency, error prevention, feedback/recovery, keyboard/focus, accessibility and existing user expectations. Inspect rendered output and real interactions; visual resemblance alone is insufficient. Consult `docs/ui-ux-baseline.md` once created. New captures are characterization evidence, not automatically approved references.
- Preserve [security](docs/security.md), cryptographic/credential/SSH-verification contracts, secure defaults and [export/import](docs/export-import.md) compatibility. No secrets or sensitive infrastructure details in output, logs, fixtures or captures; use synthetic profiles, no real connections or uploads. No telemetry or new network communication without approval.
- Preserve stable identity and unrelated metadata through established backend boundaries, authoritative stale-state checks, transactions and accurate partial outcomes. Both backends retain their documented differences. No schema/migration or shared save-contract change without approval.
- GTK widgets and manager-tree application stay on the main thread. Use existing TaskRunner/dispatcher mechanisms; guard stale results, cancellation and destroyed owners. Clean up signals/timers/resources; preserve active sessions, terminal grid and scrollback. Measure using existing benchmarks before optimizing or redesigning writes.
- Preserve packaging/resource/XDG/release mechanisms. Development-only dependencies must not become runtime requirements. Do not install dependencies or alter the host environment without authorization. Keep reproducible tool versions and existing licensing/provenance.

## Workflow, gates and Definition of Done

1. Inspect Git status/diff and relevant requirements, code, tests and contracts. Define a bounded change and acceptance evidence; record pre-existing failures.
2. Establish the applicable visual/behavioural/performance baseline. Implement only the approved package and files; request approval before expansion.
3. Preserve meaningful existing assertions. Add behavioural regressions and record mechanical test edits in [test-edits](docs/refactor/test-edits.md). Never weaken tests, gates, ratchets or approved baselines to obtain a pass.
4. Run required targeted and full checks: configured Ruff and eight-module mypy scope are required for Package A even while gate scripts remain report-only. No new static-analysis regression, changed ignores or expanded strict scope. Missing mandatory tooling is a blocked/failed check, never a pass.
5. Run the complete required refactor gate, explicit `--snapshots` for affected pending UI work and `--phase-end` when required. Preserve thresholds; known flake handling follows [baseline](docs/refactor/baseline.md). Investigate out-of-scope failures and stop rather than widening scope or waiving acceptance.
6. Review the complete diff, security/persistence impact and actual workflows. Record exact commands, versions, exits, counts/skips, artifacts, inspected images, limitations and known failures. Distinguish source inspection, synthetic tests, actual rendering and user research.
7. Update development state at meaningful checkpoints: branch/HEAD, pending files, specification/stage, approved decisions, tests/gates, last verified green point (or none), risks, authorization and next action. Keep permanent contracts separate from temporary task state.

Done means approved requirements, architecture, Python quality, maintainability, visual/UX/accessibility, security/privacy, data integrity, compatibility, performance, resource/concurrency lifecycle, tests, dependency governance, observability, packaging, documentation and recoverability are evidenced. Use PASS / FAIL / UNVERIFIED / BLOCKED / justified NOT APPLICABLE. Mandatory failed or unverified criteria prevent acceptance. Package acceptance never implies the entire feature is complete. Stop at the authorized boundary.
