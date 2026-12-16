#!/usr/bin/env python3
"""Zero-dependency repository hygiene checker driven by .agents/project.yaml."""

from __future__ import annotations

import argparse
import datetime
import fnmatch
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from hygiene_comments import COMMENT_EXTENSIONS, VALID_COMMENT_POLICIES, check_source_comments

SOURCE_EXTENSIONS = COMMENT_EXTENSIONS
NON_SOURCE_EXTENSIONS = {
    ".md", ".markdown", ".txt", ".json", ".jsonc", ".yaml", ".yml", ".toml",
    ".lock", ".xml", ".html", ".htm", ".css", ".scss", ".sass", ".less",
    ".svg", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf",
    ".woff", ".woff2", ".ttf", ".eot", ".otf", ".csv", ".tsv", ".env",
    ".example", ".sample", ".gitkeep", ".gitignore", ".dockerignore",
    ".gitattributes", ".editorconfig", ".prettierrc", ".npmrc", ".nvmrc",
    ".map", ".wasm", ".doc", ".docx", ".xls", ".xlsx", ".zip", ".tar",
    ".gz", ".sum", ".mod", ".cfg", ".ini", ".conf", ".log",
    ".sqlite", ".sqlite3", ".db",
}
TEST_FILE_PATTERNS = ("*_test.*", "*.test.*", "*.spec.*", "*_tests.*", "test_*.py")
DEFAULT_IGNORE_DIRS = [
    ".git", "node_modules", "target", "dist", "build", ".venv", "__pycache__", "test-results",
]
SECRET_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("aws-access-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github-token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("api-secret-key", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
    ("private-key-header", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
]
PLACEHOLDER_MARKERS = (
    "YOUR_", "REPLACE_ME", "CHANGE_ME", "PLACEHOLDER", "<YOUR", "EXAMPLE_KEY",
)
MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
INLINE_CODE_RE = re.compile(r"(`+).*?\1")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
HTTP_URL_RE = re.compile(r"^https?://\S+$")
KNOWLEDGE_REQUIRED_KEYS = ("topic", "dependency", "version", "verified_at", "ttl_days", "source")


def _strip_inline_comment(raw: str) -> str:
    in_single = in_double = escaped = False
    for idx, ch in enumerate(raw):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_double:
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            if idx == 0 or raw[idx - 1].isspace():
                return raw[:idx].rstrip()
    return raw.strip()


def _parse_scalar(raw: str) -> Any:
    val = _strip_inline_comment(raw)
    if not val:
        return ""
    if val.startswith("[") and val.endswith("]"):
        inner = val[1:-1].strip()
        if not inner:
            return []
        items: list[str] = []
        for part in inner.split(","):
            item = part.strip()
            if len(item) >= 2 and item[0] == item[-1] and item[0] in ("'", '"'):
                item = item[1:-1]
            if item:
                items.append(item)
        return items
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
        inner = val[1:-1]
        return inner.replace('\\"', '"').replace("\\\\", "\\") if val[0] == '"' else inner
    lower = val.lower()
    if lower == "true":
        return True
    if lower == "false":
        return False
    return int(val) if re.fullmatch(r"-?\d+", val) else val


def parse_simple_yaml(text: str) -> dict[str, dict[str, Any]]:
    data: dict[str, dict[str, Any]] = {}
    section: str | None = None
    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if not raw_line[0].isspace():
            if not stripped.endswith(":"):
                raise ValueError(f"Line {line_no}: expected top-level section ending with ':'")
            section = stripped[:-1].strip()
            data.setdefault(section, {})
            continue
        if section is None:
            raise ValueError(f"Line {line_no}: key-value found before any section")
        if ":" not in stripped:
            raise ValueError(f"Line {line_no}: expected 'key: value'")
        key, raw_val = stripped.split(":", 1)
        data[section][key.strip()] = _parse_scalar(raw_val)
    return data


def is_binary_file(path: Path) -> bool:
    try:
        with path.open("rb") as fh:
            return b"\x00" in fh.read(4096)
    except OSError:
        return True


def is_test_source(path: Path) -> bool:
    return any(fnmatch.fnmatch(path.name, pat) for pat in TEST_FILE_PATTERNS)


def strip_markdown_code(text: str) -> str:
    out: list[str] = []
    in_fence = False
    fence_char = ""
    for line in text.splitlines():
        s = line.lstrip()
        if not in_fence and (s.startswith("```") or s.startswith("~~~")):
            in_fence, fence_char = True, s[:3]
            out.append("")
            continue
        if in_fence:
            if s.startswith(fence_char):
                in_fence = False
            out.append("")
            continue
        out.append(INLINE_CODE_RE.sub("", line))
    return "\n".join(out)


def parse_frontmatter(text: str) -> dict[str, str] | None:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    end_idx = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end_idx is None:
        return None
    meta: dict[str, str] = {}
    for line in lines[1:end_idx]:
        s = line.strip()
        if s and not s.startswith("#") and ":" in s:
            k, v = s.split(":", 1)
            meta[k.strip()] = v.strip().strip('"').strip("'")
    return meta


def _v(rule: str, path: str, line: int, message: str) -> dict[str, Any]:
    return {"rule": rule, "path": path, "line": line, "message": message}


def check_markdown_links(root: Path, md_path: Path, violations: list[dict[str, Any]]) -> None:
    rel_md = md_path.relative_to(root).as_posix()
    try:
        content = md_path.read_text(encoding="utf-8")
    except OSError as exc:
        violations.append(_v("read-error", rel_md, 1, str(exc)))
        return
    for line_no, line in enumerate(strip_markdown_code(content).splitlines(), start=1):
        for match in MD_LINK_RE.finditer(line):
            target = match.group(1).strip()
            if not target or target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            if "{{" in target or "<" in target or ">" in target or "verify-<app>" in target:
                continue
            target_path = target.split("#", 1)[0].split("?", 1)[0].strip()
            if target_path and not (md_path.parent / target_path).resolve().exists():
                violations.append(_v("broken-link", rel_md, line_no, f"Relative link target does not exist: {target}"))


def parse_iso_date(raw: str) -> datetime.date:
    if not DATE_RE.match(raw):
        raise ValueError(f"Expected YYYY-MM-DD date, got '{raw}'")
    return datetime.date.fromisoformat(raw)


def _validate_knowledge_meta(meta: dict[str, str] | None) -> tuple[str | None, datetime.date | None, int | None]:
    if not meta:
        return "Knowledge file must have valid YAML frontmatter", None, None
    missing = [k for k in KNOWLEDGE_REQUIRED_KEYS if not meta.get(k, "").strip()]
    if missing:
        return f"Knowledge frontmatter missing required keys: {', '.join(missing)}", None, None
    verified_raw = meta["verified_at"].strip()
    try:
        verified_date = parse_iso_date(verified_raw)
    except ValueError:
        return f"Invalid verified_at date '{verified_raw}'; expected YYYY-MM-DD", None, None
    ttl_raw = meta["ttl_days"].strip()
    if not re.fullmatch(r"\d+", ttl_raw) or int(ttl_raw) <= 0:
        return f"Invalid ttl_days '{ttl_raw}'; expected positive integer", None, None
    source_raw = meta["source"].strip()
    if not HTTP_URL_RE.match(source_raw):
        return f"Invalid source '{source_raw}'; expected http:// or https:// URL", None, None
    return None, verified_date, int(ttl_raw)


def check_knowledge_cache(
    root: Path,
    max_knowledge_kb: int,
    today: datetime.date,
    violations: list[dict[str, Any]],
    stale_knowledge: list[dict[str, Any]],
) -> None:
    kdir = root / ".agents" / "knowledge"
    if not kdir.is_dir():
        return
    if (kdir / "README.md").is_file():
        check_markdown_links(root, kdir / "README.md", violations)
    for md_path in sorted(kdir.rglob("*.md")):
        if md_path.name == "README.md":
            continue
        rel_k = md_path.relative_to(root).as_posix()
        size_bytes = md_path.stat().st_size
        if size_bytes > max_knowledge_kb * 1024:
            msg = f"Knowledge file size {size_bytes / 1024:.1f}KB exceeds limit {max_knowledge_kb}KB"
            violations.append(_v("knowledge-too-large", rel_k, 0, msg))
        try:
            content = md_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            violations.append(_v("read-error", rel_k, 1, str(exc)))
            continue
        meta = parse_frontmatter(content)
        err, verified_date, ttl_int = _validate_knowledge_meta(meta)
        if err or verified_date is None or ttl_int is None or meta is None:
            violations.append(_v("invalid-knowledge", rel_k, 1, err or "Invalid knowledge frontmatter"))
            continue
        age_days = (today - verified_date).days
        if age_days > ttl_int:
            stale_knowledge.append(
                {
                    "path": rel_k,
                    "verified_at": meta["verified_at"].strip(),
                    "ttl_days": ttl_int,
                    "age_days": age_days,
                }
            )


def run_checks(
    root: Path, *, today: datetime.date | None = None
) -> tuple[list[dict[str, Any]], list[str], list[dict[str, Any]]]:
    violations: list[dict[str, Any]] = []
    unscanned: set[str] = set()
    stale_knowledge: list[dict[str, Any]] = []
    check_date = today if today is not None else datetime.date.today()
    config_path = root / ".agents" / "project.yaml"
    if not config_path.is_file():
        return ([_v("missing-config", ".agents/project.yaml", 1, "Required configuration file .agents/project.yaml is missing.")], [], [])
    try:
        config = parse_simple_yaml(config_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return ([_v("invalid-config", ".agents/project.yaml", 1, f"Failed to parse .agents/project.yaml: {exc}")], [], [])

    hygiene = config.get("hygiene", {})
    max_file_lines = int(hygiene.get("max_file_lines", 500))
    max_doc_kb = int(hygiene.get("max_doc_kb", 24))
    max_knowledge_kb = int(hygiene.get("max_knowledge_kb", 4))
    comment_policy = hygiene.get("comment_policy", "minimal-exceptions")
    if not isinstance(comment_policy, str) or comment_policy not in VALID_COMMENT_POLICIES:
        msg = f"Invalid hygiene.comment_policy '{comment_policy}'; expected one of: {', '.join(VALID_COMMENT_POLICIES)}"
        return ([_v("invalid-config", ".agents/project.yaml", 1, msg)], [], [])

    check_secrets = bool(hygiene.get("check_secrets", True))
    check_temp_dirs = bool(hygiene.get("check_temp_dirs", True))
    ignore_dirs = set(hygiene.get("ignore_dirs", DEFAULT_IGNORE_DIRS))

    for dirpath, dirnames, filenames in os.walk(root):
        current = Path(dirpath)
        kept_dirs: list[str] = []
        for dname in sorted(dirnames):
            if check_temp_dirs and (dname.endswith("-work") or dname.endswith("-draft")):
                rel = (current / dname).relative_to(root).as_posix()
                violations.append(_v("temp-dir", rel, 0, f"Leftover temporary directory detected: {rel}"))
                continue
            if dname not in ignore_dirs:
                kept_dirs.append(dname)
        dirnames[:] = kept_dirs

        for fname in sorted(filenames):
            fpath = current / fname
            rel_path = fpath.relative_to(root).as_posix()

            if (
                rel_path.startswith("docs/")
                and not rel_path.startswith("docs/issues/archived/")
                and fpath.suffix.lower() == ".md"
            ):
                size_bytes = fpath.stat().st_size
                if size_bytes > max_doc_kb * 1024:
                    msg = f"Markdown doc size {size_bytes / 1024:.1f}KB exceeds limit {max_doc_kb}KB"
                    violations.append(_v("max-doc-kb", rel_path, 0, msg))

            if is_binary_file(fpath):
                continue
            try:
                text = fpath.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue

            if check_secrets and fname != ".env.example":
                for line_no, line in enumerate(text.splitlines(), start=1):
                    upper_line = line.upper()
                    if any(marker in upper_line for marker in PLACEHOLDER_MARKERS):
                        continue
                    for rule_name, pattern in SECRET_RULES:
                        if pattern.search(line):
                            msg = f"Potential secret detected ({rule_name}); value redacted"
                            violations.append(_v(f"secret-{rule_name}", rel_path, line_no, msg))

            ext = fpath.suffix.lower()
            if ext in SOURCE_EXTENSIONS:
                if not is_test_source(fpath):
                    line_count = len(text.splitlines())
                    if line_count > max_file_lines:
                        msg = f"Source file has {line_count} lines, exceeding limit {max_file_lines}"
                        violations.append(_v("max-file-lines", rel_path, line_count, msg))
                violations.extend(check_source_comments(rel_path, ext, text, comment_policy))
            elif ext and not fname.startswith(".") and ext not in NON_SOURCE_EXTENSIONS:
                unscanned.add(ext)

    for top_doc in ("AGENTS.md", "README.md"):
        doc_path = root / top_doc
        if doc_path.is_file():
            check_markdown_links(root, doc_path, violations)

    skills_dir = root / ".agents" / "skills"
    if skills_dir.is_dir():
        for skill_md in sorted(skills_dir.glob("*/SKILL.md")):
            rel_skill = skill_md.relative_to(root).as_posix()
            check_markdown_links(root, skill_md, violations)
            meta = parse_frontmatter(skill_md.read_text(encoding="utf-8"))
            if not meta or not meta.get("name") or not meta.get("description"):
                msg = "SKILL.md must have YAML frontmatter with non-empty name and description"
                violations.append(_v("skill-frontmatter", rel_skill, 1, msg))

    check_knowledge_cache(root, max_knowledge_kb, check_date, violations, stale_knowledge)
    return violations, sorted(unscanned), stale_knowledge


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run repository hygiene checks.")
    parser.add_argument("--root", default=".", help="Repository root directory (default: current directory).")
    parser.add_argument("--today", help="Override current date (YYYY-MM-DD) for deterministic TTL checks.")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Output machine-readable JSON.")
    args = parser.parse_args(argv)
    today_override: datetime.date | None = None
    if args.today is not None:
        try:
            today_override = parse_iso_date(args.today)
        except ValueError:
            parser.error(f"Invalid --today value '{args.today}'; expected YYYY-MM-DD.")
    root = Path(args.root).resolve()

    violations, unscanned_extensions, stale_knowledge = run_checks(root, today=today_override)
    ok = len(violations) == 0

    if args.as_json:
        print(
            json.dumps(
                {
                    "ok": ok,
                    "root": str(root),
                    "violations": violations,
                    "unscanned_extensions": unscanned_extensions,
                    "stale_knowledge": stale_knowledge,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        if ok:
            print("[check_hygiene] PASS (0 violations)")
        else:
            for item in violations:
                loc = f"{item['path']}:{item['line']}" if item["line"] else item["path"]
                if item["rule"] in ("forbidden-comment", "forbidden-suppression"):
                    print(f"[{item['rule']}] {loc}")
                else:
                    print(f"[{item['rule']}] {loc}: {item['message']}")
            print(f"[check_hygiene] FAIL ({len(violations)} violations)")
        if unscanned_extensions:
            print(
                "NOTE: unscanned extensions (review manually via issue-reviewer): "
                + ", ".join(unscanned_extensions)
            )
        for item in stale_knowledge:
            print(
                f"NOTE: stale knowledge (lazy-refresh on next use): "
                f"{item['path']} (verified {item['verified_at']}, ttl {item['ttl_days']}d)"
            )
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
