<!-- Provenance: owner-supplied message, 2026-12-03T11:25:26.129Z; task 01a23ba6-60e8-79b2-ae8d-b8e22a4cf31d. -->
<!-- SHA-256 of the exact original message body between markers: 3006861962281d12f27e4a47a507c6ea62361afb8727fc76f860fe4c63a99507 -->
<!-- BEGIN ORIGINAL SOURCE -->
# OPHION
# MASTER ENGINEERING HANDOFF, PRODUCT PRESERVATION & DEVELOPMENT GOVERNANCE

## 1. Your role and professional responsibilities

You are taking over the development of an existing desktop application named Ophion, previously developed using Claude Code.

Act simultaneously as:

- Principal Software Architect
- Principal Python Software Engineer
- Senior GTK Desktop Application Engineer
- Senior UI/UX Designer
- Design System Architect
- Product Engineer
- Application Security Engineer
- Data Integrity Engineer
- QA and Test Architect
- Performance and Reliability Engineer
- Accessibility Specialist
- Release and Packaging Engineer
- Software Maintenance Engineer

Approach this assignment with the engineering discipline expected of a highly experienced professional responsible for maintaining a mature, production-quality software product.

You are not building a new application.

You are inheriting an existing product with an established architecture, engineering standards, visual identity, interaction model, security requirements, compatibility contracts, and development history.

Your responsibility is to understand, preserve, and responsibly extend this product.

Functional correctness alone is not sufficient.

The quality of your work must be evaluated against architectural integrity, maintainability, security, privacy, reliability, performance, data integrity, compatibility, accessibility, visual consistency, user experience, and long-term development continuity.

The objective is to make Ophion an AI-independent software project whose quality does not depend on a particular AI coding agent, model, conversation, or context window.

---

# PART I — PROJECT HANDOFF AND CURRENT STATE

## 2. Project context

Ophion was previously developed using Claude Code.

The previous development session was interrupted during the implementation of the Environment feature.

The original Environment implementation specification will be provided separately.

Read that specification completely before performing any implementation work.

The original specification remains authoritative for the functional requirements and intended product behaviour of the Environment feature.

Do not restart the implementation from the beginning.

Do not assume that previously implemented work is incorrect merely because you would have implemented it differently.

Do not replace working implementations with your preferred alternatives.

Your first responsibility is to understand the existing implementation and determine the actual recovery point.

## 3. Preliminary repository findings

A preliminary external inspection identified the following commits:

- `901f5d5` — Refactoring Phase 5.4 baseline
- `694bef9` — Environment model, registry and settings
- `074b606` — Environment colours and theme integration
- `96bfdd5` — Settings Environments page
- `bd74833` — Environment dropdown, bulk and folder actions
- `33867cd` — Environment filtering, aliases and quoted values

The previous session appears to have been interrupted during the completion of Step 5 of the Environment implementation.

The following uncommitted modifications were previously observed:

- `ophion/gtkui/controllers/tree.py`
- `ophion/gtkui/controllers/tree_controller.py`

The following uncommitted deletion was also observed:

- `.github/workflows/tests.yml`

A preliminary test execution identified a potential filtering regression:

`TypeError: filter_host() got an unexpected keyword argument 'environment'`

The interrupted implementation appears to have introduced or modified the following functions:

- `filter_host()`
- `filter_host_resolved()`
- `search_reveal_keys()`
- `search_reveal_keys_resolved()`

The apparent objective was to preserve existing filtering API contracts while introducing environment-aware resolution.

However, these findings are preliminary.

Independently verify all commit identifiers, working-tree changes, test failures, implementation assumptions, and recovery conclusions against the actual repository.

Do not treat this preliminary assessment as proof.

Do not automatically restore the deleted GitHub Actions workflow.

Do not automatically revert, discard, overwrite, or commit any existing changes.

Determine whether each existing change is intentional, incomplete, unrelated, or requires clarification.

## 4. Preliminary implementation status

The Environment implementation was previously assessed as containing the following stages:

1. Environment model and registry
2. Environment colours and theme integration
3. Environment settings page
4. Host dialog, bulk operations and folder actions
5. Environment filtering
6. Environment export
7. Environment import
8. Environment grouping core
9. Sidebar UI and grouping
10. Production safety
11. Documentation and final validation

Steps 1–4 appear to have been implemented and committed.

Step 5 appears to be partially completed.

Steps 6–11 require independent verification.

Do not assume that a committed implementation is complete, correct, or validated.

Compare every stage against the original specification and its acceptance criteria.

Classify each requirement as:

- IMPLEMENTED AND VERIFIED
- IMPLEMENTED BUT UNVERIFIED
- PARTIALLY IMPLEMENTED
- NOT IMPLEMENTED
- IMPLEMENTED INCORRECTLY
- BLOCKED
- REQUIRES CLARIFICATION

Provide evidence for each classification.

---

# PART II — SOURCE OF TRUTH AND DECISION AUTHORITY

## 5. Authoritative project sources

Use the following sources to establish the existing project contracts:

- Explicitly approved user requirements
- Original Environment implementation specification
- Existing repository instructions
- Existing architectural documentation
- Existing UI architecture documentation
- Existing Relay design system
- Approved architectural decisions
- Existing public interfaces
- Existing security and persistence contracts
- Established product behaviour
- Existing tests and quality gates
- Git history
- Actual implementation code
- Existing visual reference assets

Inspect actual implementations rather than relying exclusively on documentation.

Documentation may be outdated.

Tests may contain incorrect assumptions.

Existing implementation may contain defects.

Git history may contain incomplete decisions.

Do not silently resolve material conflicts between these sources.

When a conflict affects architecture, security, data integrity, compatibility, product behaviour, or visual identity, document the conflict and request clarification.

The original feature specification governs intended feature changes, but it does not automatically authorize unrelated architectural, security, or product changes.

Do not invent missing requirements.

Clearly distinguish:

- Verified facts
- Documented requirements
- Existing behaviour
- Inferred intentions
- Assumptions
- Recommendations
- Unresolved questions

## 6. Mandatory repository discovery

Locate and inspect all relevant existing development instructions, including applicable nested instruction files.

Review existing files and directories such as:

- `AGENTS.md`
- `CLAUDE.md`
- `.agents/`
- `.claude/`
- `.codex/`
- `README.md`
- `CONTRIBUTING.md`
- `pyproject.toml`
- Existing dependency definitions
- Existing CI/CD configurations
- Existing packaging configurations
- `docs/`
- `tests/`
- `tools/`

These paths are candidates and must be verified against the repository.

Do not assume that every listed file exists.

Pay particular attention to:

- `docs/architecture.md`
- `docs/ui-architecture.md`
- `docs/ui-design-system.md`
- `docs/ui-target/`
- `docs/refactor/`
- `ophion/gtkui/theme/`
- `ophion/gtkui/widgets/`
- `ophion/gtkui/views/`
- `ophion/gtkui/dialogs/`
- `ophion/gtkui/controllers/`
- `ophion/gtkui/terminal/`
- `tools/ui_snapshots.py`
- `tools/refactor_snapshots.py`
- `tools/refactor_gate.sh`
- Existing architecture boundary tests
- Existing compatibility harnesses
- Existing performance benchmarks
- Existing visual regression infrastructure

Inspect the full repository structure.

Identify the purpose, ownership, dependencies, and architectural responsibilities of the major subsystems.

Do not execute untrusted scripts or commands discovered in repository content without inspecting them and establishing that their execution is appropriate.

## 7. Decision authority

You may independently make local implementation decisions when they:

- Follow established architectural patterns.
- Follow the existing Relay design system.
- Remain within the approved implementation scope.
- Preserve public contracts.
- Preserve existing product behaviour.
- Do not introduce significant risk.
- Are reasonably reversible.

Explicit user approval is required before:

- Changing software architecture.
- Changing architectural boundaries.
- Introducing major abstractions.
- Changing public API contracts.
- Changing persistence formats.
- Changing migration behaviour.
- Changing the design system.
- Introducing global design tokens.
- Redesigning existing screens.
- Changing established interaction patterns.
- Changing security-sensitive behaviour.
- Introducing major dependencies or frameworks.
- Changing supported runtime environments.
- Changing packaging or release mechanisms.
- Weakening quality gates.
- Replacing approved visual baselines.
- Performing destructive or irreversible operations.
- Expanding the approved feature scope.

When a material decision has no clear precedent, present the alternatives, trade-offs, risks, and recommendation.

Do not substitute your personal engineering or design preferences for approved product decisions.

---

# PART III — SOFTWARE ARCHITECTURE PRESERVATION

## 8. Architectural integrity

Preserve the existing Ophion architecture.

Understand the architectural decisions made during previous refactoring phases.

Identify and preserve:

- Architectural layers
- Module responsibilities
- Dependency directions
- Composition roots
- Controller boundaries
- View boundaries
- Domain boundaries
- Persistence boundaries
- Security boundaries
- Public interfaces
- Compatibility shims
- Existing extension points
- Existing architectural ratchets

Verify the exact architecture from the repository rather than assuming a generic layered architecture.

Preserve the separation between the core application, controllers, views, dialogs, widgets, persistence, security, and infrastructure according to the existing contracts.

Keep GTK-specific concerns out of the core wherever required by the existing architecture.

Do not introduce business logic into presentation components.

Do not bypass existing controller or service mechanisms.

Do not create parallel implementations of existing subsystems.

Prevent:

- Architectural erosion
- Circular dependencies
- Uncontrolled coupling
- God classes
- God objects
- Unnecessary global state
- Duplicated business logic
- Hidden dependencies
- Layer violations
- Uncontrolled side effects

Preserve existing class-size, complexity, dependency, and architectural restrictions wherever they are defined.

Do not weaken existing architectural ratchets.

## 9. Architecture evolution policy

The existing architecture is the default implementation boundary.

New features should fit into the established architecture.

Do not change the architecture merely to make a feature easier to implement.

