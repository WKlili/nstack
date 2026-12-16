from __future__ import annotations

import re
from typing import Any

VALID_COMMENT_POLICIES = ("minimal-exceptions", "strict", "off")
JS_TS_EXTENSIONS = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"}
C_FAMILY_EXTENSIONS = {
    ".c", ".h", ".cc", ".cpp", ".cxx", ".hpp", ".hh",
    ".java", ".cs", ".swift", ".kt", ".kts", ".dart",
    ".zig", ".sol", ".php", ".scala", ".m", ".mm",
}
HASH_FAMILY_EXTENSIONS = {".sh", ".bash", ".zsh", ".rb", ".pl", ".r"}
DASH_FAMILY_EXTENSIONS = {".sql", ".lua"}
COMMENT_EXTENSIONS = (
    {".rs", ".go", ".py"} | JS_TS_EXTENSIONS | C_FAMILY_EXTENSIONS
    | HASH_FAMILY_EXTENSIONS | DASH_FAMILY_EXTENSIONS
)

URL_RE = re.compile(r"https?://\S+")
PY_CODING_RE = re.compile(r"coding[:=]\s*[-\w.]+")
RUST_ALLOW_RE = re.compile(r"#!?\s*\[\s*allow\s*\(")
SUPPRESSION_PATTERNS = (
    re.compile(r"(?i)\beslint-disable\b"),
    re.compile(r"(?i)@ts-(?:ignore|expect-error|nocheck)\b"),
    re.compile(r"(?i)(?:^|#)\s*noqa\b"),
    re.compile(r"(?i)(?:^|#)\s*type:\s*ignore\b"),
    re.compile(r"(?i)(?:^|//|/\*)\s*nolint\b"),
)
TODO_PREFIX_RE = re.compile(r"(?i)^(?:todo|fixme)\b")
REASON_CLEAN_RE = re.compile(r"[\s:;,\-\u2013\u2014()\[\]{}<>|/\\`'\"#*.]+")
JS_REGEX_KEYWORDS = {
    "return", "case", "throw", "in", "of", "typeof", "void",
    "delete", "new", "await", "yield", "else",
}
JS_REGEX_PREV_CHARS = set("([{:;,=!&|^~+-*%<>?")


def _is_ident(ch: str) -> bool:
    return ch.isalnum() or ch == "_"


def _strip_delimiters(raw: str, ext: str) -> str:
    s = raw.strip()
    if ext == ".py" or ext in HASH_FAMILY_EXTENSIONS:
        return s[1:].strip() if s.startswith("#") else s
    if s.startswith("/*"):
        return (s[2:-2] if s.endswith("*/") else s[2:]).strip()
    if ext in DASH_FAMILY_EXTENSIONS:
        if s.startswith("--[["):
            return (s[4:-2] if s.endswith("]]") else s[4:]).strip()
        if s.startswith("--"):
            return s[2:].strip()
    if s.startswith(("///", "//!")):
        return s[3:].strip()
    return s[2:].strip() if s.startswith("//") else s


def _is_suppression(raw: str) -> bool:
    return any(pat.search(raw) for pat in SUPPRESSION_PATTERNS)


def _is_minimal_exception(raw: str, line_no: int, is_multiline: bool, ext: str) -> bool:
    if (line_no == 1 and raw.startswith("#!")) or "SPDX-License-Identifier:" in raw:
        return True
    if is_multiline or "\n" in raw:
        return False
    body = _strip_delimiters(raw, ext)
    if any(k in body for k in ("prettier-ignore", "rustfmt::skip", "@jsxImportSource")) or raw.startswith("/// <reference"):
        return True
    if ext == ".py" and line_no in (1, 2) and PY_CODING_RE.search(body):
        return True
    if TODO_PREFIX_RE.match(body):
        return False
    if URL_RE.search(body):
        return len(REASON_CLEAN_RE.sub("", URL_RE.sub("", body))) >= 2
    return False


