---
name: spec
description: Writes concise incremental specifications (Goal, Changes, testable WHEN/THEN Acceptance) and manages single-source Issue lifecycles. 当任务涉及有歧义的行为变更、跨模块契约或长期接口，需要沉淀轻量规格或归档 Issue 时触发。
---

# Protocol: spec

> Always reply to the user and write human-facing spec prose in the user's language.

## Trigger & Exemption

- **Trigger**: ambiguous behavior changes, new features, cross-module coordination, or long-lived API/schema/config contract changes.
- **Exempt**: unambiguous small edits, typos, formatting, pure test additions, and `T0` chores.

## Three-Section Structure (Fits in One Screen)

```markdown
## Goal
- Problem solved, scope boundary, and non-goals (1–3 sentences).

## Changes
- ADDED: <new behavior, interface, config, or capability>
- MODIFIED: <exact behavioral delta and compatibility constraints>
- REMOVED: <deleted legacy logic, obsolete config, or retired contract>

## Acceptance
- Happy path: WHEN <precondition and action> THEN <externally observable outcome>
- Boundary / failure counter-example: WHEN <invalid input, timeout, or upstream failure> THEN <expected error code, fallback, or guard>
- Auth / compatibility counter-example: WHEN <unauthorized call or legacy input format> THEN <expected rejection or compatibility behavior>
```

## Single Source of Truth & Issue Archival

- **Single source of truth**: link or update the existing Issue (`docs/issues/active/` or external tracker); never duplicate requirements across multiple documents.
- **Lifecycle** (when using `docs/issues/`):
  - Active: `docs/issues/active/<number>-<short-title>.md`.
  - Done: move to `docs/issues/archived/` and append 2–3 lines with final outcome and commit/PR reference.
  - Pure doc archival is `T0` / `L0`: run `python3 scripts/check_hygiene.py` only; skip full build/test suites.

## Output Self-Check

1. Every `WHEN` / `THEN` describes externally observable behavior — never bind to private function names.
2. Include at least 1 failure, permission, or compatibility counter-example ready for `issue-tester` to turn into tests.
3. Explicitly separate `ADDED` / `MODIFIED` / `REMOVED` without mixing in step-by-step coding instructions.