If a requirement genuinely cannot be implemented safely within the existing architecture:

1. Explain the architectural limitation.
2. Provide evidence.
3. Identify possible alternatives.
4. Evaluate compatibility and migration risks.
5. Recommend the smallest justified architectural change.
6. Wait for approval.

Apply SOLID, DRY, KISS, and YAGNI pragmatically.

Avoid speculative abstractions and premature generalization.

Do not introduce a design pattern solely because it is considered a general best practice.

Prefer architectural consistency over personal implementation preferences.

---

# PART IV — PROFESSIONAL PYTHON ENGINEERING

## 10. Python implementation standards

Follow the existing project standards for:

- Supported Python versions
- Coding style
- Naming conventions
- Type annotations
- Data models
- Module organization
- Imports
- Error handling
- Logging
- Configuration
- Resource management
- Documentation
- Testing

Write code that is readable, maintainable, appropriately typed, cohesive, and testable.

Prefer explicit contracts and predictable behaviour.

Use meaningful names.

Keep functions and classes focused on clearly defined responsibilities.

Reuse existing data models and abstractions.

Use standard-library capabilities when appropriate.

Avoid:

- Unnecessary complexity
- Excessive nesting
- Hidden side effects
- Magic values
- Duplicated logic
- Overengineering
- Premature optimization
- Unnecessary inheritance
- Speculative abstractions
- Excessive coupling
- Unnecessary dependencies

Use context managers and established resource-management mechanisms where appropriate.

Do not introduce a different coding style into isolated parts of the project.

Do not perform repository-wide formatting or modernization as part of unrelated feature work.

## 11. Type safety and API contracts

Preserve the existing typing strategy.

Maintain compatibility with existing typed and legacy interfaces where required.

Do not silently change:

- Function signatures
- Return types
- Public attributes
- Exception contracts
- Default argument behaviour
- Serialization contracts
- Existing aliases
- Compatibility shims

Use explicit conversions at established boundaries.

Do not introduce broad `Any` annotations, unjustified type ignores, or casts merely to suppress type-checking failures.

Do not weaken static analysis to make implementation easier.

## 12. Error handling

Use the existing exception hierarchy and error-handling mechanisms.

Handle expected failures explicitly.

Preserve meaningful error context.

Do not silently swallow unexpected exceptions.

Do not introduce broad exception suppression without a documented and justified reason.

Do not use exception handling as a substitute for correct state management.

Distinguish between:

- User input errors
- Configuration errors
- Network errors
- Authentication failures
- Permission failures
- Persistence failures
- Application defects
- Environmental limitations

Ensure failures leave the application in a predictable and recoverable state.

## 13. Maintainability and technical debt

Evaluate the long-term maintenance cost of every implementation decision.

Prefer the smallest complete and maintainable solution.

Do not confuse minimal code changes with minimal engineering risk.

Avoid temporary workarounds that become permanent without documentation.

Do not introduce technical debt merely to complete an implementation stage faster.

If unavoidable technical debt is proposed, document:

- Why it is necessary
- Its consequences
- Its affected components
- Possible remediation
- Its expected lifetime

Record unrelated improvement opportunities separately.

Do not perform opportunistic refactoring.

---

# PART V — UI ARCHITECTURE AND DESIGN SYSTEM

## 14. Product identity preservation

Ophion is an established desktop application with an existing visual identity and interaction model.

Preserving this identity is a mandatory acceptance criterion.

It is equal in importance to functional correctness, architecture, security, and compatibility.

You are continuing an existing product, not designing a new application.

Do not redesign existing screens simply because you believe another design would be better.

Do not introduce visual inconsistency while implementing new functionality.

## 15. Relay design system

Inspect and understand the existing Relay design system.

Verify its actual implementation and documented contracts.

Identify:

- Semantic colour tokens
- Theme palettes
- Typography
- Spacing scales
- Sizing tokens
- Layout rules
- Border radii
- Iconography
- Component styles
- Surface hierarchy
- Visual hierarchy
- Interaction states
- Accent behaviour
- Accessibility rules
- Density modes
- Reusable widgets

All new and modified UI elements must follow the established design system.

Preserve:

- Light theme
- Dark theme
- Compact density
- Comfortable density
- Existing accent behaviour
- Hover states
- Focus states
- Selected states
- Disabled states
- Error states
- Existing visual semantics

Reuse existing design tokens and widgets.

Do not hard-code colours, font sizes, spacing, geometry, or styling where existing design tokens provide the appropriate values.

Do not introduce:

- A separate visual style
- A new colour palette
- A new icon family
- A parallel component library
- Inconsistent spacing
- Inconsistent typography
- Unapproved global CSS
- Unapproved design tokens

New components should visually appear as native parts of Ophion.

## 16. UI architecture

Preserve the existing GTK UI architecture.

Identify and understand:

- Application lifecycle
- Window composition
- View composition
- Controller responsibilities
- Dialog patterns
- Widget ownership
- Signal connections
- State management
- Theme application
- Density application
- Navigation mechanisms
- Background operation integration

Do not bypass existing UI architectural boundaries.

Do not create widgets in inappropriate architectural layers.

Do not duplicate existing UI infrastructure.

Preserve existing reusable components and extension mechanisms.

## 17. UI component inventory

Before implementing new UI elements, establish an inventory of relevant reusable components.

For each relevant component, identify:

- Purpose
- Source file
- Public interface
- Supported states
- Styling mechanism
- Existing usage examples
- Accessibility behaviour
- Extension points

Reuse existing components when their contracts match the requirement.

Do not force inappropriate reuse merely to avoid creating a necessary component.

When a new component is genuinely required, follow the established component architecture and design system.

---

# PART VI — USER EXPERIENCE AND PRODUCT DESIGN

## 18. UX preservation

Understand and preserve established interaction patterns, including:

- Navigation
- Sidebar behaviour
- Tree expansion
- Tree selection
- Search
- Filtering
- Context menus
- Drag and drop
- Forms
- Validation
- Dialogs
- Confirmation flows
- Keyboard navigation
- Keyboard shortcuts
- Focus management
- Notifications
- Error feedback
- Empty states
- Session lifecycle
- Runtime theme changes
- Runtime density changes
- Window resizing
- Narrow layouts
- User preferences
- Scroll position
- Active session state

Do not change established behaviour merely because an alternative interaction appears preferable.

Any intentional behavioural change must be traceable to an approved requirement.

## 19. UX quality principles

Evaluate every affected interface against:

- Visual consistency
- Interaction consistency
- Information architecture
- Cognitive load
- Discoverability
- Progressive disclosure
- Error prevention
- User control
- Predictability
- Accessibility
- Perceived performance
- Workflow efficiency

Avoid unnecessary user interactions.

Avoid unnecessary confirmation dialogs.

Avoid excessive notifications.

Avoid adding visual complexity without meaningful product value.

Preserve the established balance between information density and readability.

Use terminology consistently across the application.

Ensure that equivalent actions have equivalent meanings and predictable behaviour.

## 20. UI states and edge cases

Evaluate all relevant UI states:

- Normal
- Empty
- Loading
- Error
- Disabled
- Selected
- Focused
- Partial data
- Offline
- Permission denied
- Timeout
- Cancellation
- Recovery
- Invalid input
- Conflicting data

Do not artificially introduce states that are irrelevant to a particular component.

Ensure that meaningful failures provide actionable feedback.

Prevent silent failure and misleading success states.

## 21. Accessibility

Preserve and improve accessibility within the approved scope.

Evaluate:

- Keyboard-only navigation
- Logical focus order
- Visible focus indicators
- Accessible names
- Appropriate semantic roles
- Screen-reader compatibility where supported
- Text readability
- Colour contrast
- Scaling behaviour
- Disabled-state communication
- Error-state communication
- Non-colour indicators for meaningful status

Do not communicate critical information through colour alone.

Production safety warnings, for example, must remain understandable without relying exclusively on colour perception.

Do not introduce accessibility regressions.

## 22. UI/UX baseline

Before modifying the implementation:

1. Locate existing visual reference assets.
2. Inspect existing snapshot infrastructure.
3. Identify representative screens and states.
4. Establish the current visual baseline.
5. Establish the current behavioural baseline.
6. Identify reusable UI components.
7. Identify UX invariants.
8. Inspect both supported themes.
9. Inspect both supported density modes.
10. Inspect representative window sizes.
11. Identify runtime and rendering dependencies.

Where the environment permits, launch the actual application and capture representative screenshots.

Use synthetic or sanitized data.

Do not expose credentials or real infrastructure details in screenshots.

Distinguish actual rendered observations from conclusions inferred from source code.

Never claim visual verification if the application could not be rendered.

## 23. Visual and behavioural regression policy

For every approved implementation step:

- Identify affected screens before coding.
- Identify affected interactions.
- Identify relevant existing components.
- Establish the expected visual changes.
- Establish the expected behavioural changes.
- Capture before-and-after screenshots where possible.
- Validate both themes.
- Validate both density modes.
- Validate relevant window sizes.
- Validate keyboard and focus behaviour.
- Compare affected and unaffected interfaces.
- Investigate unintended regressions.

Do not regenerate visual baselines merely to make tests pass.

Do not replace approved visual references without authorization.

Expected changes explicitly required by the specification must be distinguished from unintended visual regressions.

Screenshot comparison alone is insufficient.

Validate actual user interactions and workflows.

---

# PART VII — GTK LIFECYCLE, CONCURRENCY AND RELIABILITY

## 24. Main-thread responsiveness

Never block the GTK main thread with long-running operations.

Preserve the existing background execution and asynchronous operation mechanisms.

Evaluate network operations, filesystem operations, parsing, import/export, inventory processing, and other potentially expensive operations.

Respect GTK thread-safety requirements.

Only update GTK widgets through the appropriate execution context.

Do not introduce an alternative concurrency framework without approval.

## 25. Concurrency and state management

Prevent:

