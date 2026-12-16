# {{PROJECT_NAME}}

> {{PROJECT_DESCRIPTION}}

Repository-level AI execution protocol. Structured settings live in [.agents/project.yaml](.agents/project.yaml). Always respond to the user in the user's language.

## Entrypoints & 7 Runtime Skills

- **Config**: [.agents/project.yaml](.agents/project.yaml) (`model_tiers`, `tester.mode`, `commands`, `hygiene`).
- **On-Demand Knowledge**: [.agents/knowledge/README.md](.agents/knowledge/README.md) (not auto-loaded; checked on demand in `task-framing`).
- **Docs**: [docs/README.md](docs/README.md), [docs/adr/README.md](docs/adr/README.md), [docs/proposals/TEMPLATE.md](docs/proposals/TEMPLATE.md).
- **Runtime Skills** (under `.agents/skills/<name>/SKILL.md`, loaded on demand):
  1. `task-router`: `T0-T6` tiering, `L0-L3` impact scope, role triggers, and context hygiene.
  2. `task-framing`: first-hand code + knowledge cache / lazy refresh → Capability Brief + precision reframing + 3-line confirmation.
  3. `spec`: concise incremental spec (Goal / `ADDED-MODIFIED-REMOVED` / `WHEN-THEN`) and Issue archival.
  4. `issue-tester`: fresh-context independent dynamic testing, scope audit, and 4-section evidence report.
  5. `issue-reviewer`: fresh-context strictly read-only static review, anti-over-engineering, and comment/suppression audit.
  6. `create-verify-skill`: interview the codebase first, then author and end-to-end self-verify `.agents/skills/verify-<app>/SKILL.md`.
  7. `release`: authorization boundaries, exact-path staging, pre-release gates, rollback plan, and compounding rule crystallization.

## Task Tiers (`T0-T6`) & Impact Scope (`L0-L3`)

| Tier | Category | Model Tier | Entry | `issue-tester` | `issue-reviewer` |
| :--- | :--- | :---: | :--- | :---: | :---: |
| **T0** | Mechanical / chore | `low` | Fast lane | Skip (static only) | Skip |
| **T1** | Research & analysis | `high` | `task-framing` | Read-only research | Skip |
| **T2** | Routine dev | `medium` (`low` if trivial) | `task-framing` if ambiguous/cross-domain | **Required** | Optional unless risky |
| **T3** | Core / high-risk | `high` | `task-framing` + `spec` | **Required** | **Required** |
| **T4** | Performance / experiment | `high` | `task-framing` | **Required** (like-for-like benchmark) | **Required** |
| **T5** | Architecture / refactor | `high` | `task-framing` + `spec` | **Required** | **Required** |
| **T6** | Production incident / hotfix | `high` | Mitigate + `task-framing` | **Required** | **Required** |

- Read abstract model tiers (`low`/`medium`/`high`) from `.agents/project.yaml`; never auto-escalate above `high`.
- **Impact Scope `L0-L3` (fail-closed — escalate one level when unsure)**:
  - `L0`: allowlist only — pure docs, formatting, or non-code metadata → static checks only (`Builder` may never unilaterally declare `L0` to skip tests).
  - `L1`: contained inside a single module with no external contract change → local unit tests + affected lint/typecheck + changed-path test.
  - `L2`: touches shared functions, styles, config, interfaces, or shared state → callers + integration tests + relevant E2E.
  - `L3`: unclear blast radius, large change, touches DB schema/auth/build deps/shared types/core state machines, or pre-release → full verification + mandatory `issue-reviewer`; `issue-tester` may escalate directly to `L3`.

## Separation of Duties & Context Hygiene

- **Context hygiene**: never pile research, spec, implementation, testing, and review into one long thread; compress research into short conclusions and start fresh contexts for testing and review.
- **Fresh-context `issue-tester`**: pass only the 4 minimal inputs (acceptance criteria, file list & diff, 5–10 line Builder summary, test environment & commands); state 1–2 critical safety facts first, then prove them by running code; compile-only and retry-pass are not valid evidence.
- **Fresh-context read-only `issue-reviewer`**: required for `T3-T6` / `L3`; diff-first static audit for defects, security, contracts, term-driven over-engineering, and forbidden comments/suppressions; `BLOCK` only on real defects, risks, or guardrail violations.
- **Verify feedback before accepting**: when `Builder` receives test or review pushback, never comply blindly — verify against code and requirements first; if a finding is a false positive, rebut with reproducible evidence and hand back to the coordinator.

## Code & Comment Hard Gates

- **Default zero-comment policy with minimal exceptions** (`.agents/project.yaml` `hygiene.comment_policy`, enforced by `scripts/check_hygiene.py`):
  - Allowed only: line-1 `#!` shebang, `SPDX-License-Identifier:`, tool directives (`prettier-ignore`, `rustfmt::skip`, `/// <reference`, `@jsxImportSource`, Python encoding header), and single-line third-party constraint comments containing a non-empty reason + `http(s)://` URL.
  - Forbidden: narrative comments, divider lines, commented-out dead code, `TODO`/`FIXME`, and unlinked explanations.
  - **Always forbidden error suppressions**: `eslint-disable`, `@ts-ignore`, `@ts-expect-error`, `@ts-nocheck`, `# noqa`, `# type: ignore`, `//nolint`, `#[allow(`.
- **Reuse & cleanup**: reuse existing code → check mature open source → bounded custom code; delete dead code and stale tests when replacing logic; leave no throwaway compatibility layers.
- **Crystallize lessons**: deterministic regression test → `scripts/check_hygiene.py` / linter rule → 0-token local probe script → concise ADR; never use idle LLM polling.

## High-Risk Operations & Authorization Red Lines

- **Exact-path staging**: always `git add <exact-paths>`; never `git add -A` or `git add .`.
- **Require explicit double confirmation**: `git push --force`, `git reset --hard`, destructive DB/volume drops, overwriting production configs, starting/stopping live services.
- **Forbidden without explicit authorization**: `git push`, tagging releases, merging PRs, or deploying to production.
- **Zero secret leaks**: never write real keys, tokens, or sensitive local paths into code, tests, docs, or commits.

## Stack & Verification Commands

- **Toolchain & commands**: populated by AI after init from real repository manifests/configs (source of truth: `commands` in [.agents/project.yaml](.agents/project.yaml)).
- **Hygiene check**: `python3 scripts/check_hygiene.py`

## Project-Specific Context (Fill After Init)

- **Core modules & entrypoints**: TBD (3–5 lines summarizing directory responsibilities).
- **External dependencies & test fixtures**: TBD (ports, test isolation, mock boundaries).
- **Safety no-touch zones**: TBD (live environments and destructive operations never to run automatically).
