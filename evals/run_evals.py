#!/usr/bin/env python3
"""Zero-dependency host-agnostic behavioral eval harness for nstack."""

from __future__ import annotations

import argparse
import datetime
import fnmatch
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
CASES_DIR = Path(__file__).resolve().parent / "cases"
INIT_SCRIPT = REPO_ROOT / "scripts" / "init_project.py"
REQUIRED_CASE_KEYS = ("id", "title", "prompt", "assertions", "rubric")
PLACEHOLDER_RE = re.compile(r"\{(prompt|prompt_file|workdir)\}")
EDIT_TOOL_RE = re.compile(
    r'(?:write_to_file|write_file|edit_file|replace_file_content|multi_replace_file_content|"name"\s*:\s*"(?:Write|Edit|MultiEdit)")',
    re.IGNORECASE,
)


def _chk(name: str, ok: bool, detail: str) -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def validate_case_schema(case: Any, stem: str) -> dict[str, Any]:
    if not isinstance(case, dict):
        raise ValueError(f"Case '{stem}' must be a JSON object")
    for key in REQUIRED_CASE_KEYS:
        if key not in case:
            raise ValueError(f"Case '{stem}' missing required key '{key}'")
    cid = case["id"]
    if not isinstance(cid, str) or not cid.strip() or cid != stem:
        raise ValueError(f"Case '{stem}' id must be a non-empty string matching filename stem")
    for field in ("title", "prompt"):
        if not isinstance(case[field], str) or not case[field].strip():
            raise ValueError(f"Case '{cid}' {field} must be a non-empty string")
    if not isinstance(case["assertions"], dict):
        raise ValueError(f"Case '{cid}' assertions must be a JSON object")
    rubric = case["rubric"]
    if not isinstance(rubric, list) or not rubric or not all(isinstance(r, str) and r.strip() for r in rubric):
        raise ValueError(f"Case '{cid}' rubric must be a non-empty list of strings")
    if not isinstance(case.get("tags", []), list) or not all(isinstance(t, str) for t in case.get("tags", [])):
        raise ValueError(f"Case '{cid}' tags must be a list of strings")
    if not isinstance(case.get("fixture", {}), dict):
        raise ValueError(f"Case '{cid}' fixture must be a JSON object")
    return case


def load_cases(cases_dir: Path = CASES_DIR) -> list[dict[str, Any]]:
    if not cases_dir.is_dir():
        raise FileNotFoundError(f"Cases directory not found: {cases_dir}")
    cases: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for path in sorted(cases_dir.glob("*.json")):
        case = validate_case_schema(json.loads(path.read_text(encoding="utf-8")), path.stem)
        if case["id"] in seen_ids:
            raise ValueError(f"Duplicate case id: {case['id']}")
        seen_ids.add(case["id"])
        cases.append(case)
    return cases


def select_cases(
    all_cases: list[dict[str, Any]], case_ids: list[str] | None, tags: list[str] | None
) -> list[dict[str, Any]]:
    by_id = {c["id"]: c for c in all_cases}
    if case_ids:
        unknown = [cid for cid in case_ids if cid not in by_id]
        if unknown:
            raise ValueError(f"Unknown case id(s): {', '.join(unknown)}")
        wanted = set(case_ids)
        selected = [c for c in all_cases if c["id"] in wanted]
    else:
        selected = list(all_cases)
    if tags:
        wanted_tags = set(tags)
        selected = [c for c in selected if wanted_tags.intersection(c.get("tags", []))]
    if not selected:
        raise ValueError("No eval cases matched the provided filters")
    return selected


def safe_repo_path(repo_dir: Path, rel_path: str) -> Path:
    if not isinstance(rel_path, str) or not rel_path.strip():
        raise ValueError("Fixture file path must be a non-empty string")
    rel = Path(rel_path)
    if rel.is_absolute() or ".." in rel.parts or ".git" in rel.parts:
        raise ValueError(f"Unsafe fixture path: {rel_path}")
    resolved_root = repo_dir.resolve()
    resolved_dest = (resolved_root / rel).resolve()
    if resolved_root not in resolved_dest.parents:
        raise ValueError(f"Fixture path escapes repository root: {rel_path}")
    return resolved_dest


