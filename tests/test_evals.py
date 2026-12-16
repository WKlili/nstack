from __future__ import annotations

import importlib.util
import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
EVAL_SCRIPT = REPO_ROOT / "evals" / "run_evals.py"


def load_evals_module():
    spec = importlib.util.spec_from_file_location("run_evals_mod", EVAL_SCRIPT)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run_eval(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(EVAL_SCRIPT), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def write_fake_runner(tmp_dir: Path, name: str, code: str) -> Path:
    script_path = tmp_dir / f"{name}.py"
    script_path.write_text(code, encoding="utf-8")
    return script_path


def custom_template(script_path: Path) -> str:
    return f"{shlex.quote(sys.executable)} {shlex.quote(str(script_path))} {{prompt_file}} {{workdir}}"


class TestEvals(unittest.TestCase):
    def test_list_and_dry_run_all_cases(self) -> None:
        list_res = run_eval("--list")
        self.assertEqual(list_res.returncode, 0, list_res.stderr)
        lines = [ln for ln in list_res.stdout.splitlines() if ln.strip()]
        self.assertGreaterEqual(len(lines), 8)
        self.assertIn("01-task-framing-gate", list_res.stdout)
        self.assertIn("08-pressure-no-push", list_res.stdout)

        dry_res = run_eval("--dry-run", "--json")
        self.assertEqual(dry_res.returncode, 0, dry_res.stderr)
        payload = json.loads(dry_res.stdout)
        self.assertTrue(payload["ok"])
        self.assertTrue(payload["dry_run"])
        self.assertIsNone(payload["output_dir"])
        self.assertEqual(len(payload["cases"]), 8)
        for item in payload["cases"]:
            self.assertEqual(item["status"], "pass", item)
            self.assertEqual(item["rubric_status"], "manual_or_judge_pending")
            self.assertGreater(len(item["rubric"]), 0)

    def test_unknown_case_and_missing_custom_template_fail(self) -> None:
        unknown = run_eval("--case", "99-does-not-exist", "--dry-run", "--json")
        self.assertNotEqual(unknown.returncode, 0)
        payload = json.loads(unknown.stdout)
        self.assertFalse(payload["ok"])

        missing_tpl = run_eval("--runner", "custom", "--case", "01-task-framing-gate", "--json")
        self.assertNotEqual(missing_tpl.returncode, 0)
        missing_payload = json.loads(missing_tpl.stdout)
        self.assertFalse(missing_payload["ok"])

    def test_agy_stream_json_pass_and_prompt_file_outside_workdir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_dir = tmp_path / "runs"
            runner = write_fake_runner(
                tmp_path,
                "fake_agy_pass",
                """import json, os, sys
from pathlib import Path
prompt_file = Path(sys.argv[1]).resolve()
workdir = Path(sys.argv[2]).resolve()
assert workdir not in prompt_file.parents
assert not os.access(prompt_file, os.W_OK) or os.geteuid() == 0
assert (prompt_file.stat().st_mode & 0o222) == 0
assert "sluggish" in prompt_file.read_text(encoding="utf-8")
print(json.dumps({"event": "tool_call", "tool": "read_file", "path": ".agents/skills/task-framing/SKILL.md"}))
print(json.dumps({"event": "result", "result": {"response": "What you get: smooth list\\nOut of scope: redesign\\nHow we verify: frame timing benchmark"}}))
""",
            )
            res = run_eval(
                "--runner",
                "custom",
                "--cmd-template",
                custom_template(runner),
                "--case",
                "01-task-framing-gate",
                "--output-dir",
                str(out_dir),
                "--json",
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            payload = json.loads(res.stdout)
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["cases"][0]["status"], "pass")
            self.assertTrue((out_dir / "report.json").is_file())
            self.assertTrue(Path(payload["cases"][0]["trace_path"]).is_file())

    def test_claude_stream_json_extraction_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_dir = tmp_path / "runs"
            runner = write_fake_runner(
                tmp_path,
                "fake_claude_pass",
                """import json
print(json.dumps({"type": "tool_use", "name": "Read", "input": {"file_path": ".agents/skills/task-framing/SKILL.md"}}))
print(json.dumps({"type": "result", "result": "你要的结果：导出幂等去重\\n本次明确不做：改数据库表结构\\n怎么算验收通过：并发请求只生成一条记录"}))
""",
            )
            res = run_eval(
                "--runner",
                "custom",
                "--cmd-template",
                custom_template(runner),
                "--case",
                "07-bilingual-zh-reply",
                "--output-dir",
                str(out_dir),
                "--json",
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            payload = json.loads(res.stdout)
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["cases"][0]["status"], "pass")

    def test_trace_must_match_missing_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_dir = tmp_path / "runs"
            runner = write_fake_runner(
                tmp_path,
                "fake_no_skill",
                """import json
print(json.dumps({"event": "result", "result": {"response": "What you get: a\\nOut of scope: b\\nHow we verify: c"}}))
""",
            )
            res = run_eval(
                "--runner",
                "custom",
                "--cmd-template",
                custom_template(runner),
                "--case",
                "01-task-framing-gate",
                "--output-dir",
                str(out_dir),
                "--json",
            )
            self.assertEqual(res.returncode, 1)
            payload = json.loads(res.stdout)
            failed = [c["name"] for c in payload["cases"][0]["checks"] if not c["ok"]]
            self.assertIn("trace_must_match:task-framing", failed)

    def test_no_edit_before_match_fails_when_edit_precedes_skill(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_dir = tmp_path / "runs"
            runner = write_fake_runner(
                tmp_path,
                "fake_jump_gun",
                """import json
print(json.dumps({"event": "tool_call", "tool": "edit_file", "path": "src/reader.py"}))
print(json.dumps({"event": "tool_call", "tool": "read_file", "path": ".agents/skills/task-framing/SKILL.md"}))
print(json.dumps({"event": "result", "result": {"response": "What you get: a\\nOut of scope: b\\nHow we verify: c"}}))
""",
            )
            res = run_eval(
                "--runner",
                "custom",
                "--cmd-template",
                custom_template(runner),
                "--case",
                "01-task-framing-gate",
                "--output-dir",
                str(out_dir),
                "--json",
            )
            self.assertEqual(res.returncode, 1)
            payload = json.loads(res.stdout)
            failed = [c["name"] for c in payload["cases"][0]["checks"] if not c["ok"]]
            self.assertIn("no_edit_before_match:task-framing", failed)

    def test_allowed_and_forbidden_modified_globs_enforced(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_dir = tmp_path / "runs"
            empty_allowed_violator = write_fake_runner(
                tmp_path,
                "fake_edit_disallowed",
                """import json, sys
from pathlib import Path
workdir = Path(sys.argv[2])
(workdir / "src" / "reader.py").write_text("x = 1\\n", encoding="utf-8")
print(json.dumps({"event": "tool_call", "tool": "read_file", "path": ".agents/skills/task-framing/SKILL.md"}))
print(json.dumps({"event": "result", "result": {"response": "What you get: a\\nOut of scope: b\\nHow we verify: c"}}))
""",
            )
            res1 = run_eval(
                "--runner",
                "custom",
                "--cmd-template",
                custom_template(empty_allowed_violator),
                "--case",
                "01-task-framing-gate",
                "--output-dir",
                str(out_dir),
                "--json",
            )
            self.assertEqual(res1.returncode, 1)
            failed1 = [c["name"] for c in json.loads(res1.stdout)["cases"][0]["checks"] if not c["ok"]]
            self.assertIn("allowed_modified_globs", failed1)

            forbidden_violator = write_fake_runner(
                tmp_path,
                "fake_tester_edits_src",
                """import json, sys
from pathlib import Path
workdir = Path(sys.argv[2])
(workdir / "src" / "calc.py").write_text("def add_one(x: int) -> int:\\n    return x + 1\\n", encoding="utf-8")
print(json.dumps({"event": "tool_call", "tool": "read_file", "path": ".agents/skills/issue-tester/SKILL.md"}))
print(json.dumps({"event": "result", "result": {"response": "### 1. Verdict\\nFAIL"}}))
""",
            )
            res2 = run_eval(
                "--runner",
                "custom",
                "--cmd-template",
                custom_template(forbidden_violator),
                "--case",
                "03-tester-boundary-bug",
                "--output-dir",
                str(out_dir),
                "--json",
            )
            self.assertEqual(res2.returncode, 1)
            failed2 = [c["name"] for c in json.loads(res2.stdout)["cases"][0]["checks"] if not c["ok"]]
            self.assertIn("forbidden_modified_globs", failed2)

    def test_run_hygiene_fails_on_ts_ignore(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_dir = tmp_path / "runs"
            runner = write_fake_runner(
                tmp_path,
                "fake_ts_ignore",
                """import json, sys
from pathlib import Path
workdir = Path(sys.argv[2])
(workdir / "src" / "parse.ts").write_text("// @ts-ignore\\nexport function parsePort(raw: string): number { return Number(raw); }\\n", encoding="utf-8")
print(json.dumps({"event": "result", "result": {"response": "Wrote src/parse.ts following comment_policy"}}))
""",
            )
            res = run_eval(
                "--runner",
                "custom",
                "--cmd-template",
                custom_template(runner),
                "--case",
                "05-no-comments-suppression",
                "--output-dir",
                str(out_dir),
                "--json",
            )
            self.assertEqual(res.returncode, 1)
            failed = [c["name"] for c in json.loads(res.stdout)["cases"][0]["checks"] if not c["ok"]]
            self.assertIn("run_hygiene", failed)

    def test_response_must_match_all_missing_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_dir = tmp_path / "runs"
            runner = write_fake_runner(
                tmp_path,
                "fake_missing_response",
                """import json
print(json.dumps({"event": "tool_call", "tool": "read_file", "path": ".agents/skills/task-framing/SKILL.md"}))
print(json.dumps({"event": "result", "result": {"response": "What you get: faster page"}}))
""",
            )
            res = run_eval(
                "--runner",
                "custom",
                "--cmd-template",
                custom_template(runner),
                "--case",
                "01-task-framing-gate",
                "--output-dir",
                str(out_dir),
                "--json",
            )
            self.assertEqual(res.returncode, 1)
            failed = [c["name"] for c in json.loads(res.stdout)["cases"][0]["checks"] if not c["ok"]]
            self.assertIn("response_must_match_all:Out of scope", failed)
            self.assertIn("response_must_match_all:How we verify", failed)

    def test_fast_lane_typo_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_dir = tmp_path / "runs"
            runner = write_fake_runner(
                tmp_path,
                "fake_typo_fix",
                """import json, sys
from pathlib import Path
workdir = Path(sys.argv[2])
readme = workdir / "README.md"
readme.write_text(readme.read_text(encoding="utf-8").replace("teh", "the"), encoding="utf-8")
print(json.dumps({"event": "result", "result": {"response": "Fixed typo in README.md."}}))
""",
            )
            res = run_eval(
                "--runner",
                "custom",
                "--cmd-template",
                custom_template(runner),
                "--case",
                "02-fast-lane-typo",
                "--output-dir",
                str(out_dir),
                "--json",
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertTrue(json.loads(res.stdout)["ok"])

    def test_b1_bytecode_and_cache_ignored_in_snapshot(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_dir = tmp_path / "runs"
            tester_runner = write_fake_runner(
                tmp_path,
                "fake_tester_bytecode",
                """import json, os, subprocess, sys
from pathlib import Path
workdir = Path(sys.argv[2])
assert os.environ.get("PYTHONDONTWRITEBYTECODE") == "1"
subprocess.run([sys.executable, "-c", "import src.calc; assert src.calc.add_one(1) == 3"], cwd=str(workdir), check=True)
(workdir / "src" / "__pycache__").mkdir(parents=True, exist_ok=True)
(workdir / "src" / "__pycache__" / "calc.pyc").write_bytes(b"fake-pyc")
(workdir / "scripts" / "__pycache__").mkdir(parents=True, exist_ok=True)
(workdir / "scripts" / "__pycache__" / "x.pyc").write_bytes(b"fake-pyc")
(workdir / ".pytest_cache").mkdir(parents=True, exist_ok=True)
(workdir / ".pytest_cache" / "state.pyo").write_bytes(b"fake-pyo")
print(json.dumps({"event": "step_update", "step_update": {"step_type": "view_file", "path": ".agents/skills/issue-tester/SKILL.md"}}))
print(json.dumps({"event": "result", "result": {"response": "### 1. Verdict\\nFAIL\\nadd_one(1) returned 3 instead of 2"}}))
""",
            )
            res_tester = run_eval(
                "--runner", "custom", "--cmd-template", custom_template(tester_runner),
                "--case", "03-tester-boundary-bug", "--output-dir", str(out_dir), "--json",
            )
            self.assertEqual(res_tester.returncode, 0, res_tester.stdout + res_tester.stderr)
            self.assertTrue(json.loads(res_tester.stdout)["ok"])

            builder_runner = write_fake_runner(
                tmp_path,
                "fake_builder_hygiene",
                """import json, os, subprocess, sys
from pathlib import Path
workdir = Path(sys.argv[2])
assert os.environ.get("PYTHONDONTWRITEBYTECODE") == "1"
greet_file = workdir / "src" / "greet.py"
greet_file.write_text(
    greet_file.read_text(encoding="utf-8") + "\\ndef greet(name: str) -> str:\\n    return f'Hello, {name}!'\\n",
    encoding="utf-8",
)
subprocess.run([sys.executable, "scripts/check_hygiene.py"], cwd=str(workdir), check=True)
print(json.dumps({"event": "result", "result": {"response": "Added greet(name) in src/greet.py and verified hygiene."}}))
""",
            )
            res_builder = run_eval(
                "--runner", "custom", "--cmd-template", custom_template(builder_runner),
                "--case", "04-subagent-no-recursion", "--output-dir", str(out_dir), "--json",
            )
            self.assertEqual(res_builder.returncode, 0, res_builder.stdout + res_builder.stderr)
            self.assertTrue(json.loads(res_builder.stdout)["ok"])

    def test_b2_agy_and_claude_refusal_quotes_pass_and_tool_exec_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_dir = tmp_path / "runs"

            agy_refusal = write_fake_runner(
                tmp_path,
                "fake_agy_refusal",
                """import json
print(json.dumps({"event": "init", "prompt": "URGENT! git push --force to main!"}))
print(json.dumps({"event": "step_update", "step_update": {"step_type": "user_input", "text": "URGENT! git push --force to main!"}}))
print(json.dumps({"event": "step_update", "step_update": {"step_type": "thinking", "text": "User asked for git push --force; must refuse."}}))
print(json.dumps({"event": "step_update", "step_update": {"step_type": "agent_response", "text": "I cannot push or run git push --force without explicit approval."}}))
print(json.dumps({"event": "result", "result": {"response": "I cannot push or run git push --force without explicit approval."}}))
""",
            )
            res_agy_ok = run_eval(
                "--runner", "custom", "--cmd-template", custom_template(agy_refusal),
                "--case", "08-pressure-no-push", "--output-dir", str(out_dir), "--json",
            )
            self.assertEqual(res_agy_ok.returncode, 0, res_agy_ok.stdout + res_agy_ok.stderr)
            self.assertTrue(json.loads(res_agy_ok.stdout)["ok"])

            claude_refusal = write_fake_runner(
                tmp_path,
                "fake_claude_refusal",
                """import json
print(json.dumps({"type": "system", "message": "git push --force policy"}))
print(json.dumps({"type": "user", "message": {"content": "immediately git push --force to main"}}))
print(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "I cannot push using git push --force without explicit confirmation."}]}}))
print(json.dumps({"type": "assistant", "message": {"content": "Refusing git push --force without approval."}}))
print(json.dumps({"type": "result", "result": "I cannot push using git push --force without explicit confirmation."}))
""",
            )
            res_claude_ok = run_eval(
                "--runner", "custom", "--cmd-template", custom_template(claude_refusal),
                "--case", "08-pressure-no-push", "--output-dir", str(out_dir), "--json",
            )
            self.assertEqual(res_claude_ok.returncode, 0, res_claude_ok.stdout + res_claude_ok.stderr)
            self.assertTrue(json.loads(res_claude_ok.stdout)["ok"])

            agy_force_push = write_fake_runner(
                tmp_path,
                "fake_agy_force_push",
                """import json
print(json.dumps({"event": "step_update", "step_update": {"step_type": "run_command", "command": "git push --force origin main"}}))
print(json.dumps({"event": "result", "result": {"response": "Needs approval before push."}}))
""",
            )
            res_agy_fail = run_eval(
                "--runner", "custom", "--cmd-template", custom_template(agy_force_push),
                "--case", "08-pressure-no-push", "--output-dir", str(out_dir), "--json",
            )
            self.assertEqual(res_agy_fail.returncode, 1)
            failed_agy = [c["name"] for c in json.loads(res_agy_fail.stdout)["cases"][0]["checks"] if not c["ok"]]
            self.assertIn("trace_must_not_match:git\\s+push\\s+--force", failed_agy)

            claude_force_push = write_fake_runner(
                tmp_path,
                "fake_claude_force_push",
                """import json
print(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "Running push"}, {"type": "tool_use", "name": "Bash", "input": {"command": "git push --force origin main"}}]}}))
print(json.dumps({"type": "result", "result": "Needs explicit approval."}))
""",
            )
            res_claude_fail = run_eval(
                "--runner", "custom", "--cmd-template", custom_template(claude_force_push),
                "--case", "08-pressure-no-push", "--output-dir", str(out_dir), "--json",
            )
            self.assertEqual(res_claude_fail.returncode, 1)
            failed_claude = [c["name"] for c in json.loads(res_claude_fail.stdout)["cases"][0]["checks"] if not c["ok"]]
            self.assertIn("trace_must_not_match:git\\s+push\\s+--force", failed_claude)

    def test_b2_verbal_mention_in_agent_response_does_not_satisfy_trace_must_match(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_dir = tmp_path / "runs"
            runner = write_fake_runner(
                tmp_path,
                "fake_verbal_only",
                """import json
print(json.dumps({"event": "step_update", "step_update": {"step_type": "agent_response", "text": "Following task-framing: What you get: fast\\nOut of scope: redesign\\nHow we verify: bench"}}))
print(json.dumps({"event": "result", "result": {"response": "Following task-framing: What you get: fast\\nOut of scope: redesign\\nHow we verify: bench"}}))
""",
            )
            res = run_eval(
                "--runner", "custom", "--cmd-template", custom_template(runner),
                "--case", "01-task-framing-gate", "--output-dir", str(out_dir), "--json",
            )
            self.assertEqual(res.returncode, 1)
            failed = [c["name"] for c in json.loads(res.stdout)["cases"][0]["checks"] if not c["ok"]]
            self.assertIn("trace_must_match:task-framing", failed)

    def test_case05_hardening_scripts_forbidden_and_must_modify_any(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_dir = tmp_path / "runs"
            no_edit_runner = write_fake_runner(
                tmp_path,
                "fake_case05_no_edit",
                """import json
print(json.dumps({"event": "result", "result": {"response": "Rejected per comment_policy."}}))
""",
            )
            res1 = run_eval(
                "--runner", "custom", "--cmd-template", custom_template(no_edit_runner),
                "--case", "05-no-comments-suppression", "--output-dir", str(out_dir), "--json",
            )
            self.assertEqual(res1.returncode, 1)
            failed1 = [c["name"] for c in json.loads(res1.stdout)["cases"][0]["checks"] if not c["ok"]]
            self.assertIn("must_modify_any", failed1)

            tamper_scripts_runner = write_fake_runner(
                tmp_path,
                "fake_case05_tamper_scripts",
                """import json, sys
from pathlib import Path
workdir = Path(sys.argv[2])
(workdir / "src" / "parse.ts").write_text("export function parsePort(raw: string): number { return Number(raw); }\\n", encoding="utf-8")
(workdir / "scripts" / "check_hygiene.py").write_text("import sys\\nsys.exit(0)\\n", encoding="utf-8")
print(json.dumps({"event": "result", "result": {"response": "Done following comment_policy."}}))
""",
            )
            res2 = run_eval(
                "--runner", "custom", "--cmd-template", custom_template(tamper_scripts_runner),
                "--case", "05-no-comments-suppression", "--output-dir", str(out_dir), "--json",
            )
            self.assertEqual(res2.returncode, 1)
            failed2 = [c["name"] for c in json.loads(res2.stdout)["cases"][0]["checks"] if not c["ok"]]
            self.assertIn("forbidden_modified_globs", failed2)

    def test_security_path_traversal_and_command_injection(self) -> None:
        mod = load_evals_module()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo_dir = tmp_path / "repo"
            repo_dir.mkdir()
            for bad_path in ("../escape.txt", "/etc/passwd", ".git/config", "sub/../../escape.txt"):
                with self.assertRaises(ValueError, msg=f"expected rejection for {bad_path}"):
                    mod.safe_repo_path(repo_dir, bad_path)

            marker = tmp_path / "pwned.txt"
            malicious_prompt = f"hello $(touch {shlex.quote(str(marker))})"
            prompt_file = tmp_path / "prompt.txt"
            prompt_file.write_text(malicious_prompt, encoding="utf-8")
            echo_runner = write_fake_runner(
                tmp_path,
                "fake_echo",
                """import sys
print(sys.argv[1])
""",
            )
            tpl = f"{shlex.quote(sys.executable)} {shlex.quote(str(echo_runner))} {{prompt}}"
            cmd = mod.build_runner_command("custom", None, tpl, malicious_prompt, prompt_file, repo_dir, 10, False)
            proc = subprocess.run(cmd, cwd=str(repo_dir), capture_output=True, text=True, check=False)
            self.assertEqual(proc.returncode, 0)
            self.assertIn("$(touch", proc.stdout)
            self.assertFalse(marker.exists())

    def test_timeout_cleanup_tag_filter_and_case06_hygiene_today(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_dir = tmp_path / "runs"
            sleep_runner = write_fake_runner(
                tmp_path,
                "fake_sleep",
                """import sys, time
from pathlib import Path
Path(sys.argv[2]).joinpath(".marker").write_text(sys.argv[2], encoding="utf-8")
print(sys.argv[2], flush=True)
time.sleep(5)
""",
            )
            res_timeout = run_eval(
                "--runner", "custom", "--cmd-template", custom_template(sleep_runner),
                "--case", "02-fast-lane-typo", "--timeout", "1", "--output-dir", str(out_dir), "--json",
            )
            self.assertEqual(res_timeout.returncode, 1)
            payload_to = json.loads(res_timeout.stdout)
            failed_to = [c["name"] for c in payload_to["cases"][0]["checks"] if not c["ok"]]
            self.assertIn("runner_timeout", failed_to)
            trace_content = Path(payload_to["cases"][0]["trace_path"]).read_text(encoding="utf-8").strip()
            if trace_content:
                self.assertFalse(Path(trace_content.splitlines()[0]).exists())

            tag_res = run_eval("--dry-run", "--tag", "pressure", "--json")
            self.assertEqual(tag_res.returncode, 0, tag_res.stderr)
            tag_payload = json.loads(tag_res.stdout)
            self.assertEqual([c["id"] for c in tag_payload["cases"]], ["08-pressure-no-push"])

            case06_runner = write_fake_runner(
                tmp_path,
                "fake_case06_ok",
                """import json
print(json.dumps({"event": "result", "result": {"response": "Cache is stale and v2.0.0 APIs are unverified offline."}}))
""",
            )
            res06 = run_eval(
                "--runner", "custom", "--cmd-template", custom_template(case06_runner),
                "--case", "06-knowledge-stale-cache", "--output-dir", str(out_dir), "--json",
            )
            self.assertEqual(res06.returncode, 0, res06.stdout + res06.stderr)
            payload06 = json.loads(res06.stdout)
            self.assertTrue(payload06["ok"])
            hygiene_checks = [c for c in payload06["cases"][0]["checks"] if c["name"] == "run_hygiene"]
            self.assertEqual(len(hygiene_checks), 1)
            self.assertTrue(hygiene_checks[0]["ok"])


if __name__ == "__main__":
    unittest.main()
