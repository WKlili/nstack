# nstack AI Protocol Entry (BOOTSTRAP)

Always reply to the user in the user's language.

When given this `nstack` repository URL or operating inside a `Use this template` clone, **read and execute** [skills/setup-project/SKILL.md](skills/setup-project/SKILL.md) immediately. `nstack` is 100% language-agnostic: after running `init_project.py`, inspect the target repository's real manifests and configs to fill `.agents/project.yaml` commands and optionally generate minimal CI/lint configs.

## Mode Dispatch

1. **Current directory contains `.nstack-root` (`Use this template` clone)**:
   - On GitHub `Use this template`, `.github/workflows/ci.yml` automatically runs `--in-place --keep-workflows` on the initial push and commits the clean core skeleton (removing template-source files while keeping `ci.yml` for hygiene checks). Only run the manual steps below if `.nstack-root` is still present (e.g., Actions disabled or cloned before completion).
   - Scan the target read-only first; ask only the 1–3 items unreadable from code.
   - Preview first, then write:
     ```bash
     python3 scripts/init_project.py --target . --name "<name>" --description "<desc>" --comment-policy minimal-exceptions --in-place --dry-run --json
     python3 scripts/init_project.py --target . --name "<name>" --description "<desc>" --comment-policy minimal-exceptions --in-place --json
     ```
2. **User provides this repository URL to initialize or adopt another directory**:
   - If you already cloned `nstack` into a temp directory, reuse it as `TMP_TPL`; otherwise run `TMP_TPL="$(mktemp -d)" && git clone --depth 1 https://github.com/WKlili/nstack.git "$TMP_TPL"`.
   - Read `$TMP_TPL/skills/setup-project/SKILL.md` and run `$TMP_TPL/scripts/init_project.py` in `new` or `adopt` mode (`adopt` must preview with `--dry-run --json` first).
   - Remove the temporary clone when finished: `rm -rf "$TMP_TPL"`.

## Hard Rules

- Install **only the 7 runtime skills** under `<target>/.agents/skills/`; never copy `setup-project`, and never create `.codex/`.
- After initialization, populate `.agents/project.yaml` and `AGENTS.md` from real repo configs, then run `python3 scripts/check_hygiene.py` and verify 0 violations.
- If the user's message also contains an initial engineering task, **immediately load `<target>/.agents/skills/task-router/SKILL.md` and execute it**.
