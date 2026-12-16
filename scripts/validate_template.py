#!/usr/bin/env python3
"""Zero-dependency integrity validator for the nstack repository."""

from __future__ import annotations

import fnmatch
import importlib.util
import json
import os
import py_compile
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

EXPECTED_SKILLS = (
    "setup-project",
    "task-router",
    "task-framing",
    "spec",
    "issue-tester",
    "issue-reviewer",
    "create-verify-skill",
    "release",
)

SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")
MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
INLINE_CODE_RE = re.compile(r"(`+).*?\1")

SECRET_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("aws-access-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github-token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("api-secret-key", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
    ("private-key-header", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
]

IGNORE_WALK_DIRS = {".git", "__pycache__", ".pytest_cache", "node_modules", "target", ".runs"}
TEST_FILE_PATTERNS = ("*_test.py", "test_*.py")
MAX_PYTHON_LINES = 500


def strip_markdown_code(text: str) -> str:
    lines = text.splitlines()
    out: list[str] = []
    in_fence = False
    fence_prefix = ""
    for line in lines:
        s = line.lstrip()
        if not in_fence and (s.startswith("```") or s.startswith("~~~")):
            in_fence = True
            fence_prefix = s[:3]
            out.append("")
            continue
        if in_fence:
            if s.startswith(fence_prefix):
                in_fence = False
            out.append("")
            continue
        out.append(INLINE_CODE_RE.sub("", line))
    return "\n".join(out)


def parse_frontmatter(text: str) -> dict[str, str] | None:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return None
    meta: dict[str, str] = {}
    for line in lines[1:end_idx]:
        s = line.strip()
        if not s or s.startswith("#") or ":" not in s:
            continue
        k, v = s.split(":", 1)
        meta[k.strip()] = v.strip().strip('"').strip("'")
    return meta


def _load_comment_checker(root: Path):
    prev_flag = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        mod_path = root / "template" / "scripts" / "hygiene_comments.py"
        spec = importlib.util.spec_from_file_location("hygiene_comments_check", mod_path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"Cannot load {mod_path}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.check_source_comments
    finally:
        sys.dont_write_bytecode = prev_flag


def validate_plugin_json(root: Path, errors: list[str]) -> None:
    plugin_path = root / "plugin.json"
    if not plugin_path.is_file():
        errors.append("plugin.json is missing")
        return
    try:
        data = json.loads(plugin_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f"plugin.json invalid JSON: {exc}")
        return

    for key in ("name", "version", "description", "author", "license"):
        if not data.get(key):
            errors.append(f"plugin.json missing required field: {key}")
    version = str(data.get("version", ""))
    if version and not SEMVER_RE.match(version):
        errors.append(f"plugin.json version is not valid semver: {version}")


def validate_skills(root: Path, errors: list[str]) -> None:
    skills_dir = root / "skills"
    if not skills_dir.is_dir():
        errors.append("skills/ directory is missing")
        return
    found = sorted(p.name for p in skills_dir.iterdir() if p.is_dir())
    expected_sorted = sorted(EXPECTED_SKILLS)
    if found != expected_sorted:
        errors.append(
            f"skills/ directory set mismatch: expected {expected_sorted}, found {found}"
        )
    for skill_name in EXPECTED_SKILLS:
        skill_md = skills_dir / skill_name / "SKILL.md"
        if not skill_md.is_file():
            errors.append(f"Missing SKILL.md: skills/{skill_name}/SKILL.md")
            continue
        meta = parse_frontmatter(skill_md.read_text(encoding="utf-8"))
        if not meta:
            errors.append(f"Missing or malformed YAML frontmatter in skills/{skill_name}/SKILL.md")
            continue
        if meta.get("name") != skill_name:
            errors.append(
                f"skills/{skill_name}/SKILL.md frontmatter name '{meta.get('name')}' "
                f"does not match directory '{skill_name}'"
            )
        if not meta.get("description", "").strip():
            errors.append(
                f"skills/{skill_name}/SKILL.md frontmatter description must be non-empty"
            )


def validate_markdown_links(root: Path, errors: list[str]) -> None:
    template_root = (root / "template").resolve()
    for md_file in sorted(root.rglob("*.md")):
        if any(part in IGNORE_WALK_DIRS for part in md_file.parts):
            continue
        rel_md = md_file.relative_to(root).as_posix()
        resolved_md = md_file.resolve()
        in_template = template_root in resolved_md.parents
        content = md_file.read_text(encoding="utf-8")
        cleaned = strip_markdown_code(content)
        for line_no, line in enumerate(cleaned.splitlines(), start=1):
            for match in MD_LINK_RE.finditer(line):
                target = match.group(1).strip()
                if not target:
                    continue
                if target.startswith(("http://", "https://", "mailto:", "#")):
                    continue
                if "{{" in target or "<" in target or ">" in target or "verify-<app>" in target:
                    continue
                target_path = target.split("#", 1)[0].split("?", 1)[0].strip()
                if not target_path:
                    continue
                resolved = (resolved_md.parent / target_path).resolve()
                if in_template and template_root not in resolved.parents and resolved != template_root:
                    errors.append(
                        f"{rel_md}:{line_no}: template link escapes template/ root: {target}"
                    )
                    continue
                if not resolved.exists():
                    errors.append(
                        f"{rel_md}:{line_no}: broken relative Markdown link: {target}"
                    )


def validate_python_files(root: Path, errors: list[str]) -> None:
    required_scripts = (
        "scripts/init_project.py",
        "scripts/validate_template.py",
        "template/scripts/check_hygiene.py",
        "template/scripts/hygiene_comments.py",
        "evals/run_evals.py",
    )
    for rel in required_scripts:
        if not (root / rel).is_file():
            errors.append(f"Missing required Python script: {rel}")

    check_source_comments = None
    if (root / "template" / "scripts" / "hygiene_comments.py").is_file():
        try:
            check_source_comments = _load_comment_checker(root)
        except Exception as exc:
            errors.append(f"Failed to load hygiene_comments.py: {exc}")

    with tempfile.TemporaryDirectory() as tmpdir:
        for idx, py_file in enumerate(sorted(root.rglob("*.py"))):
            if any(part in IGNORE_WALK_DIRS for part in py_file.parts):
                continue
            rel = py_file.relative_to(root).as_posix()
            cfile = os.path.join(tmpdir, f"mod_{idx}.pyc")
            try:
                py_compile.compile(str(py_file), cfile=cfile, doraise=True)
            except py_compile.PyCompileError as exc:
                errors.append(f"{rel}: syntax/compile error: {exc}")
                continue
            text = py_file.read_text(encoding="utf-8")
            is_test = any(fnmatch.fnmatch(py_file.name, pat) for pat in TEST_FILE_PATTERNS)
            if not is_test:
                line_count = len(text.splitlines())
                if line_count > MAX_PYTHON_LINES:
                    errors.append(
                        f"{rel}: {line_count} lines exceeds limit {MAX_PYTHON_LINES}"
                    )
            if check_source_comments is not None:
                for item in check_source_comments(rel, ".py", text, "minimal-exceptions"):
                    errors.append(f"[{item['rule']}] {item['path']}:{item['line']}")


def validate_repo_hygiene(root: Path, errors: list[str]) -> None:
    if not (root / ".nstack-root").is_file():
        errors.append("Missing root marker file: .nstack-root")
    if (root / "profiles").exists():
        errors.append("Forbidden profiles/ directory found at repository root")
    if (root / ".codex").exists():
        errors.append("Forbidden .codex directory found at repository root")

    for dirpath, dirnames, filenames in os.walk(root):
        current = Path(dirpath)
        kept: list[str] = []
        for dname in sorted(dirnames):
            rel = (current / dname).relative_to(root).as_posix()
            if dname == ".codex":
                errors.append(f"Forbidden .codex directory found: {rel}")
                continue
            if dname.endswith("-work") or dname.endswith("-draft"):
                errors.append(f"Leftover temporary directory found: {rel}")
                continue
            if dname in IGNORE_WALK_DIRS:
                continue
            kept.append(dname)
        dirnames[:] = kept

        for fname in sorted(filenames):
            fpath = current / fname
            rel = fpath.relative_to(root).as_posix()
            try:
                raw = fpath.read_bytes()
            except OSError:
                continue
            if b"\x00" in raw[:4096]:
                continue
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                continue
            for line_no, line in enumerate(text.splitlines(), start=1):
                for rule_name, pattern in SECRET_RULES:
                    if pattern.search(line):
                        errors.append(
                            f"{rel}:{line_no}: potential hardcoded secret ({rule_name}); value redacted"
                        )


JSON_FENCE_RE = re.compile(r"```json\s*\n(.*?)\n```", re.DOTALL)
JSON_LD_RE = re.compile(r'<script\s+type="application/ld\+json"\s*>(.*?)</script>', re.DOTALL | re.IGNORECASE)
ANY_SCRIPT_RE = re.compile(r"<script\b([^>]*)>", re.IGNORECASE)
EXPECTED_SITE_FILES = (".nojekyll", "index.html", "robots.txt", "sitemap.xml", "zh-CN/index.html")
LEGACY_TEMPLATE_NAME = "-".join(("ai", "task", "template"))


def validate_bilingual_and_knowledge(root: Path, errors: list[str]) -> None:
    required_docs = (
        "README.md",
        "README.zh-CN.md",
        "docs/workflow-contract.md",
        "docs/workflow-contract.zh-CN.md",
        "template/.agents/knowledge/README.md",
    )
    for rel in required_docs:
        if not (root / rel).is_file():
            errors.append(f"Missing required document: {rel}")

    cross_links = (
        ("README.md", ("(README.zh-CN.md)", "(BOOTSTRAP.md)")),
        ("README.zh-CN.md", ("(README.md)", "(BOOTSTRAP.md)")),
        ("docs/workflow-contract.md", ("(workflow-contract.zh-CN.md)",)),
        ("docs/workflow-contract.zh-CN.md", ("(workflow-contract.md)",)),
    )
    for rel, needles in cross_links:
        doc = root / rel
        if not doc.is_file():
            continue
        text = doc.read_text(encoding="utf-8")
        for needle in needles:
            if needle not in text:
                errors.append(f"{rel}: missing required cross-link {needle}")

    for rel in ("README.md", "README.zh-CN.md"):
        doc = root / rel
        if not doc.is_file():
            continue
        text = doc.read_text(encoding="utf-8")
        checked_skills_json = False
        for match in JSON_FENCE_RE.finditer(text):
            block = match.group(1)
            if "setup-project" not in block:
                continue
            checked_skills_json = True
            try:
                parsed = json.loads(block)
            except json.JSONDecodeError as exc:
                errors.append(f"{rel}: invalid skills.json example: {exc}")
                continue
            if "sources" in parsed:
                errors.append(f"{rel}: skills.json example must use 'entries', not 'sources'")
            if not isinstance(parsed.get("entries"), list) or not parsed["entries"]:
                errors.append(f"{rel}: skills.json example must define non-empty 'entries' list")
        if not checked_skills_json:
            errors.append(f"{rel}: missing skills.json registration example with 'entries'")


def validate_evals(root: Path, errors: list[str]) -> None:
    evals_dir = root / "evals"
    if not (evals_dir / "README.md").is_file():
        errors.append("Missing required evals document: evals/README.md")
    cases_dir = evals_dir / "cases"
    if not cases_dir.is_dir():
        errors.append("Missing evals/cases/ directory")
        return
    case_files = sorted(cases_dir.glob("*.json"))
    if len(case_files) < 8:
        errors.append(f"evals/cases/ must contain at least 8 JSON cases, found {len(case_files)}")
    seen_ids: set[str] = set()
    for case_file in case_files:
        rel = case_file.relative_to(root).as_posix()
        try:
            data = json.loads(case_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"{rel}: invalid JSON: {exc}")
            continue
        if not isinstance(data, dict):
            errors.append(f"{rel}: case root must be a JSON object")
            continue
        for key in ("id", "title", "prompt", "assertions", "rubric"):
            if key not in data:
                errors.append(f"{rel}: missing required key '{key}'")
        cid = data.get("id")
        if not isinstance(cid, str) or not cid.strip():
            errors.append(f"{rel}: 'id' must be a non-empty string")
        else:
            if cid != case_file.stem:
                errors.append(f"{rel}: 'id' '{cid}' does not match filename stem '{case_file.stem}'")
            if cid in seen_ids:
                errors.append(f"{rel}: duplicate case id '{cid}'")
            seen_ids.add(cid)
        if not isinstance(data.get("assertions"), dict):
            errors.append(f"{rel}: 'assertions' must be a JSON object")
        rubric = data.get("rubric")
        if not isinstance(rubric, list) or not rubric or not all(isinstance(r, str) and r.strip() for r in rubric):
            errors.append(f"{rel}: 'rubric' must be a non-empty list of strings")


def validate_geo_assets(root: Path, errors: list[str]) -> None:
    required = (
        "llms.txt",
        ".github/workflows/pages.yml",
        *(f"site/{rel}" for rel in EXPECTED_SITE_FILES),
    )
    for rel in required:
        if not (root / rel).is_file():
            errors.append(f"Missing required GEO asset: {rel}")

    llms_path = root / "llms.txt"
    if llms_path.is_file():
        llms_text = llms_path.read_text(encoding="utf-8")
        for needle in ("WKlili/nstack", "README.md", "BOOTSTRAP.md"):
            if needle not in llms_text:
                errors.append(f"llms.txt: missing required reference '{needle}'")
        if LEGACY_TEMPLATE_NAME in llms_text.lower():
            errors.append("llms.txt: contains legacy template name")

    site_dir = root / "site"
    if site_dir.is_dir():
        found_site = sorted(
            p.relative_to(site_dir).as_posix()
            for p in site_dir.rglob("*")
            if p.is_file()
        )
        expected_site = sorted(EXPECTED_SITE_FILES)
        if found_site != expected_site:
            errors.append(
                f"site/ file set mismatch: expected {expected_site}, found {found_site}"
            )
        for rel in found_site:
            text = (site_dir / rel).read_text(encoding="utf-8")
            if LEGACY_TEMPLATE_NAME in text.lower():
                errors.append(f"site/{rel}: contains legacy template name")

    sitemap_path = site_dir / "sitemap.xml"
    if sitemap_path.is_file():
        try:
            ET.fromstring(sitemap_path.read_text(encoding="utf-8"))
        except ET.ParseError as exc:
            errors.append(f"site/sitemap.xml: invalid XML: {exc}")

    for html_rel in ("site/index.html", "site/zh-CN/index.html"):
        html_path = root / html_rel
        if not html_path.is_file():
            continue
        html_text = html_path.read_text(encoding="utf-8")
        for tag in ANY_SCRIPT_RE.finditer(html_text):
            if "application/ld+json" not in tag.group(1).lower():
                errors.append(f"{html_rel}: disallowed non-JSON-LD <script> tag")
        blocks = JSON_LD_RE.findall(html_text)
        if not blocks:
            errors.append(f"{html_rel}: missing application/ld+json script block")
        for idx, block in enumerate(blocks, start=1):
            try:
                json.loads(block)
            except json.JSONDecodeError as exc:
                errors.append(f"{html_rel}: invalid JSON-LD block #{idx}: {exc}")


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    errors: list[str] = []

    validate_plugin_json(root, errors)
    validate_skills(root, errors)
    validate_bilingual_and_knowledge(root, errors)
    validate_geo_assets(root, errors)
    validate_evals(root, errors)
    validate_markdown_links(root, errors)
    validate_python_files(root, errors)
    validate_repo_hygiene(root, errors)

    if errors:
        for err in errors:
            print(f"[validate_template] ERROR: {err}")
        print(f"[validate_template] FAIL ({len(errors)} errors)")
        return 1

    print("[validate_template] PASS (all checks succeeded)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
