# Claude Code Thin Adapter (Optional)

> Not copied by `init_project.py` by default; `setup-project` automatically creates the one-line `CLAUDE.md` pointer below when Claude Code is detected or requested (never overwriting an existing `CLAUDE.md`). `nstack` standardizes on open directories `.agents/skills/` (7 runtime skills), `.agents/knowledge/`, and root `AGENTS.md`.

## 1. Reuse Root `AGENTS.md`

Add a minimal `CLAUDE.md` at the target project root pointing to `AGENTS.md` (single source of truth):

```markdown
Follow the repository root `AGENTS.md` and `.agents/project.yaml`, and load `.agents/skills/*/SKILL.md` on demand.
```

## 2. Skill Path Integration

- Versions that natively read `.agents/skills/` need no extra setup.
- If your setup only scans `.claude/skills/`, create a symlink instead of copying files:
  ```bash
  mkdir -p .claude
  ln -s ../.agents/skills .claude/skills
  ```

## 3. Subagent Role Mapping

- **Independent Tester (`issue-tester`)**: launch a fresh-context subagent with only the 4 minimal inputs defined in [docs/workflow-contract.md](../workflow-contract.md); disable write tools when `tester.mode: read-only`.
- **Independent Reviewer (`issue-reviewer`)**: strictly read-only subagent (file reads and read-only git commands only) performing diff-first review.
