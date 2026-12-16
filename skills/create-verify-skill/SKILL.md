---
name: create-verify-skill
description: Interviews the repository first to author and end-to-end self-verify a project-specific .agents/skills/verify-<app>/SKILL.md covering Launch, Doctor, Drive, Evidence, and Cleanup. 当需要为具体仓库生成可自证跑通的专属端到端验证技能 verify-<app> 时触发。
---

# Protocol: create-verify-skill

> Always reply to the user in the user's language.

## 1. Interview the Codebase First, Then the User

Scan the target repository read-only before asking questions:
- Startup entrypoints and build files: `package.json`, `Cargo.toml`, `Makefile`, `pyproject.toml`, `go.mod`, `docker-compose*`, `README.md`;
- Ports, env examples (read `.env.example` only — never read real `.env` secrets), test fixtures, and existing smoke/E2E scripts;
- Existing `.agents/project.yaml` and `.agents/skills/`.

**Ask only what code cannot answer** (e.g., external sandbox dependencies, must-test core user journeys, off-limits ports/data).

## 2. Author `.agents/skills/verify-<app>/SKILL.md`

Choose a short lowercase `<app>` name (e.g., `verify-web`, `verify-api`, `verify-cli`). The file must contain valid YAML frontmatter (`name`, `description`) and these exact 5 sections:

1. **Launch**: start the real service or built artifact reproducibly in isolation (ephemeral port / temp data dir; never pollute dev DBs or live environments).
2. **Doctor**: fast pre-drive checks for dependencies, process liveness, health endpoint, and readiness; report exact missing items on failure.
3. **Drive**: exercise real user paths (CLI / HTTP / browser automation), covering at least 1 core happy path and 1 failure boundary.
4. **Evidence**: specify output paths and formats (log excerpts, response snapshots, exit codes, screenshots, or benchmark comparisons) that remain readable after cleanup.
5. **Cleanup**: reliably terminate background processes, release ports, and delete temp data dirs while preserving evidence artifacts (or stating cleanup timing).

For large apps, add optional `features/<domain>.md` sub-indexes in the same folder so the main file stays under `max_doc_kb`.

## 3. Mandatory End-to-End Self-Verification (Delivery Red Line)

**Never deliver an unverified `verify-<app>` skill.** Before finishing, execute the newly authored `SKILL.md` end to end:

1. `Launch` builds or starts the target cleanly;
2. `Doctor` passes all readiness checks;
3. `Drive` passes at least 1 core path;
4. Run `Cleanup` first, then confirm `Evidence` artifacts still exist and are readable afterward.

- Failure mid-run → fix `verify-<app>/SKILL.md` and rerun until green.
- Missing required host/external dependency → explicitly mark unverified steps and exact blockers; **never claim verified**.