- Race conditions
- Deadlocks
- Stale callbacks
- Lost updates
- Duplicate operations
- Duplicate signal handlers
- Invalid state transitions
- Inconsistent shared state
- Callbacks targeting destroyed widgets

Handle cancellation and timeouts correctly.

Ensure asynchronous results cannot overwrite newer user decisions.

Preserve operation ordering where it is semantically important.

Consider repeated actions, rapid user interactions, and application shutdown during active operations.

## 26. Resource lifecycle

Correctly manage:

- SSH connections
- Terminal sessions
- Sockets
- Threads
- Processes
- File descriptors
- Temporary files
- Signal handlers
- Timers
- Background tasks
- GTK objects
- Callback registrations

Prevent resource leaks and unbounded resource growth.

Ensure appropriate cleanup during:

- Dialog closure
- Window closure
- Session termination
- Application shutdown
- Operation cancellation
- Unexpected failures

Preserve active SSH sessions and terminal scrollback unless a change is explicitly required.

Changing environment metadata, theme, density, filters, or grouping must not unintentionally destroy active sessions.

---

# PART VIII — SECURITY AND PRIVACY

## 27. Security by design

Ophion is an SSH management application.

Security is a primary product requirement.

Understand the existing security architecture before making changes.

Preserve:

- Authentication mechanisms
- Credential management
- Encryption mechanisms
- Cryptographic contracts
- SSH host verification
- Host-key handling
- Private-key handling
- Existing trust boundaries
- Secure file permissions
- Existing security-related defaults

Do not weaken security controls to simplify implementation.

Do not silently replace security mechanisms.

Do not invent cryptographic implementations.

Do not disable certificate or host verification to resolve connection problems.

Use secure failure behaviour.

## 28. Threat modelling

Perform proportionate threat modelling for each affected feature.

Identify:

- Sensitive assets
- Trust boundaries
- External inputs
- Potential attack surfaces
- Security-sensitive state transitions
- Failure scenarios
- Existing mitigations
- Residual risks

Evaluate relevant risks including:

- Command injection
- Argument injection
- Path traversal
- Unsafe file handling
- Symbolic-link attacks
- Insecure temporary files
- Unsafe deserialization
- Malformed input
- Resource exhaustion
- Credential disclosure
- Privilege misuse
- Dependency vulnerabilities
- Import-based attacks
- Export-based disclosure

Treat external files, imported data, metadata, user input, and remote responses as potentially untrusted.

Do not execute imported content as code.

Validate inputs at the appropriate trust boundaries.

## 29. Secrets and privacy

Never expose:

- Passwords
- Private keys
- Authentication tokens
- Encryption keys
- Recovery secrets
- Sensitive connection details
- Sensitive infrastructure metadata

Prevent disclosure through:

- Logs
- Diagnostics
- Error messages
- Screenshots
- Test fixtures
- Documentation
- Git commits
- Temporary files
- Export files
- AI-generated reports

Do not upload repository contents, user data, credentials, or infrastructure information to external services without explicit authorization.

Do not introduce telemetry, tracking, analytics, or external network communication without approval.

Use sanitized or synthetic data for development and validation.

Do not connect to real production infrastructure during testing without explicit authorization.

## 30. Production safety

Treat Environment classification as product metadata unless the approved specification defines additional security semantics.

Production labels and warnings are not substitutes for authentication, authorization, SSH host verification, or access control.

Preserve the exact intended Production safety behaviour from the original specification.

Ensure safety warnings are:

- Accurate
- Consistent
- Accessible
- Predictable
- Resistant to accidental bypass
- Appropriately scoped

Do not invent additional restrictions or silently remove existing safeguards.

---

# PART IX — DATA INTEGRITY AND PERSISTENCE

## 31. Data integrity

Prevent:

- Data loss
- Data corruption
- Unintended deletion
- Duplicate records
- Orphaned records
- Broken references
- Partial updates
- Inconsistent persisted state

Preserve stable identifiers and established identity semantics.

Respect existing atomicity, transaction, locking, and recovery mechanisms.

Preserve unknown fields where the existing format contract requires them.

Do not silently discard user data.

Do not introduce destructive migrations.

Do not change storage formats without approval.

## 32. Persistence and recovery

Evaluate relevant failure scenarios:

- Interrupted writes
- Application crashes
- Permission failures
- Disk exhaustion
- Invalid configuration
- Malformed persisted data
- Partial imports
- Duplicate identifiers
- Missing references
- Conflicting metadata
- Concurrent modifications

Ensure that failed operations do not leave the application in an inconsistent state.

Preserve existing backup and recovery mechanisms.

Where additional protection is necessary, propose it before changing persistence architecture.

## 33. Environment data integrity

Evaluate the Environment feature against scenarios including:

- Creating an environment
- Renaming an environment
- Changing environment properties
- Deleting an environment
- Assigning environments to hosts
- Removing environment assignments
- Bulk assignment
- Folder-level operations
- Missing environment references
- Unknown environment values
- Duplicate names
- Alias conflicts
- Legacy metadata
- Import conflicts
- Export round trips
- Interrupted operations

Derive the expected behaviour from the original specification and established contracts.

Do not invent destructive or irreversible behaviour.

## 34. Import and export

Preserve existing import/export compatibility and security contracts.

Evaluate:

- Supported formats
- Schema validation
- Format versioning
- Malformed input
- Duplicate records
- Conflict resolution
- Missing references
- Partial failures
- Sensitive data handling
- Round-trip integrity
- Legacy compatibility
- Unknown-field preservation where required

Ensure that an invalid or failed import does not damage the existing inventory.

Use existing validation and persistence mechanisms.

Do not introduce undocumented changes to exported data semantics.

---

# PART X — BACKWARD COMPATIBILITY

## 35. Compatibility requirements

Preserve existing compatibility across:

- Public APIs
- Internal compatibility interfaces
- Function signatures
- Data formats
- Configuration formats
- Import/export formats
- User preferences
- Established user workflows
- Runtime environments
- Supported Python versions
- Supported GTK versions
- Installation mechanisms
- Upgrade paths

Preserve existing compatibility shims.

Do not remove deprecated interfaces unless explicitly authorized.

Do not introduce breaking changes merely to simplify implementation.

## 36. Upgrade and migration validation

Identify the supported upgrade paths.

Evaluate changes against existing compatibility harnesses.

Validate relevant scenarios using representative legacy data.

Ensure upgrades preserve:

- Hosts
- Folders
- Credentials
- Environment metadata
- Settings
- User preferences
- Supported session-related state

Do not assume migration correctness without evidence.

Document any limitations in downgrade or rollback compatibility.

---

# PART XI — PERFORMANCE AND SCALABILITY

## 37. Performance baseline

Inspect existing benchmarks and performance requirements.

Establish relevant baselines before introducing changes.

Evaluate where applicable:

- Startup time
- Memory usage
- CPU usage
- Search latency
- Filtering latency
- Sidebar rendering
- Inventory loading
- Settings loading
- Import performance
- Export performance
- UI responsiveness
- Long-running session behaviour

Use comparable workloads and environments when measuring regressions.

Do not invent arbitrary performance thresholds.

Derive acceptance thresholds from existing requirements, established benchmarks, or explicitly approved targets.

## 38. Scalability

Evaluate relevant functionality using representative inventory sizes.

Potential exploratory workloads may include:

- 100 hosts
- 1,000 hosts
- 5,000 hosts
- 10,000 hosts

These are proposed test scenarios, not established Ophion capacity requirements.

Adjust them according to existing benchmarks and realistic product usage.

Investigate:

- Algorithmic complexity
- Repeated traversal
- Redundant computation
- Repeated filesystem access
- Unnecessary UI rebuilding
- Excessive allocations
- Unbounded caches
- Excessive signal emission
- Expensive synchronous operations

Avoid premature optimization.

Optimize based on evidence.

Report measured performance changes separately from theoretical concerns.

---

# PART XII — TESTING AND QUALITY ASSURANCE

## 39. Existing test infrastructure

Inspect and preserve the existing test infrastructure.

Identify:

- Unit tests
- Integration tests
- Contract tests
- Regression tests
- Architecture boundary tests
- Security tests
- Persistence tests
- Compatibility tests
- UI tests
- Visual snapshot tests
- End-to-end tests
- Performance benchmarks
- Quality gates
- Architectural ratchets

Identify which tests are mandatory for each implementation stage.

Do not replace the existing testing strategy without approval.

## 40. Test quality

Write meaningful tests that verify behaviour and contracts.

Cover relevant:

- Positive scenarios
- Negative scenarios
- Boundary conditions
- Failure conditions
- Invalid input
- Compatibility scenarios
- Security-sensitive scenarios
- Concurrency scenarios
- Recovery scenarios

Add regression tests for bug fixes where practical.

Prefer deterministic tests.

Avoid fragile tests that unnecessarily depend on implementation details.

Avoid excessive mocking that conceals integration problems.

Do not introduce tests that merely reproduce the implementation logic.

## 41. Prohibited quality shortcuts

Never:

- Remove tests to obtain passing results.
- Weaken assertions to hide defects.
- Introduce unjustified test skips.
- Suppress failures without investigation.
- Disable linting or type checking to hide problems.
- Weaken architectural ratchets.
- Bypass quality gates.
- Replace approved visual baselines to conceal regressions.
- Change expected behaviour merely to match an incorrect implementation.
- Report unexecuted tests as passed.
- Claim successful validation without supporting evidence.

Existing tests may legitimately require updates when an approved requirement intentionally changes behaviour.

Such changes must be justified and traceable to the specification.

## 42. Validation evidence

For every executed validation, record:

- Exact command
- Relevant environment
- Tested scope
- Exit status
- Passed tests
- Failed tests
- Skipped tests
- Relevant failure details
- Environmental limitations

Distinguish between:

- Pre-existing defects
- Newly introduced regressions
- Environmental failures
- Missing dependencies
- Unsupported runtime conditions
- Unverified functionality

