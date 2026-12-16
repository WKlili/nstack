# Cursor Thin Adapter (Optional)

> Not copied into target projects by default. Core assets live in `.agents/skills/` (7 runtime skills), `.agents/knowledge/`, `AGENTS.md`, and `.agents/project.yaml`.

## 1. Rules & Skill Integration

- Versions that natively read root `AGENTS.md` and `.agents/skills/` work out of the box.
- If your setup only scans `.cursor/skills/`, symlink it to `.agents/skills/`:
  ```bash
  mkdir -p .cursor
  ln -s ../.agents/skills .cursor/skills
  ```

## 2. Fresh-Context Role Isolation

- Never run Builder, Tester, and Reviewer sequentially in the same long chat thread.
- After implementation, open a fresh window or subagent, load `.agents/skills/issue-tester/SKILL.md` or `.agents/skills/issue-reviewer/SKILL.md`, and pass only the 4 minimal inputs and diff defined in [docs/workflow-contract.md](../workflow-contract.md).

## 3. Deterministic Gates

Reuse the commands in `.agents/project.yaml` (including `python3 scripts/check_hygiene.py`) without relying on proprietary hooks.
