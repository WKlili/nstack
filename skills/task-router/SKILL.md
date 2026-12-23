---
name: task-router
description: Routes tasks across T0-T6 tiers and L0-L3 impact scopes, maps abstract model tiers, enforces fast-lane vs task-framing/spec gating, orchestrates Builder/Tester/Reviewer roles, and maintains context hygiene. 当收到开发、调研、重构、性能或故障任务，需要分级路由、判定影响范围、安排角色与验证闭环时触发。
---

# Protocol: task-router

<SUBAGENT-STOP>
If you were dispatched as a scoped subagent or worker (for example `Builder`, `issue-tester`, or `issue-reviewer`) with an explicit brief, do **not** re-run `task-router` to re-classify or re-dispatch your own task. Execute only your assigned brief and return to the coordinator.
</SUBAGENT-STOP>

> Always reply to the user in the user's language.

## 1. Task Tiers & Abstract Model Tiers (`T0-T6`)

Read `model_tiers` (`low` / `medium` / `high`; `"auto"` inherits host session defaults) from `.agents/project.yaml`. Never hardcode vendor model names; never auto-escalate above `high`.

| Tier | Category | Model Tier | Scope |
| :--- | :--- | :---: | :--- |
| **T0** | Mechanical / chore | `low` | Zero-decision work: status checks, log reads, doc/Issue archival, formatting, exact-path commits, copy tweaks |
| **T1** | Research & analysis | `high` | Technical discovery, option comparison (`docs/proposals/TEMPLATE.md`), root-cause analysis; separate facts / inferences / unknowns |
| **T2** | Routine dev | `medium` | Standard bug fixes and small-to-medium features (drop to `low` for trivial well-bounded single-point edits) |
| **T3** | Core / high-risk | `high` | Core business logic, money/security/auth, DB schema, critical external protocols/APIs |
| **T4** | Performance / experiment | `high` | Baseline capture, bottleneck isolation, like-for-like benchmarks (use isolated worktree when needed) |
| **T5** | Architecture / refactor | `high` | Lock external contracts first, replace incrementally, verify all callers (mechanical renames are `T0`/`T2`) |
| **T6** | Production incident / hotfix | `high` | Diagnose, mitigate, fix, and prepare rollback; use 0-token local scripts for polling/waiting, never idle LLM loops |

## 2. Entry Routing (Fast Lane vs Full Pipeline)

- `T0` or tiny local edits with completely unambiguous target, file path, and acceptance → **Fast lane**: skip `task-framing` and `spec`, implement directly.
- `T1`, `T3-T6`, or any ambiguous, cross-domain, unfamiliar-tech, or non-obvious `T2` → **Require `task-framing` first** (Capability Brief, precision terminology reframing, and 3-line confirmation).
- Ambiguous behavior changes, cross-module contracts, or long-lived interfaces → run `spec` after `task-framing` confirmation.

## 3. Code Impact Scope (`L0-L3`, Fail-Closed)

Choose the smallest scope that covers the actual change, affected callers and project requirements. Apply the highest matching level. Preparing a merge or release alone does not raise the level. Preserve stricter project gates and any explicitly requested full run.

| Level | Criteria | Required Verification |
| :--- | :--- | :--- |
| **L0** | Allowlist: pure docs, formatting, or non-code metadata (zero code/config logic change) | Static checks only: `check_hygiene.py` / format / links (skip `issue-tester`) |
| **L1** | Contained in one module; no external contract, shared state, or shared config change | Local unit tests + affected lint/typecheck + changed-path test |
| **L2** | Touches shared functions, styles, config/env vars, interfaces, or cross-module state | Direct/indirect callers + integration tests + relevant E2E paths |
| **L3** | Unclear blast radius, large or multi-subsystem change, or changes to DB schema, auth, security, billing, build/dependencies, shared types or core state machines | Full verification (`commands.check` + key E2E + mandatory `issue-reviewer`) |

**Iron rule**: `Builder` may never unilaterally declare `L0` to skip tests; `issue-tester` audits scope independently and may escalate `L1`/`L2` directly to `L3`.

### Verification plan and evidence

- The coordinator records the scope, affected paths, required checks and one owner per expensive run. Before an expensive check or rerun, state the remaining risk, why existing evidence falls short, and the time and resource budget. Share work in progress across roles to avoid duplicate runs.
- Builder starts with focused checks. Reproduce defects before fixing them, then rerun the reproduction and exercise affected callers. Reserve full verification for the stable candidate unless diagnosing the failure requires it earlier.
- Reuse a successful command result only with a traceable record of the tested commit, identical clean source tree, covered scope, exact command and arguments, matching configuration, dependencies, fixtures and environment, and accessible results. Respect project freshness and rerun requirements. Failed, incomplete, flaky or unverifiable runs cannot satisfy this rule.
- On a new commit or base, reassess the resulting diff and tree. Invalidate mismatched evidence, including commit-sensitive checks on changed revisions, and fill gaps at the required level. Each required independent role must issue its own verdict for the current candidate, even when command evidence transfers.
- Report progress and remaining risks every 30 minutes during active work. After 60 minutes without convergence or three consecutive blocked repair rounds, stop automatic retries and escalate the evidence, blockers and options to the decision maker. Keep unmet gates open.

## 4. Three-Role Trigger Matrix

| Condition | Builder | `issue-tester` (Fresh-context dynamic) | `issue-reviewer` (Fresh-context read-only) | `release` |
| :--- | :---: | :---: | :---: | :---: |
| **L0** | Optional | Skip (static only) | Skip unless risky or `T3-T6` | As needed |
| **T1** | No code edits | Prefer read-only research subagent | Skip | Skip |
| **T0** or **T2** (`L1`/`L2`) | Implement | **Required** | Optional unless risky | Required |
| **T3-T6** (`L1`/`L2`) or **L3** | Implement | **Required** | **Required** | Required |

## 5. Context Hygiene

- Never stack research, spec, implementation, testing, and review in one unbounded thread.
- After research → compress into short factual conclusions and decisions; discard verbose exploration.
- After implementation → write a 5–10 line factual `Builder Handoff Summary`, then **clear context and launch fresh-context instances** for the roles required by the matrix.

## 6. Reuse, Anti-Over-Engineering & Lesson Crystallization

- **Reuse before building**: reuse existing modules → evaluate mature open source → bounded custom code.
- **Clean up on replacement**: delete dead code, orphaned configs, and obsolete tests when replacing an old path; leave no throwaway compatibility shims.
- **Minimal scope**: file unrelated defects as separate Issues; never bundle them into the current diff.
- **Crystallization priority**: deterministic regression test → `scripts/check_hygiene.py` / linter rule → 0-token local probe script → concise ADR; never pile reminders into prompts or run idle LLM polling.