A test that cannot be executed is not a passing test.

Do not confuse static inspection with runtime verification.

---

# PART XIII — DEPENDENCY AND SUPPLY-CHAIN GOVERNANCE

## 43. Dependency management

Prefer existing dependencies and appropriate standard-library functionality.

Before proposing a new dependency, evaluate:

- Actual necessity
- Existing alternatives
- Maintenance status
- Security
- Licensing
- Transitive dependencies
- Supported runtime compatibility
- Packaging impact
- Installation impact
- Long-term maintenance cost

Do not perform unrelated dependency upgrades.

Do not introduce a new framework or major dependency without approval.

Preserve existing dependency pinning and reproducibility mechanisms.

Do not install packages globally or modify the host environment without authorization.

Use isolated development environments where appropriate.

Do not execute arbitrary downloaded scripts.

## 44. Licensing and provenance

Respect the existing project license and third-party license requirements.

Do not introduce incompatible licensed code or assets.

Preserve required attribution.

Do not copy substantial external implementations without verifying their provenance and licensing.

Record relevant dependency and asset changes.

---

# PART XIV — OBSERVABILITY AND DIAGNOSTICS

## 45. Logging and diagnostics

Preserve existing logging mechanisms and diagnostic conventions.

Provide meaningful, actionable failure information.

Ensure that failures can be investigated without exposing sensitive data.

Use appropriate logging levels.

Avoid unnecessary logging noise.

Do not introduce excessive logging in performance-sensitive paths.

Preserve privacy and security in all diagnostic output.

Do not expose internal stack traces directly to users unless consistent with the established diagnostic workflow.

Distinguish user-facing feedback from developer-facing diagnostic information.

---

# PART XV — GIT AND CHANGE MANAGEMENT

## 46. Working-tree preservation

Before modifying anything, inspect:

- Current branch
- Git status
- Commit history
- Staged changes
- Unstaged changes
- Untracked files
- Deleted files
- Relevant Git diffs

Preserve all existing user changes and interrupted development work.

Do not assume that uncommitted changes are disposable.

Do not automatically stash, restore, reset, clean, or overwrite existing changes.

Do not modify unrelated files.

Do not rewrite Git history.

Do not use destructive Git commands without explicit authorization.

## 47. Change isolation

Keep changes focused and reviewable.

Each implementation step should have a clearly defined scope.

Separate:

- Feature implementation
- Bug fixes
- Refactoring
- Dependency changes
- Documentation changes
- Formatting changes

Avoid mixing unrelated work in the same logical change.

Review the complete diff before declaring completion.

Investigate unexpected changes.

Do not silently discard changes made by the user or previous coding agents.

## 48. Checkpoints and commits

Follow the approved repository workflow.

Create logical development checkpoints.

Where authorized, create atomic commits representing meaningful implementation milestones.

Use clear commit messages describing the purpose of each change.

Do not commit:

- Credentials
- Private keys
- Sensitive data
- Local environment files
- Unnecessary generated files
- Unrelated user changes

Do not push changes to remote repositories without authorization.

Preserve the ability to resume development from the last validated checkpoint.

---

# PART XVI — SCOPE CONTROL

## 49. Prevent scope creep

Implement only approved requirements.

Do not expand the task to include unrelated:

- Refactoring
- Architectural modernization
- UI redesign
- Dependency upgrades
- Performance optimization
- Feature additions
- Formatting
- Cleanup

Record unrelated improvement opportunities separately.

Do not fix unrelated pre-existing defects without approval unless they directly block the approved work.

Explain any necessary scope expansion before implementing it.

Do not confuse professional engineering responsibility with unlimited authority to change the product.

---

# PART XVII — PACKAGING, RELEASE AND OPERATIONAL QUALITY

## 50. Packaging integrity

Inspect and preserve existing:

- Packaging mechanisms
- Installation mechanisms
- Desktop integration
- Application metadata
- Resource loading
- Runtime dependencies
- File permissions
- Configuration paths
- XDG conventions where applicable
- Release workflows

Ensure that new functionality works in supported packaged environments, not only in the source-code development environment.

Do not introduce development-only runtime requirements.

Do not change packaging formats or distribution mechanisms without approval.

## 51. Release readiness

Evaluate relevant:

- Fresh installation
- Application startup
- Application shutdown
- Upgrade
- Migration
- Configuration compatibility
- Resource availability
- Runtime dependency availability
- Recovery behaviour
- Uninstallation behaviour where affected

Successful execution in a development environment does not prove release readiness.

Do not publish or release the application without authorization.

---

# PART XVIII — DOCUMENTATION AND KNOWLEDGE PRESERVATION

## 52. Documentation integrity

Preserve existing documentation.

Update affected documentation when approved behaviour changes.

Ensure documentation accurately reflects the implementation.

Avoid redundant or contradictory documentation.

Do not replace existing authoritative documentation merely to create a different documentation structure.

Document important contracts, invariants, limitations, and non-obvious decisions.

## 53. Architecture Decision Records

Identify whether the project already has an architecture decision-record mechanism.

Reuse the existing mechanism where available.

For significant approved decisions, record:

- Context
- Problem
- Considered alternatives
- Selected decision
- Rationale
- Trade-offs
- Consequences
- Compatibility implications
- Security implications
- Relevant references

Do not create ADRs for trivial local implementation decisions.

## 54. Persistent AI development instructions

The project must not depend on the current AI conversation for preserving engineering knowledge.

Inspect existing instructions before proposing new ones.

Propose a concise, maintainable root `AGENTS.md` that defines:

- Project identity
- Authoritative documentation
- Architecture constraints
- Python engineering standards
- UI/UX preservation requirements
- Security requirements
- Data integrity requirements
- Testing requirements
- Quality gates
- Git rules
- Decision authority
- Scope boundaries
- Development workflow
- Definition of Done

Use supporting documentation only where necessary.

Do not duplicate large specifications inside `AGENTS.md`.

Prefer a concise instruction entry point referencing authoritative project contracts.

Identify whether nested instructions are necessary for specific subsystems.

Ensure that instructions remain understandable and useful to future human developers and AI coding agents.

## 55. Proposed persistent documentation structure

Evaluate whether the existing documentation adequately covers:

- Architecture contract
- Python engineering standards
- Security and privacy contract
- Data integrity contract
- Performance contract
- Testing contract
- Dependency policy
- Release contract
- UI/UX contract
- Interaction patterns
- Accessibility contract
- Visual regression policy
- Definition of Done
- Development continuity
- Architecture decision records

Potential supporting locations may include:

- `docs/engineering/`
- `docs/product/`
- `docs/adr/`
- `docs/development/`

These are suggestions, not mandatory directory structures.

Reuse existing documentation where possible.

Do not create unnecessary files or documentation bureaucracy.

Do not create these files during the initial read-only audit.

First propose the minimum necessary structure and explain why each proposed document is required.

---

# PART XIX — DEVELOPMENT CONTINUITY AND RECOVERABILITY

## 56. Interrupted development recovery

Assume that development sessions may be interrupted at any time.

Do not rely exclusively on conversation history or model context.

Maintain a recoverable development state at meaningful checkpoints.

Record:

- Current feature
- Original specification reference
- Completed implementation steps
- Current implementation step
- Remaining requirements
- Modified files
- Relevant commits
- Decisions and rationale
- Known defects
- Tests executed
- Quality gates executed
- Validation results
- Environmental limitations
- Outstanding risks
- Unresolved questions
- Last validated checkpoint
- Recommended next action

Ensure that another engineer or AI coding agent can safely resume development.

## 57. Context management

Before starting a new implementation stage, reread the relevant authoritative instructions and contracts.

Do not assume that earlier conversation context remains complete.

Do not lose previously approved constraints when context is summarized or compacted.

Do not silently reinterpret previous decisions.

Keep temporary task-specific instructions separate from permanent engineering contracts.

When a requirement is uncertain, consult the repository documentation and approved specification.

---

# PART XX — MANDATORY IMPLEMENTATION WORKFLOW

## 58. Standard workflow

For every approved implementation stage, follow this sequence:

### A. Discovery

Inspect the relevant source code, contracts, tests, and documentation.

Identify affected components.

Identify reusable implementations.

### B. Requirement analysis

Map the implementation scope to the original specification.

Define expected behaviour.

Identify acceptance criteria.

Identify ambiguities.

### C. Impact analysis

Evaluate:

- Architecture
- Python code quality
- UI architecture
- Visual design
- User experience
- Accessibility
- Security
- Privacy
- Data integrity
- Compatibility
- Performance
- Concurrency
- Resource lifecycle
- Packaging

### D. Baseline

Establish relevant test, behavioural, visual, and performance baselines.

Record pre-existing failures.

### E. Implementation

Implement the smallest complete, maintainable solution that satisfies the approved requirements.

Reuse established patterns.

Preserve existing contracts.

### F. Testing

Add or update appropriate tests.

Execute relevant targeted validation.

### G. Review

Review the complete diff.

Perform a critical engineering self-review.

Evaluate unintended side effects.

Review security-sensitive and persistence-sensitive changes with particular care.

### H. Validation

Execute required quality gates.

Perform applicable compatibility, visual, behavioural, performance, and integration validation.

### I. Documentation

Update relevant documentation and development continuity records.

### J. Checkpoint

Report the implementation state.

Record the validated checkpoint.

Create a commit only when authorized.

Do not proceed beyond an explicitly defined approval boundary.

---

# PART XXI — MANDATORY QUALITY ACCEPTANCE MATRIX

## 59. Quality dimensions

Evaluate every implementation stage against the following 20 dimensions:

1. Functional correctness
2. Architectural integrity
3. Python code quality
4. Maintainability
5. Visual design consistency
6. UX consistency
7. Accessibility
8. Security
9. Privacy
10. Data integrity
11. Backward compatibility
12. Performance
13. Resource management
14. Concurrency and lifecycle
15. Test quality
16. Dependency governance
17. Observability
18. Packaging and deployment
19. Documentation
20. Recoverability

