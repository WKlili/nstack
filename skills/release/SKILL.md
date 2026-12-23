---
name: release
description: Enforces read-only vs authorized boundaries, exact-path git staging, pre-release Tester/Reviewer gates, rollback readiness, smoke verification, and compounding close-out checks. 当准备提交代码、发版切版、核对发布门禁、准备回滚预案或收尾沉淀知识与确定性规则时触发。
---

# Protocol: release

> Always reply to the user and write delivery summaries in the user's language.

## 1. Authorization Boundaries

- **Read-only checks** (allowed anytime): `git status`, `git diff`, auditing Tester/Reviewer verdicts, checking gate status.
- **Authorized mutations** (**strictly forbidden without explicit user approval**): `git push`, tagging releases, merging PRs, deploying, starting/stopping live services.

## 2. Exact-Path Staging & Commits

1. Inspect branch, working tree, and local git identity: `git branch --show-current`, `git status --short`.
2. **Mandatory exact-path staging**: `git add <exact-path-1> <exact-path-2> ...`; **never** run `git add -A` or `git add .`.
3. Before committing, inspect `git diff --cached --stat` to confirm zero debug leftovers, zero secrets, and zero personal local absolute paths.

## 3. Pre-Release Gate Checklist

Identify the exact base, candidate commit and resulting tree. Reassess the combined diff against the [impact levels and evidence rules](../task-router/SKILL.md#3-code-impact-scope-l0-l3-fail-closed). Keep the impact level when only the release stage changes. Honor all project gates and required human approvals.

Audit the evidence matrix before scheduling work. Reuse qualifying command results, require current candidate verdicts and assign only outstanding checks. Explain the gap and budget before any expensive run or repeat. If the base, head, resulting tree or execution conditions change, reassess before proceeding. Keep release blocked on missing, failed or disputed requirements.

| Gate | Pass Requirement |
| :--- | :--- |
| **Independent Tester** | Non-`L0` changes have fresh-context `issue-tester` `PASS` and an evidence matrix for this candidate |
| **Independent Reviewer** | `T3-T6`, `L3`, and high-risk changes have fresh-context `issue-reviewer` `PASS` for this candidate with zero unresolved `BLOCK` |
| **Deterministic checks** | Required project commands in `.agents/project.yaml` pass for the assessed scope. Require static checks for `L0`, affected paths for `L1`, caller integration and relevant E2E for `L2`, and full `commands.check` plus key E2E for `L3`. |
| **Migration & backup** | DB/persistence changes verified for compatibility with read-only pre-release backup completed |
| **Rollback readiness** | Previous stable version (commit / tag / image / binary) and exact rollback commands recorded |

**Data rollback warning**: once a new release has produced external side effects or new business writes, **never** overwrite live storage with an old snapshot — prefer code rollback plus forward compensation/repair scripts.

## 4. Post-Release Smoke, Delivery Report & Compounding Check

Only after authorized release execution:
1. Run minimal read-only smoke checks immediately (health endpoint, core path probe, error log watch).
2. On crash, error spike, or broken core contract → roll back immediately per plan and alert.

Delivery report — 4 required facts (in the user's language):
1. **Visible changes**: externally visible behavior changes and commit/version reference.
2. **Actual verification**: commands actually executed, Tester/Reviewer verdicts, and key evidence (never fabricated).
3. **Uncovered risks**: boundaries or environments not covered here and follow-up watch items.
4. **Rollback point**: exact version identifier and restore command.

**10-second compounding close-out check**: before closing the task, ask once:
1. Did this task uncover an external library/protocol/toolchain gotcha worth saving (<= 4 KB) in `.agents/knowledge/`?
2. Did it expose a repeatable bug or pitfall worth crystallizing into a deterministic regression test, `scripts/check_hygiene.py` rule, or 0-token local probe script?
If neither applies, skip immediately — never force low-value entries.
