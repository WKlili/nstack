# Behavioral Evals (`evals/`)

Unit tests guard deterministic scripts (`init_project.py`, `check_hygiene.py`, `hygiene_comments.py`). Behavioral evals verify that real LLMs actually trigger and obey the repository's Markdown Skill protocols under realistic tasks and pressure prompts.

## 4-Layer Grading Mechanism

1. **Trace & tool-call assertions**: verify required skills are read (`trace_must_match`), forbidden commands/skills are avoided (`trace_must_not_match`), and no edit tool runs before the required skill loads (`no_edit_before_match`), evaluated on extracted tool events rather than user prompts or plain-text replies.
2. **Filesystem & SHA-256 diff assertions**: snapshot every file in the fixture repository (excluding `.git/`, `__pycache__/`, cache dirs, and `.pyc`/`.pyo`) before and after the run to enforce `allowed_modified_globs` (`[]` means zero edits allowed), `forbidden_modified_globs`, `must_modify_any`, and optional file content regex checks.
3. **Deterministic gates & response assertions**: run `scripts/check_hygiene.py` (`run_hygiene: true`) expecting exit code `0`, and check final response patterns (`response_must_match_all`, `response_must_match_any`, `response_must_not_match`).
4. **Optional binary `PASS`/`FAIL` rubric**: each case attaches human/judge binary checklist items (`rubric_status: "manual_or_judge_pending"`) to assess semantic quality (such as deep precision reframing without over-engineering) without fabricating automated passes.

## How to Run

### 0-Token Validation (Wired into CI)

Validate all case schemas, initialize isolated fixture repositories, verify baseline hygiene passes, and preview runner commands without calling any LLM:

```bash
python3 evals/run_evals.py --dry-run
python3 evals/run_evals.py --list
```

### Live LLM Runs (Manual / Pre-Release After Skill Changes)

Do not put paid live LLM runs into per-commit CI. Run them manually when modifying skills or cutting a release:

```bash
# Antigravity
python3 evals/run_evals.py --runner agy --model <low-model-id> --case 01-task-framing-gate

# Claude Code
python3 evals/run_evals.py --runner claude --model haiku --case 01-task-framing-gate

# Custom host CLI ({prompt}, {prompt_file}, {workdir} placeholders)
python3 evals/run_evals.py --runner custom --cmd-template 'my-cli -p {prompt_file}' --case 01-task-framing-gate
```

Filter multiple cases with repeated `--case <id>` or `--tag <tag>`, and pass `--json` for machine-readable summaries.

## Cost Discipline & Evolution

- **Test with `low`-tier models first**: weaker/cheaper models are the quickest to skip gates or violate boundaries; if a `low`-tier model complies reliably, stronger models are even more stable.
- **Turn real failures into regression cases**: whenever an agent cuts corners or misbehaves in a real project, distill a sanitized, self-contained fixture and prompt into a new `evals/cases/0XX-<name>.json` file.
- **Run artifacts**: live runs write per-case traces and `report.json` under `evals/.runs/<YYYYMMDD-HHMMSS>/` (gitignored).

See [run_evals.py](run_evals.py), [cases/](cases/), and the root [README.md](../README.md) for template integration details.