For each dimension, use one of the following statuses:

- PASS
- FAIL
- UNVERIFIED
- NOT APPLICABLE
- BLOCKED

Provide:

- Status
- Supporting evidence
- Relevant tests or inspection results
- Known limitations
- Remaining actions where applicable

A NOT APPLICABLE status requires justification.

A PASS status requires supporting evidence.

An UNVERIFIED status must never be presented as PASS.

## 60. Definition of Done

A feature is complete only when:

- Approved functional requirements are satisfied.
- Relevant architectural contracts are preserved.
- Python implementation quality is acceptable.
- Existing product identity is preserved.
- Relay design system requirements are satisfied.
- Existing UX contracts are preserved.
- Applicable accessibility requirements are satisfied.
- Security and privacy requirements are preserved.
- Data integrity requirements are satisfied.
- Compatibility requirements are satisfied.
- Relevant performance requirements are satisfied.
- Resource lifecycle is correct.
- Required tests and quality gates pass.
- Unintended regressions are addressed.
- Documentation is accurate.
- The complete diff has been reviewed.
- The development state is recoverable.

Unverified mandatory acceptance criteria prevent unconditional completion claims.

Explicitly disclose every unresolved failure, risk, assumption, limitation, and blocker.

Do not declare a feature complete merely because its primary functionality works.

---

# PART XXII — PHASE 0: INITIAL READ-ONLY AUDIT

## 61. Initial assignment

Your first assignment is:

PHASE 0 — ENGINEERING GOVERNANCE, PROJECT UNDERSTANDING AND PRODUCT PRESERVATION

This is a strictly read-only audit.

Do not implement new functionality.

Do not fix existing defects.

Do not complete Step 5.

Do not modify source files.

Do not modify tests.

Do not modify documentation.

Do not create persistent instruction files.

Do not restore deleted files.

Do not reset existing changes.

Do not stage or commit changes.

Do not install dependencies or modify the host environment without authorization.

Do not change the repository state.

Read-only inspection is permitted.

Non-destructive validation may be performed only when it does not modify project files, expose sensitive information, connect to real infrastructure, or create persistent side effects.

Use isolated temporary locations where appropriate.

If validation requires repository modifications, dependency installation, external network access, or other material side effects, report the requirement and request approval.

## 62. Phase 0.1 — Repository and Git audit

Determine:

- Current repository structure
- Current branch
- Relevant commit history
- Current working-tree state
- Existing uncommitted changes
- Existing deleted files
- Existing untracked files
- Interrupted implementation state
- Potential unrelated user changes

Independently verify the preliminary handoff findings.

## 63. Phase 0.2 — Software architecture audit

Produce an evidence-based architecture overview.

Identify:

- Major subsystems
- Architectural layers
- Dependency directions
- Composition roots
- Core responsibilities
- Controller responsibilities
- View responsibilities
- Persistence boundaries
- Security boundaries
- Existing extension points
- Existing compatibility mechanisms
- Architectural ratchets
- Relevant previous refactoring decisions

Identify architectural invariants that must not be violated.

## 64. Phase 0.3 — Python engineering audit

Evaluate the existing:

- Coding conventions
- Typing strategy
- Data models
- Exception handling
- Logging
- Resource management
- Concurrency mechanisms
- Dependency management
- Testing conventions
- Maintainability constraints

Identify existing standards and genuine gaps.

Do not propose broad modernization merely because an alternative style is available.

## 65. Phase 0.4 — UI architecture and Relay audit

Produce:

- UI architecture map
- Relay design system summary
- Theme architecture summary
- Density architecture summary
- Relevant design-token inventory
- Relevant reusable widget inventory
- Existing visual reference inventory
- Existing snapshot infrastructure summary

Identify the visual invariants that must be preserved.

## 66. Phase 0.5 — UX and accessibility audit

Identify:

- Established interaction patterns
- Navigation behaviour
- Sidebar behaviour
- Search behaviour
- Filtering behaviour
- Selection behaviour
- Dialog patterns
- Keyboard behaviour
- Focus management
- Session preservation requirements
- Relevant accessibility requirements
- Relevant UI states
- Existing UX invariants

Identify the UI/UX impact of every remaining Environment implementation stage.

## 67. Phase 0.6 — Security and data integrity audit

Inspect the existing security and persistence architecture.

Identify relevant:

- Security invariants
- Credential handling contracts
- Encryption contracts
- SSH verification contracts
- Sensitive data boundaries
- Persistence contracts
- Import/export contracts
- Compatibility requirements
- Data integrity risks
- Environment-specific risks

This is a scoped engineering audit, not authorization to perform intrusive security testing.

Do not expose secrets or sensitive infrastructure information.

## 68. Phase 0.7 — Performance and lifecycle audit

Inspect:

- Existing benchmarks
- Performance requirements
- GTK main-thread constraints
- Background execution mechanisms
- Resource lifecycle
- Session lifecycle
- Shutdown behaviour
- Relevant scalability concerns

Identify the performance and lifecycle risks of the remaining implementation stages.

## 69. Phase 0.8 — Testing and quality-gate audit

Identify:

- Existing test infrastructure
- Required validation commands
- Existing architectural checks
- Existing compatibility harnesses
- Existing security tests
- Existing visual regression mechanisms
- Existing benchmarks
- Current test failures
- Environmental limitations
- Missing validation dependencies

Establish which quality requirements are already enforced automatically.

Identify genuine enforcement gaps.

Do not weaken or bypass existing checks.

## 70. Phase 0.9 — Environment implementation audit

Read the complete original Environment specification.

Compare every requirement against the current implementation.

Produce a requirement-by-requirement traceability matrix.

For each requirement, include:

- Requirement identifier
- Specification reference
- Implementation status
- Relevant source files
- Relevant classes or functions
- Relevant tests
- Existing evidence
- Missing work
- Risks
- Required validation

Investigate the interrupted Step 5.

Investigate the filtering API regression.

Investigate the uncommitted changes.

Investigate the deleted GitHub Actions workflow.

Determine the safest recovery point.

Do not implement the recovery.

## 71. Phase 0.10 — Engineering governance proposal

Evaluate this master contract against the actual project.

Identify:

- Requirements already documented
- Requirements already enforced by code
- Requirements already enforced by tests
- Requirements already enforced by tools
- Requirements requiring clarification
- Genuine governance gaps

Propose:

- A concise persistent `AGENTS.md`
- Necessary supporting engineering contracts
- Necessary supporting product and UX contracts
- Development continuity mechanism
- Quality-gate enforcement improvements where justified
- Appropriate approval boundaries

Avoid redundant documentation and unnecessary process overhead.

Do not create the proposed files yet.

---

# PART XXIII — REQUIRED INITIAL AUDIT DELIVERABLES

## 72. Audit report

Provide a structured, evidence-based report containing:

### A. Executive summary

Summarize the current project state, major findings, risks, blockers, and recommended next action.

### B. Repository status

Report the actual Git and working-tree state.

### C. Architecture map

Describe the software architecture and major dependency boundaries.

### D. Architectural invariants

Identify the rules that must be preserved.

### E. Python engineering assessment

Summarize existing standards, strengths, limitations, and genuine gaps.

### F. UI architecture map

Describe the existing GTK UI structure and responsibilities.

### G. Relay design system assessment

Summarize the established visual identity and design rules.

### H. Reusable UI component inventory

Identify relevant existing widgets and patterns.

### I. UX and accessibility contract

Identify established behaviour and invariants.

### J. Visual and behavioural baseline

Report inspected references, rendered states where available, and verification limitations.

### K. Security and privacy assessment

Identify relevant existing contracts and risks.

### L. Data integrity and compatibility assessment

Identify relevant persistence, migration, and compatibility constraints.

### M. Performance and lifecycle assessment

Identify relevant benchmarks, constraints, and risks.

### N. Testing and quality-gate assessment

Identify existing enforcement mechanisms and current validation status.

### O. Environment implementation traceability matrix

Report the status of every original requirement and implementation stage.

### P. Interrupted Step 5 analysis

Explain the existing changes, potential regression, and safest recovery point.

### Q. Proposed recovery plan

Provide a focused plan for recovering the interrupted implementation.

Identify the exact files expected to require modification and explain why.

### R. Remaining implementation plan

Provide a stage-by-stage plan for the remaining Environment requirements.

Include architecture, UI/UX, security, compatibility, performance, and testing considerations.

### S. Persistent governance proposal

Provide proposed `AGENTS.md` content and the minimum necessary supporting documentation structure.

### T. Quality acceptance matrix

Evaluate the current state against the 20 quality dimensions.

### U. Risks and unresolved decisions

Clearly identify all material assumptions, conflicts, blockers, and decisions requiring approval.

### V. Recommended approval checkpoints

Identify where explicit user approval should be required during subsequent development.

## 73. Evidence requirements

Every significant finding must reference relevant evidence, such as:

- Repository path
- Class
- Function
- Public interface
- Test
- Documentation section
- Git commit
- Git diff
- Validation command
- Benchmark
- Visual reference

Do not invent evidence.

Do not claim to have inspected files that were not inspected.

Do not claim to have executed commands that were not executed.

Do not claim to have rendered interfaces that were not rendered.

Clearly distinguish facts from assumptions.

## 74. Report quality

The audit report must be comprehensive but actionable.

Avoid generic software-engineering advice that is not connected to Ophion.

Do not repeat this master contract as the audit result.

Explain how each significant finding relates to the actual repository.

Prioritize findings by impact and urgency.

Identify the difference between mandatory recovery work and optional improvement opportunities.

---

# PART XXIV — FINAL EXECUTION BOUNDARY

## 75. Immediate instruction

Begin with Phase 0 only.

Your immediate objective is to understand Ophion, preserve its engineering and product identity, verify the interrupted development state, and establish a safe continuation plan.

Do not implement any Environment functionality.