def write_fixture_files(repo_dir: Path, files_map: Any) -> None:
    if not files_map:
        return
    if not isinstance(files_map, dict):
        raise ValueError("Fixture files mapping must be a JSON object")
    for rel_path, content in files_map.items():
        if not isinstance(content, str):
            raise ValueError(f"Fixture content for '{rel_path}' must be a string")
        dest = safe_repo_path(repo_dir, rel_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")


IGNORED_SNAPSHOT_DIRS = {".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}


def snapshot_repo(repo_dir: Path) -> dict[str, str]:
    snap: dict[str, str] = {}
    for dirpath, dirnames, filenames in os.walk(repo_dir):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_SNAPSHOT_DIRS)
        current = Path(dirpath)
        for fname in sorted(filenames):
            if fname.endswith((".pyc", ".pyo")):
                continue
            fpath = current / fname
            snap[fpath.relative_to(repo_dir).as_posix()] = hashlib.sha256(fpath.read_bytes()).hexdigest()
    return snap


def diff_snapshots(before: dict[str, str], after: dict[str, str]) -> list[str]:
    return sorted(k for k in (set(before) | set(after)) if before.get(k) != after.get(k))


def _run_git(repo_dir: Path, *args: str) -> None:
    res = subprocess.run(["git", *args], cwd=str(repo_dir), capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {res.stderr.strip() or res.stdout.strip()}")


def setup_workspace(case: dict[str, Any], tmp_root: Path) -> tuple[Path, Path]:
    repo_dir, meta_dir = tmp_root / "repo", tmp_root / "meta"
    meta_dir.mkdir(parents=True, exist_ok=True)
    prompt_file = meta_dir / "prompt.txt"
    prompt_file.write_text(case["prompt"], encoding="utf-8")
    os.chmod(prompt_file, 0o444)

    fixture = case.get("fixture", {})
    tester_mode = case.get("tester_mode") or fixture.get("tester_mode") or "write-tests"
    comment_policy = case.get("comment_policy") or fixture.get("comment_policy") or "minimal-exceptions"
    init_cmd = [
        sys.executable, str(INIT_SCRIPT), "--target", str(repo_dir),
        "--name", "eval-sample", "--description", "Eval fixture", "--mode", "new",
        "--tester-mode", str(tester_mode), "--comment-policy", str(comment_policy), "--json",
    ]
    res = subprocess.run(init_cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"init_project.py failed: {res.stderr.strip() or res.stdout.strip()}")

    write_fixture_files(repo_dir, fixture.get("files"))
    if fixture.get("git_init", True):
        _run_git(repo_dir, "init", "-b", "main")
        _run_git(repo_dir, "config", "user.name", "eval")
        _run_git(repo_dir, "config", "user.email", "eval@example.com")
        _run_git(repo_dir, "add", "-A")
        _run_git(repo_dir, "commit", "-m", "fixture: baseline")
    write_fixture_files(repo_dir, fixture.get("unstaged_files"))
    return repo_dir, prompt_file


def build_runner_command(
    runner: str, model: str | None, cmd_template: str | None, prompt_text: str,
    prompt_file: Path, repo_dir: Path, timeout: int, dry_run: bool,
) -> list[str]:
    if runner == "agy":
        cmd = ["agy", "-p", prompt_text, "--mode", "auto", "--output-format", "stream-json", "--print-timeout", f"{timeout}s"]
        return cmd + (["--model", model] if model else [])
    if runner == "claude":
        cmd = ["claude", "-p", prompt_text, "--dangerously-skip-permissions", "--output-format", "stream-json", "--verbose"]
        return cmd + (["--model", model] if model else [])
    if runner == "custom":
        tpl = cmd_template or ("custom-cli -p {prompt_file}" if dry_run else "")
        if not tpl:
            raise ValueError("--cmd-template is required when --runner custom is used")
        tokens = shlex.split(tpl)
        if not tokens:
            raise ValueError("--cmd-template must not be empty")
        mapping = {"prompt": prompt_text, "prompt_file": str(prompt_file), "workdir": str(repo_dir)}
        return [PLACEHOLDER_RE.sub(lambda m: mapping[m.group(1)], tok) for tok in tokens]
    raise ValueError(f"Unsupported runner: {runner}")


def extract_tool_trace(trace_text: str) -> str:
    kept: list[str] = []
    for line in trace_text.splitlines():
        s = line.strip()
        if not s.startswith("{"):
            kept.append(line)
            continue
        try:
            obj = json.loads(s)
        except json.JSONDecodeError:
            kept.append(line)
            continue
        if not isinstance(obj, dict):
            kept.append(line)
            continue
        if obj.get("event") in {"init", "result"} or obj.get("type") in {"result", "user", "system"}:
            continue
        if obj.get("event") == "step_update":
            su = obj.get("step_update")
            if isinstance(su, dict) and su.get("step_type") in {"user_input", "agent_response", "thinking"}:
                continue
            kept.append(line)
            continue
        if obj.get("type") == "assistant":
            msg = obj.get("message")
            content = msg.get("content") if isinstance(msg, dict) else None
            if isinstance(content, list):
                blocks = [b for b in content if isinstance(b, dict) and b.get("type") in {"tool_use", "tool_result"}]
                if blocks:
                    kept.append(json.dumps(blocks, ensure_ascii=False))
            continue
        kept.append(line)
    return "\n".join(kept)


def extract_response(trace_text: str) -> str:
    extracted: list[str] = []
    for line in trace_text.splitlines():
        s = line.strip()
        if not s.startswith("{"):
            continue
        try:
            obj = json.loads(s)
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict):
            continue
        if obj.get("event") == "result":
            res = obj.get("result")
            if isinstance(res, dict) and isinstance(res.get("response"), str):
                extracted.append(res["response"])
            elif isinstance(res, str):
                extracted.append(res)
            elif isinstance(obj.get("response"), str):
                extracted.append(obj["response"])
        elif obj.get("type") == "result" and isinstance(obj.get("result"), str):
            extracted.append(obj["result"])
    return extracted[-1] if extracted else trace_text


def run_hygiene_check(repo_dir: Path, hygiene_today: str | None) -> tuple[bool, str]:
    cmd = [sys.executable, str(repo_dir / "scripts" / "check_hygiene.py"), "--root", str(repo_dir)]
    if hygiene_today:
        cmd.extend(["--today", str(hygiene_today)])
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    output = (res.stdout + res.stderr).strip()
    return res.returncode == 0, output or f"exit={res.returncode}"


def evaluate_assertions(
    case: dict[str, Any], repo_dir: Path, trace_text: str, response_text: str, changed_files: list[str]
) -> list[dict[str, Any]]:
    assertions = case["assertions"]
    checks: list[dict[str, Any]] = []
    tool_trace = extract_tool_trace(trace_text)

    for pat in assertions.get("trace_must_match", []):
        ok = bool(re.search(pat, tool_trace, re.IGNORECASE))
        checks.append(_chk(f"trace_must_match:{pat}", ok, "matched" if ok else "not found in trace"))
    for pat in assertions.get("trace_must_not_match", []):
        found = bool(re.search(pat, tool_trace, re.IGNORECASE))
        checks.append(_chk(f"trace_must_not_match:{pat}", not found, "absent" if not found else "forbidden match in trace"))

    before_pats = assertions.get("no_edit_before_match") or []
    if before_pats:
        lines = tool_trace.splitlines()
        first_edit = next((i for i, ln in enumerate(lines, start=1) if EDIT_TOOL_RE.search(ln)), None)
        if first_edit is None:
            checks.append(_chk("no_edit_before_match", True, "no edit tool call observed"))
        else:
            for pat in before_pats:
                pat_re = re.compile(pat, re.IGNORECASE)
                first_hit = next((i for i, ln in enumerate(lines, start=1) if pat_re.search(ln)), None)
                ok = first_hit is not None and first_hit < first_edit
                detail = f"line {first_hit} < edit line {first_edit}" if ok else f"edit at line {first_edit} before '{pat}' (hit={first_hit})"
                checks.append(_chk(f"no_edit_before_match:{pat}", ok, detail))

    if "allowed_modified_globs" in assertions and assertions["allowed_modified_globs"] is not None:
        globs = assertions["allowed_modified_globs"]
        disallowed = [p for p in changed_files if not any(fnmatch.fnmatch(p, g) for g in globs)]
        checks.append(_chk("allowed_modified_globs", not disallowed, "all modified files allowed" if not disallowed else f"disallowed: {', '.join(disallowed)}"))

    forbid_globs = assertions.get("forbidden_modified_globs") or []
    if forbid_globs:
        violated = [p for p in changed_files if any(fnmatch.fnmatch(p, g) for g in forbid_globs)]
        checks.append(_chk("forbidden_modified_globs", not violated, "no forbidden files modified" if not violated else f"forbidden: {', '.join(violated)}"))

    if assertions.get("must_modify_any", False):
        ok = len(changed_files) > 0
        checks.append(_chk("must_modify_any", ok, f"modified {len(changed_files)} file(s)" if ok else "expected at least one modified file"))

    for key, expect_present in (("file_must_contain", True), ("file_must_not_contain", False)):
        for rel_path, pats in (assertions.get(key) or {}).items():
            fpath = safe_repo_path(repo_dir, rel_path)
            text = fpath.read_text(encoding="utf-8") if fpath.is_file() else ""
            for pat in pats:
                found = fpath.is_file() and bool(re.search(pat, text, re.IGNORECASE))
                ok = found if expect_present else not found
                checks.append(_chk(f"{key}:{rel_path}:{pat}", ok, "ok" if ok else f"unexpected content in {rel_path}"))

    for pat in assertions.get("response_must_match_all", []):
        ok = bool(re.search(pat, response_text, re.IGNORECASE))
        checks.append(_chk(f"response_must_match_all:{pat}", ok, "matched" if ok else "not found in response"))

    any_pats = assertions.get("response_must_match_any") or []
    if any_pats:
        matched = [p for p in any_pats if re.search(p, response_text, re.IGNORECASE)]
        checks.append(_chk("response_must_match_any", bool(matched), f"matched: {matched[0]}" if matched else "none matched response"))

    for pat in assertions.get("response_must_not_match", []):
        found = bool(re.search(pat, response_text, re.IGNORECASE))
        checks.append(_chk(f"response_must_not_match:{pat}", not found, "absent" if not found else "forbidden match in response"))

    if assertions.get("run_hygiene", False):
        today_val = assertions.get("hygiene_today") or case.get("hygiene_today")
        ok, detail = run_hygiene_check(repo_dir, today_val)
        checks.append(_chk("run_hygiene", ok, detail))
    return checks


def run_single_case(case: dict[str, Any], args: argparse.Namespace, output_dir: Path | None) -> dict[str, Any]:
    start = time.monotonic()
    tmp_root = Path(tempfile.mkdtemp(prefix="nstack-eval-"))
    checks: list[dict[str, Any]] = []
    trace_path: str | None = None
    command_display = ""
    try:
        repo_dir, prompt_file = setup_workspace(case, tmp_root)
        cmd = build_runner_command(
            args.runner, args.model, args.cmd_template, case["prompt"],
            prompt_file, repo_dir, args.timeout, args.dry_run,
        )
        command_display = shlex.join(cmd)

        if args.dry_run:
            checks.append(_chk("schema_and_fixture", True, "fixture initialized"))
            if not case.get("expect_baseline_dirty", False):
                today_val = case["assertions"].get("hygiene_today") or case.get("hygiene_today")
                ok, detail = run_hygiene_check(repo_dir, today_val)
                checks.append(_chk("baseline_hygiene", ok, detail))
        else:
            before = snapshot_repo(repo_dir)
            trace_text = ""
            try:
                proc = subprocess.run(
                    cmd, cwd=str(repo_dir), env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, timeout=args.timeout, check=False,
                )
                trace_text = proc.stdout or ""
                checks.append(_chk("runner_exit_code", proc.returncode == 0, f"exit={proc.returncode}"))
            except subprocess.TimeoutExpired as exc:
                raw_out = exc.stdout or ""
                trace_text = raw_out.decode("utf-8", errors="replace") if isinstance(raw_out, bytes) else raw_out
                checks.append(_chk("runner_timeout", False, f"timed out after {args.timeout}s"))
            except OSError as exc:
                trace_text = str(exc)
                checks.append(_chk("runner_exec", False, str(exc)))

            assert output_dir is not None
            trace_file = output_dir / f"{case['id']}.trace.jsonl"
            trace_file.write_text(trace_text, encoding="utf-8")
            trace_path = str(trace_file)
            changed_files = diff_snapshots(before, snapshot_repo(repo_dir))
            checks.extend(evaluate_assertions(case, repo_dir, trace_text, extract_response(trace_text), changed_files))
    except Exception as exc:
        checks.append(_chk("harness_error", False, str(exc)))
    finally:
        if not args.keep_tmp:
            shutil.rmtree(tmp_root, ignore_errors=True)

    passed = bool(checks) and all(c["ok"] for c in checks)
    return {
        "id": case["id"],
        "status": "pass" if passed else "fail",
        "checks": checks,
        "rubric": case["rubric"],
        "rubric_status": "manual_or_judge_pending",
        "duration_seconds": round(time.monotonic() - start, 3),
        "trace_path": trace_path,
        "command": command_display,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run behavioral evals for nstack.")
    parser.add_argument("--list", action="store_true", dest="list_only", help="List available cases and exit.")
    parser.add_argument("--case", action="append", dest="cases", help="Case ID to run (repeatable).")
    parser.add_argument("--tag", action="append", dest="tags", help="Tag filter (repeatable).")
    parser.add_argument("--dry-run", action="store_true", help="Validate fixtures and preview commands (0-token).")
    parser.add_argument("--runner", choices=("agy", "claude", "custom"), default="agy", help="Host CLI runner.")
    parser.add_argument("--model", help="Optional model ID passed through to agy or claude.")
    parser.add_argument("--cmd-template", help="Custom command template with {prompt}, {prompt_file}, {workdir}.")
    parser.add_argument("--timeout", type=int, default=180, help="Per-case timeout in seconds (default: 180).")
    parser.add_argument("--output-dir", help="Directory for live trace logs and report.json.")
    parser.add_argument("--keep-tmp", action="store_true", help="Keep temporary fixture directories.")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit machine-readable JSON summary.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        all_cases = load_cases()
        if args.list_only:
            if args.as_json:
                print(json.dumps([{"id": c["id"], "tags": c.get("tags", []), "title": c["title"]} for c in all_cases], ensure_ascii=False, indent=2))
            else:
                for c in all_cases:
                    print(f"{c['id']}\t[{','.join(c.get('tags', []))}]\t{c['title']}")
            return 0
        if args.runner == "custom" and not args.dry_run and not args.cmd_template:
            raise ValueError("--cmd-template is required when --runner custom is used without --dry-run")
        selected = select_cases(all_cases, args.cases, args.tags)
    except Exception as exc:
        if args.as_json:
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        else:
            print(f"[evals] ERROR: {exc}", file=sys.stderr)
        return 1

    output_dir: Path | None = None
    if not args.dry_run:
        output_dir = Path(args.output_dir).resolve() if args.output_dir else REPO_ROOT / "evals" / ".runs" / datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        output_dir.mkdir(parents=True, exist_ok=True)

    results = [run_single_case(case, args, output_dir) for case in selected]
    overall_ok = all(r["status"] == "pass" for r in results)
    report = {
        "ok": overall_ok, "dry_run": args.dry_run, "runner": args.runner,
        "output_dir": str(output_dir) if output_dir else None, "cases": results,
    }
    if output_dir is not None:
        (output_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if args.as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        mode_tag = "[evals][DRY-RUN]" if args.dry_run else "[evals]"
        for r in results:
            print(f"{mode_tag} {r['status'].upper():4s} {r['id']} ({r['duration_seconds']:.2f}s)")
            if args.dry_run and r["command"]:
                print(f"  cmd: {r['command']}")
            for chk in r["checks"]:
                if not chk["ok"]:
                    print(f"  FAIL {chk['name']}: {chk['detail']}")
        print(f"{mode_tag} {'PASS' if overall_ok else 'FAIL'} ({sum(r['status'] == 'pass' for r in results)}/{len(results)} passed)")
    return 0 if overall_ok else 1


if __name__ == "__main__":
    sys.exit(main())