def _advance_escape(text: str, i: int, line: int) -> tuple[int, int]:
    n = len(text)
    if i + 1 < n and text[i + 1] == "\n":
        return i + 2, line + 1
    if i + 2 < n and text[i + 1] == "\r" and text[i + 2] == "\n":
        return i + 3, line + 1
    return i + 2, line


def _scan_line_comment(
    text: str, i: int, line: int, offset: int, comments: list[tuple[int, bool, str]]
) -> int:
    end = text.find("\n", i + offset)
    end = len(text) if end == -1 else end
    comments.append((line, False, text[i:end]))
    return end


def _scan_quoted(
    text: str, i: int, line: int, quote: str, *, allow_multiline: bool
) -> tuple[int, int]:
    n, i = len(text), i + 1
    while i < n:
        ch = text[i]
        if ch == "\\":
            i, line = _advance_escape(text, i, line)
        elif ch == "\n":
            line, i = line + 1, i + 1
            if not allow_multiline:
                break
        elif ch == quote:
            return i + 1, line
        else:
            i += 1
    return i, line


def _scan_sql_quoted(text: str, i: int, line: int, quote: str) -> tuple[int, int]:
    n, i = len(text), i + 1
    while i < n:
        ch = text[i]
        if ch == "\n":
            line, i = line + 1, i + 1
        elif ch == quote:
            if i + 1 < n and text[i + 1] == quote:
                i += 2
            else:
                return i + 1, line
        else:
            i += 1
    return i, line


def _scan_block_comment(
    text: str, i: int, line: int, *, nested: bool
) -> tuple[int, int, tuple[int, bool, str]]:
    start_i, start_line, n = i, line, len(text)
    i, depth = i + 2, 1
    while i < n and depth > 0:
        if text[i] == "\n":
            line, i = line + 1, i + 1
        elif nested and text.startswith("/*", i):
            depth, i = depth + 1, i + 2
        elif text.startswith("*/", i):
            depth, i = depth - 1, i + 2
        else:
            i += 1
    return i, line, (start_line, line > start_line, text[start_i:i])


def _scan_rust(text: str) -> tuple[list[tuple[int, bool, str]], list[int]]:
    comments: list[tuple[int, bool, str]] = []
    suppressions: list[int] = []
    i, n, line = 0, len(text), 1
    while i < n:
        ch = text[i]
        if ch == "\n":
            line, i = line + 1, i + 1
            continue
        prev_ident = i > 0 and _is_ident(text[i - 1])
        if not prev_ident and ch in ("r", "b", "c"):
            j = i + (1 if ch in ("b", "c") else 0)
            if j < n and text[j] == "r":
                j, hashes = j + 1, 0
                while j < n and text[j] == "#":
                    hashes, j = hashes + 1, j + 1
                if j < n and text[j] == '"':
                    closing = '"' + ("#" * hashes)
                    end = text.find(closing, j + 1)
                    if end == -1:
                        break
                    line += text[i : end + len(closing)].count("\n")
                    i = end + len(closing)
                    continue
        if ch == '"' or (not prev_ident and ch in ("b", "c") and text[i + 1 : i + 2] == '"'):
            i, line = _scan_quoted(text, i + (1 if ch in ("b", "c") else 0), line, '"', allow_multiline=True)
            continue
        if ch == "'" or (not prev_ident and ch == "b" and text[i + 1 : i + 2] == "'"):
            q = i + (1 if ch == "b" else 0)
            if q + 2 < n:
                if text[q + 1] == "\\" and q + 3 < n:
                    end_q = text.find("'", q + 3)
                    if end_q != -1 and end_q - q <= 12 and "\n" not in text[q:end_q]:
                        i = end_q + 1
                        continue
                elif text[q + 1] not in ("'", "\n") and text[q + 2] == "'":
                    i = q + 3
                    continue
        if ch == "#":
            m = RUST_ALLOW_RE.match(text, i)
            if m:
                suppressions.append(line)
                i = m.end()
                continue
        if text.startswith("//", i):
            i = _scan_line_comment(text, i, line, 2, comments)
        elif text.startswith("/*", i):
            i, line, rec = _scan_block_comment(text, i, line, nested=True)
            comments.append(rec)
        else:
            i += 1
    return comments, suppressions