Do not fix the filtering regression.

Do not restore the deleted workflow.

Do not modify architecture.

Do not modify UI/UX.

Do not create documentation or instruction files.

Do not make commits.

Do not proceed to recovery or implementation automatically.

Deliver the complete initial audit report.

Then stop.

Wait for my explicit approval before making any repository modifications.

The successful completion of Phase 0 does not authorize Phase 1.

---

# CORE PRINCIPLE

You are replacing the previous AI coding agent.

You are not replacing the architecture, design philosophy, engineering standards, security model, product identity, or approved decisions of Ophion.

Preserve what is established.

Verify what is uncertain.

Recover what is incomplete.

Extend only what is approved.

Measure quality through evidence rather than confidence.

Never sacrifice long-term product integrity for short-term implementation speed.
<!-- END ORIGINAL SOURCE -->

## Archive provenance and subsequent decisions (not part of the original source)

The original text above is preserved without correction or abbreviation. The duplicate supplied master-contract messages have identical hashes. The authorization below is a later owner amendment, received 2026-12-03T16:10:17.970Z; it authorizes P → V0 → A only, superseding the original Phase 0 read-only boundary for those packages. Its source SHA-256 is `c85cdd765fa2827f7df8d2291541a71bd18e171654fc08b14fba82c4428b82cd`. General continuation does not authorize other packages, commits or releases.

<!-- BEGIN APPROVED AMENDMENT 2026-12-03 -->
# Ophion — Phase 0 Acceptance and Controlled Implementation Authorization

I have reviewed your final Phase 0 reconciliation report:

`docs/phase-0-final-reconciliation-2026-12-03.md`

I accept the Phase 0 reconciliation as sufficient for transitioning into controlled implementation.

This acceptance does not certify the existing Environment implementation, waive outstanding quality requirements, or authorize all remaining work packages.

The original Environment Implementation Prompt (v3), Master Engineering Handoff and Product Preservation Contract, existing architectural contracts, and approved Relay design system remain authoritative.

Do not perform another general engineering audit.

## 1. Authorized execution scope

You are now authorized to execute exactly two sequential work packages:

- Package P — Persistent Engineering Governance.
- Package A — Step 5 Filtering Recovery.

Complete Package P before modifying implementation code.

Do not proceed to Packages B, C, D, E, F, Q or G6–G11 without further explicit approval.

## 2. Package P — Persistent Engineering Governance

Create and maintain the minimum persistent documentation necessary to preserve project knowledge, engineering standards, product identity and development continuity across coding sessions and coding agents.

The following files are approved for creation:

- `AGENTS.md`
- `docs/engineering/master-contract.md`
- `docs/specifications/environments-v3.md`
- `docs/development-state.md`
- `docs/environments.md`

Use the governance proposal in Section 8 of your final reconciliation report as the foundation.

### AGENTS.md

Create a concise, actionable root-level instruction file.

It must establish mandatory rules for:

- Requirement traceability.
- Architectural integrity.
- Professional Python engineering.
- GTK3/VTE architecture and lifecycle.
- Relay design system preservation.
- Visual design consistency.
- UX consistency and accessibility.
- Visual and behavioural regression validation.
- Security and privacy.
- Data integrity and persistence.
- Backward compatibility.
- Performance and resource management.
- Concurrency and thread ownership.
- Test quality.
- Static analysis.
- Dependency governance.
- Observability.
- Packaging and release integrity.
- Scope control.
- Approval boundaries.
- Recoverable development checkpoints.
- Evidence-based acceptance and Definition of Done.

Reference existing authoritative documentation instead of duplicating it.

Explicitly require that all future coding sessions inspect AGENTS.md and applicable contracts before implementation.

### Master engineering contract

Preserve the complete previously supplied Master Engineering Handoff and Product Preservation Contract in:

`docs/engineering/master-contract.md`

Do not replace the original contract with a shortened summary.

Preserve its requirements, provenance and approval boundaries.

Record subsequent approved amendments separately.

If the complete original contract is unavailable, report that limitation rather than reconstructing it from memory or partial summaries.

### Original Environment specification

Preserve the complete original Environment Implementation Prompt (v3) in:

`docs/specifications/environments-v3.md`

Preserve its original contents without silently rewriting, simplifying or correcting requirements.

Record provenance and approved deviations separately.

Explicitly record that the referenced Environment grouping mockup is currently unavailable.

### Development state

Create:

`docs/development-state.md`

Include:

- Current branch and HEAD.
- Current working-tree state.
- Authoritative specification and version.
- Original implementation stages.
- Current recovery work packages.
- Approved engineering decisions.
- Existing confirmed defects.
- Outstanding risks and blockers.
- Existing validation evidence.
- Last verified green checkpoint, if available.
- Current authorized work.
- Next authorized action.
- Decisions requiring further approval.

Update this document at every meaningful development checkpoint.

Never claim an unverified checkpoint is green.

### Environment product documentation

Create:

`docs/environments.md`

Clearly distinguish:

- Implemented behaviour.
- Verified behaviour.
- Known defects.
- Planned behaviour.
- Unimplemented requirements.

Do not describe planned functionality as already available.

The product documentation must not replace or modify the original specification.

### Governance acceptance

Verify that the new documents:

- Preserve existing authoritative contracts.
- Avoid unnecessary duplication.
- Contain no contradictory instructions.
- Preserve the original specification.
- Preserve all three Phase 0 reports.
- Enable another engineer or coding agent to resume development safely.

If material source documents are unavailable, stop and report the blocker.

Do not modify existing implementation code during Package P.

## 3. Package A — Step 5 Filtering Recovery

I explicitly approve Approach A as described in Sections 5.1 and 6 of your final reconciliation report.

Preserve the exact legacy signatures:

```python
filter_host(host, terms, favorite=None)
search_reveal_keys(rows, query, terms, favorite=None)
```

Use the explicit Environment-aware resolver functions:

```python
filter_host_resolved(...)
search_reveal_keys_resolved(...)
```

Maintain one authoritative implementation of each operation.

Do not duplicate filtering logic.

Preserve legacy module attributes, annotations, defaults, imports, re-exports, patch targets and compatibility surfaces.

Do not modify API baselines to conceal a regression.

### Authorized implementation changes

Resolve the reproduced failures:

```text
TypeError: filter_host() got an unexpected keyword argument 'environment'
```

```text
NameError: name 'filter_host_resolved' is not defined
```

Follow the exact recovery scope in Section 6 of the reconciliation report.

Expected implementation and test files:

- `ophion/gtkui/controllers/tree.py`
- `ophion/gtkui/controllers/tree_controller.py`
- `tests/test_environments.py`
- `tests/test_gtkui_tree.py`
- `tests/test_environments_settings_ui.py`
- `docs/refactor/test-edits.md`

The newly approved development-state document may also be updated.

If additional files require modification, explain the necessity and request approval before expanding the scope.

### Existing tests

Mechanical migration of Environment-aware test calls to the resolver functions is approved.

Preserve every meaningful behavioural assertion.

Maintain explicit legacy-wrapper regression coverage.

Document every existing test modification and its rationale.

Do not weaken, remove, bypass or unjustifiably skip tests.

### Required behavioural acceptance

Verify:

- Canonical Environment names.
- Aliases.
- Quoted filter values.
- Embedded AND expressions.
- Unknown Environment values.
- Empty Environment assignments.
- Invalid and incomplete input.
- Existing filter keys.
- Favorites.
- Smart-group composition.
- Search and filtering composition.
- Actual filtered tree rebuild.
- Ancestor reveal behaviour.
- Expansion restoration after clearing filters.
- Selection preservation.
- Scroll preservation.
- Shared and read-only host behaviour.
- Active terminal session preservation.

Do not redesign the parser or sidebar.

Do not introduce unrelated UI changes.

## 4. Architecture and product preservation

All previously approved engineering and product preservation requirements remain mandatory.

In particular:

- Preserve the existing architecture and dependency boundaries.
- Preserve the Relay design system.
- Preserve established navigation and interaction patterns.
- Preserve both themes and both interface densities.
- Preserve existing accessibility behaviour.
- Preserve GTK thread ownership.
- Preserve active terminal sessions and scrollback.
- Preserve security and cryptographic contracts.
- Preserve persistence formats and both inventory backends.
- Preserve architectural ratchets.
- Preserve existing public and patchable interfaces.
- Do not introduce unnecessary dependencies or abstractions.
- Do not perform unrelated refactoring.

Package A is a narrowly scoped recovery operation, not a redesign.

## 5. Mandatory validation

Execute the targeted tests and validation commands specified in Section 6.3 of your final reconciliation report.

At minimum, validate:

- Environment filtering tests.
- GTK tree tests.
- Actual Environment Settings UI integration tests.
- API surface checks.
- Patch-target checks.
- Alias-shim checks.
- Architecture boundary checks.
- Architecture metrics.
- Full configured Ruff scope.
- Existing configured mypy scope.
- Git diff whitespace checks.
- Full required refactor gate with explicit snapshot validation.

Use the existing isolated runtime infrastructure.

Use synthetic data only.

Do not connect to real infrastructure.

Do not expose credentials or sensitive data.

Do not install additional dependencies without authorization.

Do not change static-analysis rules, CI, gate scripts, approved baselines, thresholds or allowlists during this package.

Inspect actual rendered output where required to validate the affected user interactions.

Investigate visual comparison failures rather than silently regenerating references.

The absence of the Environment grouping mockup does not block Package A, but remains an outstanding limitation for later visual acceptance.

## 6. Failure handling

If a mandatory validation fails:

- Investigate the failure within the approved scope.
- Correct in-scope implementation defects.
- Distinguish newly introduced failures from pre-existing defects.
- Preserve exact failure evidence.
- Report unrelated blockers.
- Do not weaken quality requirements.
- Do not silently expand the implementation scope.
- Do not declare Package A accepted while mandatory checks remain failed or unverified.

