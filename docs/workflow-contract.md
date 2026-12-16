**English** | [简体中文](workflow-contract.zh-CN.md)

# Workflow & Three-Role Contract

Quick reference for the `nstack` 7-step pipeline, three-role boundaries, `L0-L3` impact escalation rules, and feedback verification loop.

## 1. Seven-Step Main Pipeline

1. **`task-router`**: classifies `T0-T6` tier and initial `L0-L3` impact scope, routing to the fast lane (`T0` or trivial unambiguous edits) or the full pipeline.
2. **`task-framing`**: reads first-hand code and toolchain configs → checks `.agents/knowledge/` cache (dual-trigger version + TTL check; lazy-refreshes via Context7/versioned docs tool or official docs on miss/stale, then writes back) → synthesizes an in-memory 6-field Capability Brief → reframes with 3–10 precision terms (deep, not bloated) → outputs a 3-line plain-language confirmation and **waits for human approval**; injects the Capability Brief and engineering brief into the opening section of any Builder dispatch.
3. **`spec`** (as needed): for ambiguous behavior changes or cross-module contracts, produces a single-screen Goal / `ADDED-MODIFIED-REMOVED` / `WHEN-THEN` acceptance spec.
4. **`Builder`**: implements the minimal, clean diff per the approved engineering brief, obeys the default zero-comment gate and reuse/cleanup rules, and finishes with a 5–10 line factual handoff summary.
5. **Fresh-context `issue-tester`**: receives only the 4 minimal inputs, independently audits `L0-L3` impact scope (may escalate directly to `L3`), dynamically composes testing capabilities, and proves critical safety facts.
6. **Fresh-context read-only `issue-reviewer`** (mandatory for `T3-T6` / `L3`): diff-first static audit for correctness, security, contracts, anti-over-engineering, and comment/suppression rules.
7. **`release`**: checks gates, stages exact paths, prepares rollback readiness, runs a 10-second compounding check (`.agents/knowledge/` or deterministic test/hygiene rule), and delivers factual proof.

## 2. Three-Role Boundary Matrix

| Dimension | Builder (Implement) | Tester (`issue-tester`) | Reviewer (`issue-reviewer`) |
| :--- | :--- | :--- | :--- |
| **Core duty** | Minimal clean implementation & smoke check | Independent scope audit + dynamic falsification + safety proofs | Static gate for defects, security, over-engineering, forbidden comments |
| **Context** | Task context | **Fresh context** (4 minimal inputs only) | **Fresh context** (diff-first minimal inputs) |
| **Edit business code** | Allowed | **Forbidden** | **Forbidden** |
| **Edit test files** | Allowed | Allowed in `write-tests`; forbidden in `read-only` | **Forbidden** |
| **Run test commands** | Self-smoke | **Core duty** (dynamic execution + real artifacts) | Does not rerun full dynamic suite |
| **Style/aesthetics** | Follow linter | **Out of bounds** | `Non-Blocking Notes` only; never `BLOCK` |
| **Trigger** | `T2-T6` (`T0` as needed) | **Mandatory** for any non-`L0` code/config change | **Mandatory** for `T3-T6`, `L3`, and high-risk changes |

## 3. `L0-L3` Impact Scope & Escalation Matrix (Fail-Closed)

| Level | Criteria | Required Verification | Forced Escalation |
| :--- | :--- | :--- | :--- |
| **L0** | Allowlist: pure docs, formatting, non-code metadata | Static checks only (`check_hygiene.py` / format / links) | Builder may never unilaterally claim `L0`; any code/config logic escalates |
| **L1** | Contained inside one module; no external contract change | Local unit tests + affected lint/typecheck + changed-path test | Touches shared helpers, styles, or config → escalate to `L2` |
| **L2** | Touches shared functions, styles, config, interfaces, or shared state | Direct/indirect callers + integration tests + relevant E2E | Touches DB schema, auth, build deps, shared types, or core state machines → escalate to `L3` |
| **L3** | Multi-subsystem, large diff, unclear blast radius, high-risk shared surface, or pre-release | Full verification (`commands.check` + key E2E + mandatory `issue-reviewer`) | `issue-tester` may escalate `L1`/`L2` directly to `L3` |

## 4. Tester 4 Minimal Inputs & Builder Handoff Summary

When launching `issue-tester`, the coordinator passes **only these 4 items** (never Builder's conversation history):

1. **Requirements & acceptance**: user request, approved 3-line acceptance criteria & terminology table from `task-framing`, Issue/spec.
2. **Changed files & diff**: exact file list, `git diff --stat`, `git diff`, and untracked new files.
3. **Builder handoff summary** (5–10 factual lines):
   ```text
   Summary: <1-2 sentences of behavioral change>
   Interfaces/CLI/Config: <externally visible entrypoints>
   Boundaries & constraints: <nulls/errors/compatibility/permissions>
   Estimated impact scope: <L1 / L2 / L3 + reason, for Tester to verify independently>
   Self-check: <commands run and results, informational only>
   Risks & focus areas: <1-2 highest-risk paths to test>
   ```
4. **Test environment & commands**: `.agents/project.yaml`, project `.agents/skills/verify-*/`, and safety no-touch zones.

## 5. Pushback & Feedback Verification Rules

- **Verify before accepting**: when `Builder` receives Tester or Reviewer pushback, never comply blindly — verify every finding against actual code and requirements first. If a finding is a genuine false positive, rebut it with reproducible evidence and return it to the coordinator.
- **`write-tests` finds a bug**: Tester submits a minimal failing reproduction test + `FAIL` report → Builder verifies and fixes business code (never deleting or weakening the test) → retest `PASS`, retaining the test as a permanent regression guard.
- **`read-only` finds a bug or gap**: Tester submits reproduction steps and missing coverage without modifying files → Builder verifies, adds tests, and fixes → retest `PASS`.
- **Reviewer issues `BLOCK`**: reserved for real defects, security/contract risks, spec violations, or hard guardrail breaches (including error-suppression and forbidden comments). `Non-Blocking Notes` alone pass immediately without a second review round.
