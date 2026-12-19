**English** | [简体中文](README.zh-CN.md) · [For AI Agents → BOOTSTRAP.md](BOOTSTRAP.md) · [Post](https://wklili.github.io/nemo-portfolio/en/posts/nstack/) · [llms.txt](llms.txt)

# nstack

`nstack` is a **100% language-agnostic, AI-first engineering stack** designed for coding agents rather than human prose — **8 single-source Markdown skills + minimal `plugin.json` + zero-dependency Python 3 hygiene gates & behavioral evals** (0 MCP, 0 hooks, 0 `.codex/` coupling). Works out of the box across Antigravity, Claude Code, Cursor, and Codex.

## Why nstack?

- **Dynamic capability briefs, not static persona bloat**: Instead of maintaining stale `ts-expert.md` / `pm.md` roles, `task-framing` reads first-hand source, compiler/toolchain configs, and lockfiles to synthesize an in-memory 6-field Capability Brief per task.
- **Precision reframing + 3-line approval**: Surfaces 3–10 implementation-shaping domain terms to dig deeper (never inflate scope), then asks for a 3-line plain-language confirmation before editing a single line of code.
- **Version + TTL on-demand knowledge cache**: `.agents/knowledge/` is never auto-loaded; it lazy-refreshes only on dependency version change or TTL expiry (preferring Context7 or official versioned docs), capped at `<= 4 KB` per file.
- **Independent zero-history falsification, not self-grading**: Fail-closed `L0-L3` blast-radius gating + fresh-context `issue-tester` (4 minimal inputs, `write-tests` / `read-only`) + read-only `issue-reviewer`; Builders can never unilaterally claim `L0` to skip tests.
- **Self-contained repos + 0-token hard gates**: Target repos ship with the 7 runtime skills, syntax-family default zero-comment gates (banning error-suppression comments across Rust / TS / JS / Go / Python and C/`#`/`--` families), and `T0-T6` vendor-neutral model tiers (`low`/`medium`/`high`, never auto-escalating above `high`) — teammates clone and run with zero plugins required.

## 3 Copy-Paste Prompts to Start Immediately

1. **Local `setup-project` registered (recommended daily workflow)**:
   > "Use `setup-project` to initialize `nstack` in this repository, then help me build <your first feature>."
2. **Any fresh machine — drop the GitHub URL**:
   > "Shallow-clone `https://github.com/WKlili/nstack` into a temporary directory, initialize this repository following its `BOOTSTRAP.md`, then delete the temporary directory."
3. **After clicking `Use this template` on GitHub** (GitHub Actions automatically runs `--in-place --keep-workflows` on the initial push to strip template-source files and leave only the clean core skeleton + hygiene CI; once Actions finishes, clone/pull):
   > "Read `AGENTS.md` and `.agents/project.yaml`, fill in my real build/test commands and project context, then help me build <your first feature>."
   *(If Actions is disabled on the new repo and `.nstack-root` is still present, run: "Follow the root `BOOTSTRAP.md` to run in-place initialization (`--in-place`), then tell me the next step.")*

## 7-Step Main Pipeline

```text
Task Input
  └─► 1. task-router (T0-T6 tier + abstract model tier + fast lane vs full pipeline)
        ├─[Fast lane: T0 or tiny unambiguous edit]────────────────────┐
        └─[Full pipeline: T1 / T3-T6 / ambiguous or cross-domain T2]  │
              └─► 2. task-framing                                     │
                    (first-hand code & configs                        │
                      + .agents/knowledge/ cache hit or lazy refresh  │
                      + 6-field Capability Brief & precision terms    │
                      + 3-line plain-language confirmation)           │
                    └─► 3. spec (for ambiguous behavior/contracts)    │
                          └─► 4. Builder implementation & smoke ◄─────┘
                                └─► 5. Fresh-context issue-tester (L0-L3 audit + dynamic tests)
                                      └─► 6. Fresh-context read-only issue-reviewer (T3-T6 / L3)
                                            └─► 7. release (exact staging + gates + compounding check)
```

See [docs/workflow-contract.md](docs/workflow-contract.md) for the full role boundary matrix, `L0-L3` escalation rules, and feedback verification loop.

## One-Time Local Registration (Optional, Antigravity / `skills.json` Hosts)

```bash
git clone https://github.com/WKlili/nstack.git ~/template/nstack
```

Register only `setup-project` in `~/.gemini/config/skills.json` (to avoid polluting global runtime skills):

```json
{
  "entries": [
    {
      "path": "~/template/nstack/skills",
      "include_only": ["setup-project"]
    }
  ]
}
```

<details>
<summary>Underlying CLI Reference (for AI invocation)</summary>

```bash
python3 ~/template/nstack/scripts/init_project.py \
  --target ./my-app --name "my-app" --description "One-line project summary" \
  --mode new --comment-policy minimal-exceptions --json

python3 ~/template/nstack/scripts/init_project.py \
  --target ./existing-repo --mode adopt --dry-run --json
python3 ~/template/nstack/scripts/init_project.py \
  --target ./existing-repo --mode adopt --json

python3 scripts/init_project.py --target . --name "my-app" --in-place --dry-run --json
python3 scripts/init_project.py --target . --name "my-app" --in-place --json
```

> **`adopt` behavior**: `adopt` neither generates nor overwrites existing `README.md` or `.gitignore` (both stay byte-for-byte untouched and are omitted from `skipped`; only overlapping managed template files such as `AGENTS.md`, `.agents/project.yaml`, and `.agents/knowledge/README.md` appear in `skipped`).

</details>

## 8 Single-Source Skills

`skills/` is the single source of truth. Initialization copies **only the 7 runtime skills** into `<target>/.agents/skills/` (never `setup-project`). All skill protocols are maintained in English with bilingual triggers, and AI always replies in the user's language:

- [skills/setup-project/SKILL.md](skills/setup-project/SKILL.md): Project initialization (`new` / `adopt` / `--in-place`), stack upgrades, and immediate first-task handoff (source repo only)
- [skills/task-router/SKILL.md](skills/task-router/SKILL.md): `T0-T6` tiering, `L0-L3` impact scope, three-role trigger matrix, and context hygiene
- [skills/task-framing/SKILL.md](skills/task-framing/SKILL.md): `.agents/knowledge/` cache & lazy refresh, 6-field Capability Brief, precision terminology reframing, 3-line confirmation, and Builder injection
- [skills/spec/SKILL.md](skills/spec/SKILL.md): Concise incremental specs (Goal / `ADDED-MODIFIED-REMOVED` / `WHEN-THEN`) and Issue archival
- [skills/issue-tester/SKILL.md](skills/issue-tester/SKILL.md): Fresh-context independent dynamic testing, blast-radius audit, safety proofs, and 4-section evidence report
- [skills/issue-reviewer/SKILL.md](skills/issue-reviewer/SKILL.md): Fresh-context strictly read-only static diff review, anti-over-engineering, and comment/suppression auditing
- [skills/create-verify-skill/SKILL.md](skills/create-verify-skill/SKILL.md): Codebase-first interview and end-to-end self-verified generation of `.agents/skills/verify-<app>/SKILL.md`
- [skills/release/SKILL.md](skills/release/SKILL.md): Authorization boundaries, exact-path staging, pre-release gates, rollback readiness, and compounding close-out check

## Customization, Thin Adapters & Upgrades

- **Project config**: `.agents/project.yaml` controls `model_tiers` (`low` / `medium` / `high`), `tester.mode` (`write-tests` / `read-only`), `hygiene.comment_policy` (`minimal-exceptions` / `strict` / `off`), `hygiene.max_knowledge_kb`, `commands`, and `max_file_lines`; AI reads real manifests/configs after init to fill `commands.*` and optionally generate minimal CI/lint configs.
- **Optional thin adapters** (not copied by `init_project.py` by default; `setup-project` adds a one-line `CLAUDE.md` pointer to `AGENTS.md` when Claude Code is detected or requested): [Claude Code](docs/adapters/claude-code.md), [Cursor](docs/adapters/cursor.md), [Codex](docs/adapters/codex.md).
- **Upgrading**: compare `project.template_version` in `.agents/project.yaml` against `version` in `plugin.json`, then follow [skills/setup-project/SKILL.md](skills/setup-project/SKILL.md) to refresh the 7 runtime skills and `scripts/{check_hygiene,hygiene_comments}.py` while strictly preserving `AGENTS.md`, `.agents/knowledge/`, `verify-*`, and custom settings.

## When to Use & How It Compares

**Use `nstack` if you want:**
- A lean, self-contained workflow copied directly into your repo so teammates clone and run with zero plugins or hooks.
- Dynamic per-task 6-field Capability Briefs built from first-hand source and lockfiles rather than maintaining static persona files.
- Independent zero-history testing (`issue-tester`), fail-closed `L0-L3` blast-radius gating, and 0-token default zero-comment hygiene gates.

**Skip `nstack` if you want:**
- 50+ static agile personas, sprint ceremonies, or enterprise PM dashboards.
- A built-in browser automation or iOS/mobile UI QA runtime engine.
- Automatic background shell hooks that intercept every agent tool call outside explicit skill protocols.

| Project | Footprint | Role Model | Project Setup | Key Focus |
| :--- | :--- | :--- | :--- | :--- |
| **`nstack` (`WKlili/nstack`)** | 8 skills, 0 MCP/hooks | Dynamic in-memory 6-field brief | Self-contained (7 runtime skills copied) | Framing, TTL knowledge cache, zero-history tester, 0-token comment gate, evals |
| `obra/superpowers` | ~15 skills + hooks | Process skills + subagents | Global plugin | Strict TDD, debugging discipline, cross-host plugin marketplace |
| `cursor/plugins/pstack` | 50+ skills + 2 agents | Playbooks + principles | Plugin | Deep engineering principles, reframing, blast radius, verification skill gen |
| `garrytan/gstack` | 70+ top-level dirs | Static role modes (`/qa`, `/review`, etc.) | Tool suite (Bun) | End-to-end toolset including browser/UI QA runtime |
| `Fission-AI/OpenSpec` / `github/spec-kit` | CLI + spec skills | Spec-driven workflow | CLI `init` into repo | Structured delta specs / phase-gated specification alignment |
| `bmad-code-org/BMAD-METHOD` | 19+ personas, 50+ workflows | Static agile roles | Framework | Full enterprise agile ceremony (PRD, stories, retros) |

## FAQ

- **How is `nstack` different from `superpowers` or `pstack`?** `nstack` stays at 8 single-source Markdown skills with 0 MCP servers and 0 hooks, copying 7 runtime skills directly into each target repo. It focuses on dynamic 6-field capability framing, version+TTL knowledge caching, zero-history testing/review, and 0-token comment hygiene gates.
- **Does `nstack` require MCP servers, hooks, or `.codex/`?** No — `nstack` has zero runtime dependencies beyond Python 3 stdlib for its scripts, installs no hooks or MCP servers, and never creates `.codex/`.
- **Which programming languages does `nstack` support?** All languages. Initialization never ships hardcoded language profiles; after init, the agent inspects real manifests and configs to fill `.agents/project.yaml`, while `hygiene_comments.py` covers Rust, TS/JS, Go, Python, and C/`#`/`--` syntax families.
- **How does `nstack` stop AI from writing noisy comments or `@ts-ignore`?** Target repos include a 0-token stdlib scanner (`scripts/check_hygiene.py` + `hygiene_comments.py`) whose default `minimal-exceptions` policy blocks narrative/dead-code comments and unconditionally forbids error-suppression directives across languages.
- **How does `nstack` keep library knowledge from going stale?** `.agents/knowledge/` is never auto-loaded into context; `task-framing` checks dependency version and TTL before reading a cached `<= 4 KB` note, lazy-refreshing from Context7 or official versioned docs on mismatch or expiry.
- **Is this related to other GitHub repositories named `nstack`?** No. `WKlili/nstack` is an AI coding workflow stack and has no affiliation with unrelated network-stack repositories named `nstack` (such as `jserv/nstack`).

## Self-Checks & Behavioral Evals

```bash
python3 scripts/validate_template.py
python3 -m unittest discover -s tests -v
python3 evals/run_evals.py --dry-run
```

- **Verified baseline**: `48` zero-dependency unit tests in `tests/` plus `8` golden behavioral eval cases in `evals/cases/` (`8/8` pass on a low-tier model baseline via `evals/run_evals.py --runner agy`).
- `evals/run_evals.py --dry-run` runs in CI at 0 tokens to validate eval fixtures and baseline hygiene; see [evals/README.md](evals/README.md) for manual/pre-release live LLM runs (intentionally excluded from per-commit CI).
- `skills/` also follows a standard skill directory layout compatible with `npx skills add WKlili/nstack`.

## License

[MIT](LICENSE) © 2026 chen.h