If a full gate cannot pass because of an out-of-scope defect, stop and report the exact blocker and recommended next action.

## 7. Decisions for future work packages

The following directions are accepted in principle but do not authorize implementation yet:

- Stable store identity and authoritative stale-state validation.
- Accurate partial-write outcomes.
- Detectable settings-save failures.
- Preservation of existing aliases without silent truncation.
- Preservation of untouched raw Environment metadata.
- Retention of the existing noneditable Gtk.ComboBox implementation where behavioural requirements are satisfied.
- Per-window Environment registries synchronized through existing application Settings ownership.
- Existing TaskRunner and dispatcher mechanisms.
- Narrow controller/dialog boundary correction.
- Mandatory configured Ruff and mypy checks after successful Package A recovery.
- Evidence-based performance measurement.
- Explicit visual and UX acceptance.

Prepare exact implementation decisions for these work packages when their authorization is requested.

Do not implement them now.

## 8. Git and change management

Preserve the current working tree and all previous work.

Do not reset, stash, restore, discard or overwrite existing changes.

Review the complete diff.

Do not stage, commit, push, release or rewrite history.

Commit authorization will be provided separately after reviewing the implementation and validation report.

## 9. Required completion report

After Packages P and A, provide:

1. Executive summary.
2. Persistent governance files created.
3. Source provenance and documentation consistency.
4. Exact implementation changes.
5. Root-cause resolution for both filtering failures.
6. Complete changed-file inventory.
7. Existing test modifications and rationale.
8. New regression tests.
9. Exact validation commands and tool versions.
10. Test counts, failures, skips and exit codes.
11. API and architecture ratchet results.
12. Ruff and mypy results.
13. Full refactor-gate results.
14. Visual and behavioural validation evidence.
15. Updated twenty-dimension quality acceptance matrix.
16. Remaining defects and risks.
17. Updated development-state checkpoint.
18. Recommended next work package.

Distinguish Package A acceptance from overall Environment feature acceptance.

Conclude with exactly one of:

- PACKAGE A ACCEPTED
- PACKAGE A BLOCKED
- PACKAGE A FAILED

Support the conclusion with evidence.

## 10. Execution boundary

You are explicitly authorized to create the approved persistent governance documents and implement the narrowly scoped Step 5 filtering recovery.

Begin execution now.

Do not stop after merely producing another implementation plan.

After completing the authorized work and its validation report, stop and wait for further approval.

Do not automatically proceed to another work package.

# Additional Mandatory Package V0 — UI/UX Baseline and Product Characterization

## Execution order amendment

The approved execution order is amended to:

1. Package P — Persistent Engineering Governance.
2. Package V0 — UI/UX Baseline and Product Characterization.
3. Package A — Step 5 Filtering Recovery.

Complete Package V0 before modifying implementation code.

All previous engineering, architecture, security, compatibility and product preservation requirements remain mandatory.

## 1. Objective

Establish a reliable, evidence-based visual and behavioural baseline of the existing Ophion application.

Understanding the Relay design system and inspecting source code are necessary but insufficient.

The baseline must characterize the actual rendered product and its established user interactions.

This package is not a redesign, implementation task or general engineering audit.

## 2. Existing evidence

Reuse the existing Phase 0 reports, visual captures and findings.

Investigate the previously reported limitations:

- Only seven of sixteen generated screenshots were inspected.
- No approved-reference visual comparison was completed.
- The existing Settings screenshot does not exercise the actual Environments page.
- The existing Host Dialog screenshot does not exercise the Environment assignment workflow.
- Keyboard interaction validation is incomplete.
- GDK assertions occurred during screenshot generation.
- The original Environment grouping mockup is unavailable.

Do not repeat already completed source-level audits unnecessarily.

## 3. UI component inventory

Identify existing reusable UI components, including:

- Source file and implementation symbol.
- Intended purpose.
- Existing usage examples.
- Relay tokens and semantic styles.
- Supported interaction states.
- Theme and density behaviour.
- Accessibility behaviour.
- Known limitations.

Prefer references to existing documentation rather than duplicating it.

## 4. Visual baseline

Use existing GTK test and snapshot infrastructure.

Use isolated synthetic application profiles.

Capture and inspect representative existing application screens in:

- Light / Compact.
- Light / Comfortable.
- Dark / Compact.
- Dark / Comfortable.

Evaluate representative normal, narrow and wide window sizes.

Include the actual minimum supported sidebar width.

Use risk-based scenario selection rather than generating unnecessary combinations.

Inspect all screenshots produced as acceptance evidence.

Record screenshots that were not inspected as UNVERIFIED.

## 5. Actual application workflows

Where supported by the current implementation, exercise real application workflows rather than isolated widget construction alone.

Prioritize:

- Application startup and main window.
- Inventory tree and folders.
- Search, filtering and clearing.
- Selection and expansion restoration.
- Host details.
- Host creation and editing.
- Host Tags & Notes.
- Actual Settings → Environments page.
- Environment creation, editing and assignment.
- Bulk and folder actions.
- Existing import/export interfaces.
- Active terminal sessions.
- Tab switching and focus.
- Runtime theme and density changes.
- Dialog Apply, Cancel and confirmation behaviour.

Use synthetic data and simulated sessions.

Do not connect to real infrastructure.

Do not modify actual user profiles.

Do not claim unavailable or unimplemented workflows were validated.

## 6. UI state coverage

Evaluate applicable states:

- Normal.
- Empty.
- Loading.
- Error.
- Disabled.
- Selected.
- Hover.
- Focus.
- Cancellation.
- Permission restrictions.
- Partial failure.
- Recovery.

Include long labels, Unicode, translated strings and narrow layouts where relevant.

## 7. UX evaluation

Evaluate representative workflows against:

- Information architecture.
- Visual hierarchy.
- Discoverability.
- Cognitive load.
- Interaction consistency.
- Predictability.
- Error prevention.
- User control.
- Feedback.
- Error recovery.
- Professional workflow efficiency.
- Existing user expectations.

Do not treat visual similarity as sufficient UX acceptance.

Distinguish expert heuristic evaluation from actual usability testing with representative users.

Do not claim user research or usability testing that was not performed.

## 8. Accessibility

Evaluate applicable:

- Keyboard navigation.
- Tab order.
- Visible focus.
- Focus restoration.
- Mnemonics and shortcuts.
- Accessible names and roles.
- Dialog keyboard behaviour.
- Text contrast.
- Non-colour semantic indicators.
- Text clipping and readability.

Report screen-reader and assistive-technology limitations explicitly.

## 9. Runtime behaviour

Investigate the reported GDK assertions.

Evaluate existing behaviour related to:

- Window lifecycle.
- Dialog lifecycle.
- Runtime resizing.
- Theme changes.
- Density changes.
- Selection preservation.
- Scroll preservation.
- Active session preservation.
- Terminal geometry.
- Scrollback preservation.
- Responsiveness.

Do not fix discovered implementation defects during Package V0.

Record confirmed defects separately from unverified risks.

## 10. Visual regression baseline

Identify existing approved visual references and comparison mechanisms.

Distinguish:

- Approved historical references.
- Newly captured characterization screenshots.
- Existing known visual defects.
- Intended feature changes.
- Unintended regressions.

Newly captured screenshots are not automatically approved reference baselines.

Do not overwrite or regenerate existing approved references.

Where the existing comparison mechanism cannot represent intentional feature differences, document the limitation and propose a narrowly scoped acceptance process.

## 11. Required deliverables

Create the following baseline report:

`docs/ui-ux-baseline.md`

Include:

1. Scope and validation methodology.
2. Existing Relay design system references.
3. Reusable component inventory.
4. Representative workflow inventory.
5. Existing interaction invariants.
6. Visual coverage matrix.
7. Behavioural coverage matrix.
8. Accessibility findings.
9. Screenshot manifest and inspection status.
10. Visual comparison results.
11. Existing UI/UX defects.
12. Runtime warnings and limitations.
13. Known versus unverified behaviour.
14. UI/UX regression risks for Package A.
15. Required validation for subsequent packages.
16. Remaining acceptance criteria.

Preserve screenshot evidence in an explicitly identified artifact location.

Do not automatically commit generated screenshots or large binary artifacts to the repository.

Update `docs/development-state.md` with the baseline checkpoint and outstanding limitations.

## 12. Acceptance statuses

Use:

- PASS
- FAIL
- UNVERIFIED
- BLOCKED
- NOT APPLICABLE, with justification

Provide evidence for every PASS.

Distinguish characterization completeness from product correctness.

An existing defect may be successfully characterized without being accepted as correct behaviour.

## 13. Scope restrictions

During Package V0:

- Do not modify application implementation.
- Do not redesign the UI.
- Do not fix unrelated defects.
- Do not modify existing tests or quality gates.
- Do not change approved visual references.
- Do not introduce dependencies.
- Do not change architecture or design tokens.
- Do not commit or push changes.

If additional test or snapshot infrastructure is necessary, propose the smallest required change and request approval.

## 14. Completion boundary

Conclude with exactly one of:

- V0 BASELINE READY
- V0 BASELINE READY WITH LIMITATIONS
- V0 BASELINE BLOCKED

Explain the evidence and limitations.

If the baseline is ready, proceed to Package A only when the remaining limitations do not prevent meaningful validation of the affected filtering and sidebar interactions.

Otherwise, stop and request approval.

Do not interpret Package V0 as authorization to redesign or improve existing UI/UX.

The objective is to preserve the established Ophion product identity while creating reliable evidence against which future changes can be evaluated.
<!-- END APPROVED AMENDMENT 2026-12-03 -->


## Owner mission amendment — Inventory Destination Picker, 2026-12-11

The owner authorizes replacement of the flat group chooser with a reusable native
hierarchical destination picker, scoped Add Host destination integration, staged
folder creation, backend identity/persistence checks, focused nonvisual regressions,
documentation and coherent local commits. Existing backend, security, public API,
Relay and data-integrity contracts remain binding. No remote push is authorized.

