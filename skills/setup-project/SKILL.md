---
name: setup-project
description: Initializes, adopts, or upgrades nstack in a new, existing, or template-cloned repository, and hands off any immediate dev request to task-router. 当用户要初始化新项目、给老项目接入 nstack / AI 任务开发栈 / 模板、对 Use this template 副本原地初始化、升级模板版本，或一句话要求初始化并开始开发时触发。
---

# Protocol: setup-project

<SUBAGENT-STOP>
If you were dispatched as a scoped subagent or worker for a normal engineering task (`Builder`, `issue-tester`, or `issue-reviewer`), ignore `setup-project` unless your brief explicitly instructs you to initialize, adopt, or upgrade the repository template.
</SUBAGENT-STOP>

> Always reply to the user in the user's language. This template is **100% language-agnostic** (no hardcoded language boilerplates or `--stack` presets). Read real repository manifests and configs first, then populate commands and optionally generate minimal CI/lint configs for the actual toolchain.

## Mode Detection

- Target directory is empty (only `.git` counts as empty) → `new`
- Target directory already has code or files → `adopt`
- Target root contains `.nstack-root` → `--in-place`
- Target already has `.agents/project.yaml` and user asks to upgrade → `upgrade`

## Obtaining Template Source

- This skill lives inside local template repo `<tpl>/skills/setup-project/SKILL.md` → use `<tpl>` directly.
- User only provides a remote GitHub URL with no local clone → shallow-clone to a temp dir and remove it when done:
  ```bash
  TMP_TPL="$(mktemp -d)"
  git clone --depth 1 https://github.com/WKlili/nstack.git "$TMP_TPL"
  ```
  Always run `rm -rf "$TMP_TPL"` after completion.

## Execution Steps (`new` / `adopt` / `--in-place`)

1. **Read-only scan of target first**: inspect `git status --short`, top-level directories, language/build manifests (`package.json`, `tsconfig.json`, `Cargo.toml`, `pyproject.toml`, `go.mod`, `pom.xml`, `build.gradle`, `Makefile`, lockfiles), `AGENTS.md`, `.agents/project.yaml`, and `.github/workflows/`.
2. **Ask only the 1–3 items unreadable from code** (skip any already provided):
   - Project name and one-line description (for new repos, optionally confirm intended language/runtime).
   - Whether to override defaults: `tester.mode` (default `write-tests`, optional `read-only`), `hygiene.comment_policy` (default `minimal-exceptions`, optional `strict` / `off`).
3. **Preview and run initializer**:
   - `adopt` or `--in-place` → **must run `--dry-run --json` first** to inspect `created` / `skipped` / `overwritten` / `removed`, then run the actual write.
   - Command:
     ```bash
     python3 "<tpl>/scripts/init_project.py" \
       --target "<target>" --name "<name>" --description "<desc>" \
       --mode <new|adopt> \
       --tester-mode <write-tests|read-only> \
       --comment-policy <minimal-exceptions|strict|off> --json
     ```
   - For `--in-place`, replace `--mode <...>` with `--in-place` and invoke `<target>/scripts/init_project.py`.
4. **Populate from real repo & verify**:
   - Fill `commands.*` in `.agents/project.yaml` (e.g., `pnpm test`, `cargo test`, `pytest`, `go test ./...`) and project-specific sections in `AGENTS.md` (stack, directory map, dependencies, safety no-touch zones) from detected manifests or user-stated stack.
   - If the user works in Chinese (or another non-English language), you may localize generated `AGENTS.md` and `README.md` into the user's language on request; keep the 7 runtime skills under `.agents/skills/` in English as the single source of truth for painless upgrades.
   - **Optional Claude Code pointer**: if running in Claude Code, the user states they use Claude Code, or `<target>/.claude/` already exists, and `<target>/CLAUDE.md` is absent, create a one-line `<target>/CLAUDE.md` pointing to `AGENTS.md` without duplicating rules: ``Follow the repository root `AGENTS.md` and `.agents/project.yaml`, and load `.agents/skills/*/SKILL.md` on demand.`` If `<target>/CLAUDE.md` already exists, never overwrite it (only append that pointer if missing and approved). Do not create `CLAUDE.md` otherwise.
   - If the target lacks CI or lint configs, optionally author concise configs following current toolchain best practices (strict types, formatter, linter, complexity guard).
   - `adopt` behavior: `init_project.py` **neither creates nor overwrites** existing `README.md` or `.gitignore` (left byte-for-byte untouched and omitted from `skipped`; only overlapping managed files such as `AGENTS.md`, `.agents/project.yaml`, and `.agents/knowledge/README.md` appear in `skipped`). Merge `skipped` files incrementally; never overwrite blindly.
   - Run `python3 scripts/check_hygiene.py --root "<target>"` and verify 0 violations (note any `unscanned_extensions`).
5. **Conditional prompt for `create-verify-skill`**:
   - Target already has runnable code AND no `.agents/skills/verify-*/` → ask **once** at the end of the init summary whether to run `create-verify-skill`.
   - Empty skeleton or `verify-*` already exists → do not ask.
6. **Immediate first-task handoff**:
   - If the user's message also requests an initial development or analysis task → after steps 1–4, **immediately read `<target>/.agents/skills/task-router/SKILL.md` and execute that task**.

## Upgrade Protocol (`upgrade`)

1. Compare target `.agents/project.yaml` `project.template_version` with `<tpl>/plugin.json` `version`.
2. Refresh managed generic files only:
   - `.agents/skills/{task-router,task-framing,spec,issue-tester,issue-reviewer,create-verify-skill,release}/SKILL.md`
   - `scripts/check_hygiene.py` and `scripts/hygiene_comments.py` (diff-merge if the target has local customizations)
   - Add `.agents/knowledge/README.md` only if missing (never overwrite existing files)
   - Update `project.template_version` in `.agents/project.yaml` and incrementally add missing keys (e.g., `hygiene.comment_policy`, `hygiene.max_knowledge_kb`).
3. **Strictly preserve untouched**: root and module `AGENTS.md`, `CLAUDE.md` (if present), `.agents/knowledge/`, `.agents/skills/verify-*/`, `.agents/project.yaml` custom values, `docs/issues/`, `docs/adr/`, and business code.
4. Run `python3 scripts/check_hygiene.py --root "<target>"` and verify 0 violations.

## Hard Constraints

- Install **only the 7 runtime skills** under `<target>/.agents/skills/`; never copy `setup-project`.
- Never create `.codex/` or write unrequested proprietary tool configs (the only exception is the optional one-line `CLAUDE.md` pointer to `AGENTS.md` in Step 4).
- Never run `git push` or modify global user config without explicit user authorization.
