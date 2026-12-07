# Accelerated Autonomous Engineering (AAE), version 1.0

Owner-authorized operating protocol, 2026-12-07. This supplements the
[master contract](master-contract.md); its architecture, Python, security,
data-integrity, compatibility and Relay requirements remain binding. The current
mission and acceptance status belong in [development state](../development-state.md).

## Scope and decisions

Deliver the authorized feature or operational milestone, including directly related
defects and integration work. Use bounded source inspection rather than repeated
general audits. Choose related files, internal helpers, regressions and small
refactors independently within the established boundaries. Preserve user edits and
historical evidence. Record important decisions once, concisely.

Request owner approval for fundamental architecture changes, incompatible public
APIs, security-policy weakening, destructive migrations, new runtime dependencies,
major unrequested UX changes, new visual-reference approval, remote writes, merge
or release. Routine related implementation failures are investigated and corrected;
they are not automatic approval stops. Stop for a genuine unresolved safety/data-loss
risk or unavailable required environment. Record unrelated nonblocking defects in
the existing prioritized backlog without making them prerequisites.

## Validation tiers

1. During implementation, run focused behavioral regressions and mandatory static
   checks (`bash tools/refactor_gate.sh --lint-only`, locked Ruff/mypy).
2. At integration, run affected workflow, backend, security, API and architecture
   checks. Exercise changed workflows in mapped GTK using synthetic profiles and
   harmless sessions; inspect actual output and input paths.
3. At meaningful milestones, run the complete mandatory quality gate, including
   snapshots for UI work and phase-end checks where applicable. Final acceptance
   retains every mandatory check. Do not repeat the full suite for documentation-only
   changes with established technical equivalence.

Never weaken assertions, architecture ratchets, security invariants, comparator
mathematics or thresholds to get a pass. Attribute reused evidence explicitly.
Distinguish test skips, unverified dimensions, failures and owner dispositions.

## Parallel work and local checkpoints

Use independent workers with disjoint file ownership or isolated checkouts and
synthetic profiles when practical. One integrating engineer reviews changes,
resolves interactions and owns the final state. Do not run conflicting writers or
overwrite another worker's changes.

Coherent local commits are authorized within the mission. Before each commit,
verify scope and technical correctness, explicitly stage paths, inspect the staged
diff, check whitespace and sensitive/generated artifacts, and respect hooks and
signing. Preserve existing history: no amend, reset, stash or force-push. A validated
provisional checkpoint may precede final visual approval; label it as provisional,
not push-ready. Avoid one documentation-only commit per small decision.

## Visual reference integrity

The owner approves an exact image set, its source commit and manifest. Versioned,
repository-accessible PNG artifacts are authenticated by exact SHA-256 hashes,
exact scene inventory and dimensions before comparing a current controlled render.
The existing 1% visual comparator and masks remain authoritative. Source regeneration
is a diagnostic/reproduction operation; its byte equality is separate from stored
artifact authenticity. No automatic promotion, current-source self-reference,
mutable-only identity or fallback for missing/corrupt/unapproved artifacts is allowed.

The [refactor baseline](../refactor/baseline.md) documents the authoritative commands,
approval record and artifact format. Historical Relay and pre-refactor references
remain independently reportable. Their old failures cannot be silently transferred
to a new candidate or treated as current-design approval.

## Delivery and readiness

Deliver one concise integrated report (normally 100–150 lines), with workstreams,
root causes, mapped evidence, checks/skips, commits, Git state, limitations and owner
decisions. Keep detailed logs/manifests externally; provide one portable synthetic
visual review bundle. An evidence path is not a substitute for repository-accessible
normal CI inputs.

Use precise readiness labels: COMMIT READY, LOCAL CHECKPOINT CREATED, LOCAL
VALIDATION PASS, PUSH READY, REMOTE CI UNVERIFIED and MERGE READY are different
claims. PUSH READY requires complete authorized work, clean Git state, applicable
mandatory checks, an approved active reference, compatible local/CI invocation and
verified remote compatibility. Never imply remote CI ran from local validation.
No push, dispatch, merge, release or other remote write is implicit in local commit
authorization. Consolidate final reference decisions into one owner review; do not
activate a candidate to manufacture a green gate.