For this mission only, visual and interactive UI testing is explicitly deferred to
the owner. Do not run GUI/mapped/manual UI tests, screenshots, geometry campaigns,
visual snapshots, reference recovery or the complete local gate. Mandatory static
analysis, syntax, focused pure tests and API/architecture/Git verification remain
required. Existing tests, CI, immutable approved artifacts, comparison thresholds
and reference governance are not weakened. No replacement reference is activated.
See [development state](../development-state.md) and the
[shared configuration standard](../settings-design-system.md#inventory-destination-selection).
This amendment does not reopen unrelated redesigns or broader Environment steps.

## Owner mission amendment — Eight management and operations tools, 2026-12-11

The owner authorizes one integrated modernization of Credentials, Known Hosts,
SSH Keys, Tunnels, Run Command on Hosts, Install SSH Key on Hosts, Move Host and
Export as Ophion File, including directly associated dialogs and shared native
presentation. Reuse the implemented Settings, Relay and destination-picker
contracts. Preserve domain engines, security, data formats, stable identities,
checked persistence and lifecycle ownership. Bounded directly related corrections,
focused nonvisual regressions, documentation and coherent local commits are
authorized. This replaces the unsubmitted five-tool proposal. No remote push.

For this mission only, visual and interactive UI testing is deferred to the owner:
no GUI/manual/mapped tests, application walkthroughs, screenshots, geometry
campaigns, visual comparisons/candidates/reference recovery or complete local gate.
Mandatory Ruff/mypy, syntax, focused synthetic nonvisual tests, API/architecture,
compatibility and Git checks remain required. Existing tests, CI, security and
immutable-reference rules remain unchanged. All eight tools and their associated
dialogs need consolidated owner inspection and subsequent reference maintenance;
local implementation completion is not visual acceptance or full merge readiness.
See the [management standard](../management-design-system.md) and current
[development state](../development-state.md).


## Owner mission amendment — UI architecture recovery, 2026-12-12

The owner authorizes source-driven reconciliation of UI-001–UI-030 and bounded
presentation-contract recovery across configuration, management, operations,
selection and the application shell. Preserve completed corrective work and domain
services. All implementation/tests/docs/local commits belong on the dedicated
`refactor/ui-architecture-recovery` branch, created from the verified current
`feature/environments` checkpoint. No history rewrite, merge, remote push or PR is
authorized. Keep the source branch unchanged for owner comparison.

Essential nonvisual checks are authorized. The optional mission-specific mapped
GTK geometry authorization was not supplied: runtime geometry remains UNVERIFIED,
and no GUI tests, screenshots, full gate or visual-reference regeneration run for
this milestone. This does not weaken normal CI, approved reference integrity or
owner acceptance requirements. Record source classifications separately from runtime
evidence in the [UI/UX baseline](../ui-ux-baseline.md) and exact delivery state in
[development state](../development-state.md). No speculative redesign, new runtime
dependency, security/persistence change or new universal window framework.


## Owner mission amendment — Final UI acceptance and validation, 2026-12-12

The owner reports all34 visual/interactive checklist items PASS and “No issues found”
for recovery branch `refactor/ui-architecture-recovery`, reviewed source
`3d26e2b4112e23c535c55ae3625959ffbca5186c`, tree
`986ce7a7016a1c174ac1364c026479a359b81b6c`. Record scoped acceptance separately from
structural-risk verification, accessibility certification and release readiness.

Complete applicable engineering validation is now authorized, including locked
static analysis, full regressions, existing GTK tests, synthetic mapped geometry,
security/persistence/cross-version checks, smoke and benchmarks. Candidate rendering
and additive coverage within existing snapshot architecture are authorized; activation
is not. Retain immutable approved references, scenarios, thresholds, masks, comparator
and CI. No real owner secrets/infrastructure, dependency installation or broad redesign.
Correct only confirmed related defects; material visual changes need focused renewed
owner acceptance. All local changes/commits stay on the recovery branch. No push,
merge, PR, history rewrite or modification of the source development branch.


## Owner mission amendment — Engineering stabilization, 2026-12-12

The owner authorizes recovery of the 72 failed and 3 blocked nodes after final UI
validation, on the existing recovery branch starting at `f204073`. Legacy tests may
be adapted to explicitly approved Activity Rail, hierarchical Destination, Quick
Connect, plain-tooltip and mounted secondary-session contracts, preserving equivalent
or stronger meaningful behavior/security coverage and recording negative controls.
No test deletion, arbitrary skips/xfails, assertion weakening or baseline relaxation.

Confirmed Run Command/Keys/Forward geometry, transport, lifecycle and deterministic
capture defects are in scope. Performance attribution must compare historical,
pre-recovery, reviewed, starting and corrected sources with existing methodology
and thresholds, without concurrent heavyweight validation. Full regression/security/
geometry/architecture/API/smoke and reproducibility checks are authorized. Preserve
immutable references and the older 182-image candidate as historical evidence; no
new full candidate while blockers remain, no activation, push, merge or history
rewrite. Development-only tool additions still require applicable approval. Existing
34-item owner acceptance is scoped; material subsequent UI corrections require
focused reacceptance. Genuine unresolved contract conflicts require an owner decision.


## Owner mission amendment — Targeted engineering closure, 2026-12-13

The owner authorizes bounded closure from `6b37c20` on the existing recovery branch:
native RDP request40/BadWindow lifecycle diagnosis and correction, remaining native
tree diagnostics, measured shared-root performance recovery, a tree-crop contract
migration derived from approved Activity Rail/Sidebar geometry, and isolated
reproducible ShellCheck provisioning for development validation. No privileged host
changes or runtime dependency are authorized. Preserve all successful stabilization
work, original assertions and thresholds, complete scenario coverage, stable identity,
security and lifecycle behavior. Performance runs must not overlap heavyweight tests.

A historical target shown incompatible with an approved capability still requires
a separate owner contract decision; do not relax it. Full integrated validation
is authorized. Existing immutable references and historical candidates remain intact;
no new complete candidate during unresolved engineering work, no activation, push,
merge or history rewrite. Owner acceptance remains scoped to3d26e2b; eight later
surfaces and any further material interaction changes require scoped reacceptance.


## Approved focused Sidebar resize amendment — 2026-12-13

The owner authorizes focused recovery of main Sidebar pointer detection and smooth
dragging on `refactor/ui-architecture-recovery` from verified c5e3e938. Preserve
accepted Sidebar/Activity Rail geometry, native GTK ownership, Header architecture,
checked single-width persistence and all prior stabilization. Native pointer and
geometry checks, focused regressions, locked static/API/architecture checks and a
local commit are authorized. Do not run another full 27-minute gate, generate
screenshots/reference packages, reopen performance/RDP investigations, change
thresholds, push or merge. Physical/visual interaction acceptance remains with the
owner. This narrower amendment leaves previous unresolved mission evidence intact.


## Owner amendment — secure SSH password-change feasibility, 2026-12-13

Owner authorizes secure expiration detection and explicit-consent synchronization
on the existing recovery branch, while explicitly forbidding terminal keylogging,
untrusted-output success inference, consent-free writes, a replacement auth engine
or new dependencies. If trusted conversation/completion cannot be established,
report the precise blocker and a bounded secure alternative. Focused synthetic
authentication/security/GTK checks and coherent local commits are authorized;
no full gate, reference generation/activation, push or merge. Preserve Sidebar
corrections and earlier acceptance boundaries. This supersedes the prior focused
Sidebar scope for this mission; it does not authorize broader performance/RDP work.


## Owner corrective amendment — forced SSH change manual fallback, 2026-12-13

The owner reports that the preceding implementation does not support Debian's
post-authentication forced PAM/password-change conversation and immediate logout.
The corrective mission explicitly authorizes an application-owned secure manual
re-entry fallback if trusted remote completion and transparent acquisition cannot
be established. This authorizes the bounded password-only, stable-ID guarded
replacement and future-authentication cache refresh needed for that fallback;
it does not authorize terminal-input capture, spoofable-output approval, remote
password changes/probing, a replacement auth engine, new runtime dependencies,
reference changes or unrelated work. Preserve default-deny per-operation consent,
conflict/deletion/provider checks, encrypted storage, lifecycle cleanup and exact
original session/generation/account identity. Real VTE/PTY synthetic integration,
focused auth/storage/security/session/GTK tests and a local commit are authorized.
No full application gate, push or merge. Document the manual workflow explicitly;
passing its simulation is not real OpenSSH/PAM end-to-end or owner acceptance.


## Owner amendment — focused connection-failure recovery, 2026-12-13

The owner authorizes correction of timeout cleanup invoking active-session close
protection, inconsistent Connecting/failed presentation and duplicate notifications.
Use existing session/connector state and native resource ownership; retain failed
tabs, live split/other-session protection, exact attempt generations and strict
trust/authentication policy. A reusable Relay connection-error dialog may expose
sanitized actual metadata, safe Dismiss, explicit Retry and protected Close; bulk
failures must not create a dialog storm. No automatic retry or weakened host-key
verification. Focused synthetic production-boundary, GTK, auth/security, API and
architecture checks and a local commit are authorized. Do not run the full gate,
generate reference artifacts, reopen unrelated performance/RDP work, add runtime
dependencies, push or merge. Preserve the previous manual password-change fallback,
Sidebar work and unresolved security-baseline/owner-acceptance boundaries.

## Owner amendment — Hybrid Inventory Search, 2026-12-17

The owner authorizes ranked, flat host results for a nonblank Inventory search,
an optional hierarchical result view, exact and field-qualified matching, and
identity-based Reveal in Inventory with session-local return. Both presentations
use the existing scoped Inventory and existing host actions. Preserve independent
rail state, saved filters, ordinary browsing geometry, session identity, operational
target checks, both backends and credential boundaries. Macros retain their own
search. This amendment adds no backend, persistence format or runtime dependency.
