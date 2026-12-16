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

Rule: **when unsure about blast radius, escalate one level.**

| Level | Criteria | Required Verification |
| :--- | :--- | :--- |
| **L0** | Allowlist: pure docs, formatting, or non-code metadata (zero code/config logic change) | Static checks only: `check_hygiene.py` / format / links (skip `issue-tester`) |
| **L1** | Contained in one module; no external contract, shared state, or shared config change | Local unit tests + affected lint/typecheck + changed-path test |
| **L2** | Touches shared functions, styles, config/env vars, interfaces, or cross-module state | Direct/indirect callers + integration tests + relevant E2E paths |
| **L3** | Forced escalation if **any** holds: unclear blast radius; large or multi-subsystem diff; touches DB schema, auth, build/dependencies, shared types, or core state machines; pre-release/merge | Full verification (`commands.check` + key E2E + mandatory `issue-reviewer`) |

**Iron rule**: `Builder` may never unilaterally declare `L0` to skip tests; `issue-tester` audits scope independently and may escalate `L1`/`L2` directly to `L3`.

## 4. Three-Role Trigger Matrix

| Condition | Builder | `issue-tester` (Fresh-context dynamic) | `issue-reviewer` (Fresh-context read-only) | `release` |
| :--- | :---: | :---: | :---: | :---: |
| **T0** / **L0** | Optional | Skip (static only) | Skip | As needed |
| **T1** | No code edits | Prefer read-only research subagent | Skip | Skip |
| **T2** (`L1`/`L2`) | Implement | **Required** | Optional unless risky | Required |
| **T3-T6** or **L3** | Implement | **Required** | **Required** | Required |

## 5. Context Hygiene

- Never stack research, spec, implementation, testing, and review in one unbounded thread.
- After research → compress into short factual conclusions and decisions; discard verbose exploration.
- After implementation → write a 5–10 line factual `Builder Handoff Summary`, then **clear context and launch fresh-context instances** for `issue-tester` and `issue-reviewer`.

## 6. Reuse, Anti-Over-Engineering & Lesson Crystallization

- **Reuse before building**: reuse existing modules → evaluate mature open source → bounded custom code.
- **Clean up on replacement**: delete dead code, orphaned configs, and obsolete tests when replacing an old path; leave no throwaway compatibility shims.
- **Minimal scope**: file unrelated defects as separate Issues; never bundle them into the current diff.
- **Crystallization priority**: deterministic regression test → `scripts/check_hygiene.py` / linter rule → 0-token local probe script → concise ADR; never pile reminders into prompts or run idle LLM polling.
