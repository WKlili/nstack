---
name: task-framing
description: Checks .agents/knowledge/ with version+TTL lazy refresh, builds a temporary composite Capability Brief, reframes tasks with precision domain terms, and gets 3-line human confirmation before coding. 当任务为 T1、T3～T6，或模糊、跨领域、陌生技术、非显而易见的 T2 任务时，在动代码前触发。
---

# Protocol: task-framing

<SUBAGENT-STOP>
If you were dispatched as a scoped `Builder`, `issue-tester`, or `issue-reviewer` subagent/worker with an already-confirmed brief, skip `task-framing` unless your brief explicitly instructs you to run it. Do not block waiting for end-user confirmation on behalf of the coordinator; escalate open questions back to the coordinator instead.
</SUBAGENT-STOP>

> Always reply to the user and write human-facing confirmation/summaries in the user's language.

## Trigger & Skip Rules

- **Trigger**: `T1`, `T3-T6`, or any ambiguous, cross-domain, unfamiliar-tech, multi-option trade-off, or non-obvious `T2` task.
- **Skip**: `T0` chores, or tiny local edits with completely clear target, file path, and acceptance criteria.

## Step 1: Read First-Hand Context

Collect repository facts read-only before framing:
- Original task request plus relevant Issue / PR / error logs;
- Directly related source files, call chains, and module `AGENTS.md`;
- Language, compiler/toolchain configs, and dependency lockfiles (e.g., `tsconfig.json`, `eslint.config.*`, `package.json`, `Cargo.toml`, `Cargo.lock`, `pnpm-lock.yaml`, `package-lock.json`, `pyproject.toml`, `go.mod`, `pom.xml`).

## Step 2: On-Demand Knowledge Cache & Lazy Refresh

Only verify external facts when needed (unfamiliar tech/protocol, major version upgrade, deprecation/security advisory, or architecture trade-off). Never browse routinely for ordinary local edits. Follow this strict sequence:

1. **Check local index first**: inspect `.agents/knowledge/README.md`; if a relevant topic matches, read only those 1–2 small topic files.
2. **Dual-trigger validity check**:
   - If `dependency` / `version` is not `none`, compare against the project's real manifest/lockfile; **any version mismatch invalidates immediately**.
   - Compare `verified_at + ttl_days` against today's date; **expired entries invalidate immediately**.
3. **Cache hit & valid** → reuse directly (skip web lookup, save tokens).
4. **Missing / version changed / expired → on-demand lazy refresh** (never run background polling or cron jobs):
   - If the host has a versioned documentation tool installed (such as **Context7**), use it first to fetch version-matched official docs.
   - Otherwise consult official documentation, Release Notes, RFCs, or authoritative repository source.
   - Explicitly distinguish "supported by the currently installed version" vs "requires upgrading the dependency".
   - If offline or unverifiable, explicitly mark `unverified` — **never fabricate version numbers, flags, or APIs**.
5. **Write-back**: if the verified facts have lasting reuse value, overwrite `.agents/knowledge/<topic>.md` (strictly `<= 4 KB`, verified conclusions + gotchas + 1 official source URL) and update the index row in `.agents/knowledge/README.md`.

## Step 3: Synthesize Temporary Composite Capability Brief

Dynamically combine **1–3 engineering perspectives** for the task (no static persona catalog, no splitting into extra agents per perspective). Output this exact 6-field brief in memory only — **never write one-off persona files** (e.g., `ts-expert.md`) into the repository; discard after the task:

```markdown
- **Perspectives**: <1–3 concrete engineering/domain perspectives>
- **Required code context**: <exact files, entrypoints, configs, and lockfiles>
- **Language & toolchain hard constraints**: <strict compiler/linter flags, idioms, and banned anti-patterns>
- **External evidence & version**: <authoritative source + version; "confirmed from local code" if no external lookup needed; "unverified" if unverifiable>
- **Hypotheses to verify**: <1–3 hypotheses to confirm or falsify via code/experiments>
- **Observable success/failure signals**: <objective metrics, behavior outputs, or test outcomes>
```

## Step 4: Precision Terminology Reframing (Deep, Not Bloated)

1. **Extract 3–10 precision terms** (keep only terms that genuinely change implementation or testing):

   | Term | Plain-Language Meaning | How It Changes Implementation or Verification |
   | :--- | :--- | :--- |
   | `<term>` | `<clear explanation for the user>` | `<concrete effect on data structure, edge handling, or test cases>` |

2. **Anti-over-engineering iron rule**: terminology exists solely to hit root causes and exact solutions; **never** pad with jargon, expand scope, or add unnecessary abstraction layers.
3. **Write a concise Engineering Brief (for Builder)**:
   - Core data structures and boundary conditions;
   - Primary first-hand inputs;
   - Concrete approach, tools, and reuse boundaries;
   - Objective proof criteria (acceptance tests or measurable metrics).
4. **Multi-option trade-offs**: when 2+ viable approaches exist, score them with `docs/proposals/TEMPLATE.md` before locking a choice.

## Step 5: Human Confirmation Gate (Required Before Coding)

Before writing any business code, present these 3 parts in the **user's language** and **wait for confirmation**:

1. **Reframed Engineering Brief**: Capability Brief + precision terms table + concise Engineering Brief.
2. **3-line plain-language confirmation** (use the exact labels in the user's language — English: `What you get:` / `Out of scope:` / `How we verify:`; Chinese: `你要的结果：` / `本次明确不做：` / `怎么算验收通过：`):
   - `What you get:` <one plain sentence on the deliverable>
   - `Out of scope:` <explicitly excluded work to prevent scope creep>
   - `How we verify:` <externally observable pass criteria>
3. **Estimated impact scope & open assumptions**: initial `L1` / `L2` / `L3` estimate plus assumptions needing user sign-off.

**Exception**: only when the user explicitly states "execute directly without confirmation" may you proceed straight to `spec` or implementation after printing the above.

**Builder kickoff injection**: after confirmation, if implementing in the current session use this brief as the baseline; if dispatching an independent `Builder` worker/subagent, **inject the Capability Brief + Engineering Brief directly as the opening section of its kickoff prompt** (do **not** forward verbose exploration transcripts).