def _scan_js_template(text: str, i: int, line: int) -> tuple[int, int, bool]:
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "\\":
            i, line = _advance_escape(text, i, line)
        elif ch == "\n":
            line, i = line + 1, i + 1
        elif text.startswith("${", i):
            return i + 2, line, True
        elif ch == "`":
            return i + 1, line, False
        else:
            i += 1
    return i, line, False


def _scan_js_ts(text: str) -> list[tuple[int, bool, str]]:
    comments: list[tuple[int, bool, str]] = []
    i, n, line = 0, len(text), 1
    tpl_stack: list[int] = []
    allow_regex = True
    while i < n:
        ch = text[i]
        if ch == "\n":
            line, i = line + 1, i + 1
            continue
        if ch in (" ", "\t", "\r"):
            i += 1
            continue
        if text.startswith("//", i):
            i = _scan_line_comment(text, i, line, 2, comments)
            continue
        if text.startswith("/*", i):
            i, line, rec = _scan_block_comment(text, i, line, nested=False)
            comments.append(rec)
            continue
        if ch in ("'", '"'):
            i, line = _scan_quoted(text, i, line, ch, allow_multiline=False)
            allow_regex = False
            continue
        if ch == "`":
            i, line, in_expr = _scan_js_template(text, i + 1, line)
            if in_expr:
                tpl_stack.append(0)
            allow_regex = in_expr
            continue
        if ch == "{" and tpl_stack:
            tpl_stack[-1] += 1
            allow_regex, i = True, i + 1
            continue
        if ch == "}" and tpl_stack:
            if tpl_stack[-1] == 0:
                tpl_stack.pop()
                i, line, in_expr = _scan_js_template(text, i + 1, line)
                if in_expr:
                    tpl_stack.append(0)
                allow_regex = in_expr
                continue
            tpl_stack[-1] -= 1
            allow_regex, i = True, i + 1
            continue
        if ch == "/" and allow_regex:
            j, in_cls, closed = i + 1, False, False
            while j < n and text[j] != "\n":
                if text[j] == "\\":
                    j += 2
                    continue
                if text[j] == "[":
                    in_cls = True
                elif text[j] == "]":
                    in_cls = False
                elif text[j] == "/" and not in_cls:
                    j += 1
                    while j < n and text[j].isalpha():
                        j += 1
                    closed = True
                    break
                j += 1
            if closed:
                i, allow_regex = j, False
                continue
        if _is_ident(ch) or ch == "$":
            w, i = i, i + 1
            while i < n and (_is_ident(text[i]) or text[i] == "$"):
                i += 1
            allow_regex = text[w:i] in JS_REGEX_KEYWORDS
            continue
        allow_regex = ch in JS_REGEX_PREV_CHARS
        i += 1
    return comments


def _scan_c_style(text: str, *, allow_backtick: bool = False) -> list[tuple[int, bool, str]]:
    comments: list[tuple[int, bool, str]] = []
    i, n, line = 0, len(text), 1
    while i < n:
        ch = text[i]
        if ch == "\n":
            line, i = line + 1, i + 1
        elif allow_backtick and ch == "`":
            end = text.find("`", i + 1)
            if end == -1:
                break
            line += text[i : end + 1].count("\n")
            i = end + 1
        elif not allow_backtick and ch == "'" and i > 0 and text[i - 1].isdigit():
            i += 1
        elif ch in ('"', "'"):
            i, line = _scan_quoted(text, i, line, ch, allow_multiline=False)
        elif text.startswith("//", i):
            i = _scan_line_comment(text, i, line, 2, comments)
        elif text.startswith("/*", i):
            i, line, rec = _scan_block_comment(text, i, line, nested=False)
            comments.append(rec)
        else:
            i += 1
    return comments


