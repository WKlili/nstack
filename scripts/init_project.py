#!/usr/bin/env python3
"""Zero-dependency language-agnostic initializer for nstack."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any

RUNTIME_SKILLS = (
    "task-router",
    "task-framing",
    "spec",
    "issue-tester",
    "issue-reviewer",
    "create-verify-skill",
    "release",
)
SUPPORTED_COMMENT_POLICIES = ("minimal-exceptions", "strict", "off")
IN_PLACE_REMOVE_PATHS = (
    ".nstack-root",
    "BOOTSTRAP.md",
    "README.zh-CN.md",
    "llms.txt",
    "plugin.json",
    "docs/adapters",
    "docs/workflow-contract.md",
    "docs/workflow-contract.zh-CN.md",
    "template",
    "scripts/init_project.py",
    "scripts/validate_template.py",
    "skills",
    "tests",
    "evals",
)
DEFAULT_GITIGNORE = """__pycache__/
*.py[cod]
.DS_Store
.env
.env.*
!.env.example
*-work/
*-draft/
"""


def yaml_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def normalize_single_line(value: str) -> str:
    return re.sub(r"[\r\n]+", " ", value).strip()


def load_template_version(template_root: Path) -> str:
    data = json.loads((template_root / "plugin.json").read_text(encoding="utf-8"))
    version = str(data.get("version", "")).strip()
    if not version:
        raise ValueError("plugin.json is missing a valid version")
    return version


def render_placeholders(content: str, mapping: dict[str, str]) -> str:
    rendered = content
    for key, val in mapping.items():
        rendered = rendered.replace(f"{{{{{key}}}}}", val)
    return rendered


def build_readme(name: str, description: str) -> str:
    return (
        f"# {name}\n\n{description}\n\n"
        "## Development & AI Workflow\n\n"
        "- Repository AI protocol: [AGENTS.md](AGENTS.md)\n"
        "- Project config & verification commands: [.agents/project.yaml](.agents/project.yaml)\n"
        "- On-demand technical knowledge cache: [.agents/knowledge/README.md](.agents/knowledge/README.md)\n"
        "- Repository hygiene check: `python3 scripts/check_hygiene.py`\n"
        "- Documentation index: [docs/README.md](docs/README.md)\n"
    )


def collect_template_payload(
    template_root: Path,
    *,
    name: str,
    description: str,
    tester_mode: str,
    comment_policy: str,
    include_readme: bool,
    include_gitignore: bool,
) -> tuple[str, dict[str, tuple[bytes, int | None]]]:
    version = load_template_version(template_root)
    md_mapping = {
        "PROJECT_NAME": name,
        "PROJECT_DESCRIPTION": description,
        "TEMPLATE_VERSION": version,
        "TESTER_MODE": tester_mode,
        "COMMENT_POLICY": comment_policy,
    }
    yaml_mapping = {k: yaml_escape(v) for k, v in md_mapping.items()}

    files: dict[str, tuple[bytes, int | None]] = {}
    skeleton_root = template_root / "template"
    for src in sorted(skeleton_root.rglob("*")):
        if not src.is_file() or "__pycache__" in src.parts or src.suffix == ".pyc":
            continue
        rel = src.relative_to(skeleton_root).as_posix()
        raw_bytes = src.read_bytes()
        mode: int | None = 0o755 if rel == "scripts/check_hygiene.py" else None
        if rel.endswith((".md", ".yaml", ".yml", ".py", ".txt", ".json")):
            mapping = yaml_mapping if rel.endswith(".yaml") else md_mapping
            rendered = render_placeholders(raw_bytes.decode("utf-8"), mapping)
            files[rel] = (rendered.encode("utf-8"), mode)
        else:
            files[rel] = (raw_bytes, mode)

    skills_root = template_root / "skills"
    for skill_name in RUNTIME_SKILLS:
        skill_dir = skills_root / skill_name
        if not skill_dir.is_dir():
            raise FileNotFoundError(f"Required runtime skill missing: {skill_dir}")
        for src in sorted(skill_dir.rglob("*")):
            if src.is_file():
                rel = (Path(".agents/skills") / skill_name / src.relative_to(skill_dir)).as_posix()
                files[rel] = (src.read_bytes(), None)

    if include_readme:
        files["README.md"] = (build_readme(name, description).encode("utf-8"), None)
    if include_gitignore:
        files[".gitignore"] = (DEFAULT_GITIGNORE.encode("utf-8"), None)
    return version, files


def _is_non_empty_project_dir(target: Path) -> bool:
    return target.exists() and any(child.name != ".git" for child in target.iterdir())


def _remove_path(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def _prune_empty_parents(path: Path, stop_at: Path) -> None:
    cur = path
    while cur != stop_at and cur.exists() and cur.is_dir():
        try:
            next(cur.iterdir())
            break
        except StopIteration:
            cur.rmdir()
            cur = cur.parent


def run_init(args: argparse.Namespace, template_root: Path) -> dict[str, Any]:
    target = Path(args.target).resolve()
    name = normalize_single_line(args.name if args.name is not None else target.name)
    if not name:
        raise ValueError("Project name must not be empty.")
    description = (
        normalize_single_line(args.description or "")
        or "Short project description (update after init)"
    )
    tester_mode = args.tester_mode
    comment_policy = args.comment_policy
    if comment_policy not in SUPPORTED_COMMENT_POLICIES:
        raise ValueError(
            f"Unsupported comment_policy '{comment_policy}'. "
            f"Choose from: {', '.join(SUPPORTED_COMMENT_POLICIES)}"
        )
    in_place = bool(args.in_place)
    keep_workflows = bool(args.keep_workflows)
    dry_run = bool(args.dry_run)
    force = bool(args.force)

    if in_place:
        if not (target / ".nstack-root").is_file():
            raise RuntimeError(
                "Refusing --in-place: .nstack-root not found in target directory."
            )
        effective_mode, source_root = "in-place", target
    else:
        effective_mode, source_root = args.mode, template_root
        if effective_mode == "new" and _is_non_empty_project_dir(target) and not force:
            raise RuntimeError(
                f"Target directory '{target}' is not empty. "
                "Pass --mode adopt for existing repositories or --force to overwrite."
            )

    version, payload = collect_template_payload(
        source_root,
        name=name,
        description=description,
        tester_mode=tester_mode,
        comment_policy=comment_policy,
        include_readme=(effective_mode in ("new", "in-place")),
        include_gitignore=(effective_mode in ("new", "in-place")),
    )

    created: list[str] = []
    skipped: list[str] = []
    overwritten: list[str] = []
    removed: list[str] = []

    if in_place:
        for rel in IN_PLACE_REMOVE_PATHS:
            p = target / rel
            if p.exists() or p.is_symlink():
                removed.append(rel)
                if not dry_run:
                    _remove_path(p)
                    _prune_empty_parents(p.parent, target)
        if not keep_workflows:
            tpl_ci = target / ".github" / "workflows" / "ci.yml"
            if tpl_ci.is_file():
                try:
                    ci_text = tpl_ci.read_text(encoding="utf-8")
                except OSError:
                    ci_text = ""
                if "validate_template.py" in ci_text:
                    removed.append(".github/workflows/ci.yml")
                    if not dry_run:
                        tpl_ci.unlink()
                        _prune_empty_parents(tpl_ci.parent, target)

    if not dry_run:
        target.mkdir(parents=True, exist_ok=True)

    for rel, (content, file_mode) in sorted(payload.items()):
        dest = target / rel
        existed = dest.exists()
        allow_overwrite = force or (in_place and rel in ("README.md", ".gitignore"))
        if existed and not allow_overwrite:
            skipped.append(rel)
            continue
        (overwritten if existed else created).append(rel)
        if not dry_run:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(content)
            if file_mode is not None:
                os.chmod(dest, file_mode)

    next_steps = [
        "Fill commands and model_tiers in .agents/project.yaml from real repository manifests/configs",
        "Update stack details, module layout, and safety no-touch zones in AGENTS.md",
        "Run python3 scripts/check_hygiene.py to verify 0 hygiene violations",
    ]
    if skipped:
        next_steps.insert(
            0,
            "Existing managed files were preserved (see skipped); merge rules incrementally instead of overwriting",
        )

    return {
        "ok": True,
        "mode": effective_mode,
        "in_place": in_place,
        "dry_run": dry_run,
        "target": str(target),
        "project_name": name,
        "template_version": version,
        "tester_mode": tester_mode,
        "comment_policy": comment_policy,
        "created": created,
        "skipped": skipped,
        "overwritten": overwritten,
        "removed": removed,
        "next_steps": next_steps,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Initialize or adopt nstack into a target project."
    )
    parser.add_argument("--target", required=True, help="Target repository directory.")
    parser.add_argument("--name", help="Project name (defaults to target directory name).")
    parser.add_argument(
        "--description",
        default="Short project description (update after init)",
        help="Short one-line project description.",
    )
    parser.add_argument("--mode", choices=("new", "adopt"), default="new", help="Mode: new or adopt.")
    parser.add_argument("--in-place", action="store_true", help="Initialize in place inside a template clone.")
    parser.add_argument(
        "--keep-workflows",
        action="store_true",
        help="With --in-place, keep .github/workflows untouched (for GitHub Actions GITHUB_TOKEN).",
    )
    parser.add_argument("--tester-mode", choices=("write-tests", "read-only"), default="write-tests")
    parser.add_argument(
        "--comment-policy", choices=SUPPORTED_COMMENT_POLICIES, default="minimal-exceptions"
    )
    parser.add_argument("--dry-run", action="store_true", help="Preview file operations without modifying disk.")
    parser.add_argument("--force", action="store_true", help="Allow overwriting existing files.")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit machine-readable JSON summary.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    template_root = Path(__file__).resolve().parent.parent
    try:
        result = run_init(args, template_root)
    except Exception as exc:
        if args.as_json:
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        else:
            print(f"[init_project] ERROR: {exc}", file=sys.stderr)
        return 1

    if args.as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        prefix = "[init_project][DRY-RUN]" if result["dry_run"] else "[init_project]"
        print(
            f"{prefix} mode={result['mode']} tester_mode={result['tester_mode']} "
            f"comment_policy={result['comment_policy']} version={result['template_version']}"
        )
        print(
            f"  created={len(result['created'])} skipped={len(result['skipped'])} "
            f"overwritten={len(result['overwritten'])} removed={len(result['removed'])}"
        )
        for step in result["next_steps"]:
            print(f"  - {step}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
