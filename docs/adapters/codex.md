# Codex Thin Adapter (Optional)

> Not copied into target projects by default. This template has **zero `.codex/` coupling**; `init_project.py` never creates `.codex/`.

## 1. Rules & Skill Discovery

- Codex reads root `AGENTS.md` and `.agents/skills/` (7 runtime skills) directly.
- To make `setup-project` available globally, symlink `skills/setup-project` from this repository into your personal skills directory.

## 2. Fresh-Context Independent Execution

- Run `issue-tester` and `issue-reviewer` in fresh sessions/subprocesses, strictly passing only the 4 minimal inputs defined in [docs/workflow-contract.md](../workflow-contract.md).
- Enable a read-only sandbox for `issue-reviewer` and for `tester.mode: read-only` to prevent accidental writes.

## 3. Abstract Model Tiers

Map `model_tiers` (`low` / `medium` / `high`) in target `.agents/project.yaml`, or leave `"auto"` to inherit your local host defaults.