def _scan_hash_style(
    text: str, *, triple_quotes: bool, is_shell: bool
) -> list[tuple[int, bool, str]]:
    comments: list[tuple[int, bool, str]] = []
    i, n, line = 0, len(text), 1
    while i < n:
        ch = text[i]
        if ch == "\n":
            line, i = line + 1, i + 1
        elif ch in ("'", '"'):
            if triple_quotes and text[i : i + 3] in ("'''", '"""'):
                delim, i = text[i : i + 3], i + 3
                while i < n:
                    if text[i] == "\\":
                        i, line = _advance_escape(text, i, line)
                    elif text[i : i + 3] == delim:
                        i += 3
                        break
                    else:
                        if text[i] == "\n":
                            line += 1
                        i += 1
            else:
                i, line = _scan_quoted(text, i, line, ch, allow_multiline=False)
        elif ch == "#":
            if is_shell and i > 0 and text[i - 1] not in " \t\r\n;|&()":
                i += 1
            else:
                i = _scan_line_comment(text, i, line, 1, comments)
        else:
            i += 1
    return comments


def _scan_dash_style(text: str, ext: str) -> list[tuple[int, bool, str]]:
    comments: list[tuple[int, bool, str]] = []
    i, n, line = 0, len(text), 1
    while i < n:
        ch = text[i]
        if ch == "\n":
            line, i = line + 1, i + 1
        elif ch in ("'", '"'):
            if ext == ".sql":
                i, line = _scan_sql_quoted(text, i, line, ch)
            else:
                i, line = _scan_quoted(text, i, line, ch, allow_multiline=False)
        elif text.startswith("--", i):
            if ext == ".lua" and text.startswith("--[[", i):
                start_i, start_line = i, line
                end = text.find("]]", i + 4)
                end_i = n if end == -1 else end + 2
                line += text[start_i:end_i].count("\n")
                comments.append((start_line, line > start_line, text[start_i:end_i]))
                i = end_i
            else:
                i = _scan_line_comment(text, i, line, 2, comments)
        elif text.startswith("/*", i):
            i, line, rec = _scan_block_comment(text, i, line, nested=False)
            comments.append(rec)
        else:
            i += 1
    return comments


def check_source_comments(
    rel_path: str, ext: str, text: str, policy: str
) -> list[dict[str, Any]]:
    ext = ext.lower()
    if policy == "off" or ext not in COMMENT_EXTENSIONS:
        return []
    code_suppressions: list[int] = []
    if ext == ".rs":
        comments, code_suppressions = _scan_rust(text)
    elif ext == ".go":
        comments = _scan_c_style(text, allow_backtick=True)
    elif ext == ".py":
        comments = _scan_hash_style(text, triple_quotes=True, is_shell=False)
    elif ext in JS_TS_EXTENSIONS:
        comments = _scan_js_ts(text)
    elif ext in C_FAMILY_EXTENSIONS:
        comments = _scan_c_style(text, allow_backtick=False)
    elif ext in HASH_FAMILY_EXTENSIONS:
        comments = _scan_hash_style(
            text, triple_quotes=False, is_shell=ext in (".sh", ".bash", ".zsh")
        )
    else:
        comments = _scan_dash_style(text, ext)

    findings: list[tuple[int, str]] = [(ln, "forbidden-suppression") for ln in code_suppressions]
    for line_no, is_multiline, raw in comments:
        if _is_suppression(raw):
            findings.append((line_no, "forbidden-suppression"))
        elif policy == "strict":
            if not (line_no == 1 and raw.startswith("#!")):
                findings.append((line_no, "forbidden-comment"))
        elif not _is_minimal_exception(raw, line_no, is_multiline, ext):
            findings.append((line_no, "forbidden-comment"))

    findings.sort(key=lambda item: (item[0], item[1]))
    return [
        {"rule": rule, "path": rel_path, "line": line_no, "message": rule}
        for line_no, rule in findings
    ]
