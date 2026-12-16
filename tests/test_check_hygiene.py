from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
INIT_SCRIPT = REPO_ROOT / "scripts" / "init_project.py"


def create_sample_project(root: Path, *, comment_policy: str = "minimal-exceptions") -> None:
    res = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(root),
            "--name",
            "hygiene-fixture",
            "--mode",
            "new",
            "--comment-policy",
            comment_policy,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        raise RuntimeError(f"Failed to initialize fixture: {res.stdout}\n{res.stderr}")


def run_hygiene(
    root: Path, *, as_json: bool = False, today: str | None = None
) -> subprocess.CompletedProcess[str]:
    cmd = [
        sys.executable,
        str(root / "scripts" / "check_hygiene.py"),
        "--root",
        str(root),
    ]
    if today is not None:
        cmd.extend(["--today", today])
    if as_json:
        cmd.append("--json")
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


class TestCheckHygiene(unittest.TestCase):
    def test_clean_project_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "clean"
            create_sample_project(proj)
            res = run_hygiene(proj, as_json=True)
            self.assertEqual(res.returncode, 0, res.stdout)
            data = json.loads(res.stdout)
            self.assertTrue(data["ok"])
            self.assertEqual(data["violations"], [])
            self.assertEqual(data["unscanned_extensions"], [])
            self.assertEqual(data["stale_knowledge"], [])

    def test_unscanned_extensions_reported_non_blocking_while_known_scanned(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "ext-notice"
            create_sample_project(proj)
            src = proj / "src"
            src.mkdir()
            (src / "app.zig").write_text("pub fn main() void {}\n", encoding="utf-8")
            (src / "worker.ex").write_text("defmodule Worker do\nend\n", encoding="utf-8")
            (src / "schema.proto").write_text('syntax = "proto3";\n', encoding="utf-8")
            (proj / "Makefile").write_text("all:\n\techo ok\n", encoding="utf-8")
            (proj / "config.yaml").write_text("# ok\na: 1\n", encoding="utf-8")
            (proj / ".env.local").write_text("FOO=bar\n", encoding="utf-8")

            res_json = run_hygiene(proj, as_json=True)
            self.assertEqual(res_json.returncode, 0, res_json.stdout)
            data = json.loads(res_json.stdout)
            self.assertTrue(data["ok"])
            self.assertEqual(data["violations"], [])
            self.assertEqual(data["unscanned_extensions"], [".ex", ".proto"])

            res_text = run_hygiene(proj, as_json=False)
            self.assertEqual(res_text.returncode, 0, res_text.stdout)
            self.assertIn(
                "NOTE: unscanned extensions (review manually via issue-reviewer): .ex, .proto",
                res_text.stdout,
            )

            (src / "app.zig").write_text("// zig comment\npub fn main() void {}\n", encoding="utf-8")
            res_zig = run_hygiene(proj, as_json=True)
            self.assertEqual(res_zig.returncode, 1)
            zig_data = json.loads(res_zig.stdout)
            self.assertEqual(
                [(v["path"], v["line"], v["rule"]) for v in zig_data["violations"]],
                [("src/app.zig", 1, "forbidden-comment")],
            )
            self.assertEqual(zig_data["unscanned_extensions"], [".ex", ".proto"])

    def test_max_file_lines_flags_source_and_exempts_tests(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "lines"
            create_sample_project(proj)
            src = proj / "src"
            src.mkdir()
            big_code = "\n".join(f"x_{i} = {i}" for i in range(520)) + "\n"
            (src / "app.py").write_text(big_code, encoding="utf-8")
            (src / "app_test.py").write_text(big_code, encoding="utf-8")
            (src / "widget.test.ts").write_text(big_code, encoding="utf-8")
            (src / "widget.spec.ts").write_text(big_code, encoding="utf-8")
            (src / "core_tests.rs").write_text(big_code, encoding="utf-8")

            res = run_hygiene(proj, as_json=True)
            self.assertEqual(res.returncode, 1)
            data = json.loads(res.stdout)
            line_violations = [v for v in data["violations"] if v["rule"] == "max-file-lines"]
            self.assertEqual([v["path"] for v in line_violations], ["src/app.py"])

    def test_max_doc_kb_flags_large_doc_and_skips_archived(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "docs"
            create_sample_project(proj)
            large_md = "# Large\n" + ("a" * 30_000) + "\n"
            (proj / "docs" / "huge.md").write_text(large_md, encoding="utf-8")
            (proj / "docs" / "issues" / "archived" / "old.md").write_text(
                large_md, encoding="utf-8"
            )

            res = run_hygiene(proj, as_json=True)
            self.assertEqual(res.returncode, 1)
            data = json.loads(res.stdout)
            doc_violations = [v for v in data["violations"] if v["rule"] == "max-doc-kb"]
            self.assertEqual([v["path"] for v in doc_violations], ["docs/huge.md"])

    def test_temp_dirs_detected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "tempdirs"
            create_sample_project(proj)
            (proj / "scratch-work").mkdir()
            (proj / "notes-draft").mkdir()

            res = run_hygiene(proj, as_json=True)
            self.assertEqual(res.returncode, 1)
            data = json.loads(res.stdout)
            paths = sorted(v["path"] for v in data["violations"] if v["rule"] == "temp-dir")
            self.assertEqual(paths, ["notes-draft", "scratch-work"])

    def test_secret_detection_redacts_value_and_skips_env_example(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "secrets"
            create_sample_project(proj)
            fake_aws = "AKIA" + "0123456789ABCDEF"
            fake_gh = "ghp_" + "AbCdEfGhIjKlMnOpQrSt1234"
            fake_key_header = "-----BEGIN " + "RSA PRIVATE KEY-----"

            (proj / ".env.example").write_text(f"AWS_KEY={fake_aws}\n", encoding="utf-8")
            (proj / "config.txt").write_text(
                f"aws={fake_aws}\ngh={fake_gh}\n{fake_key_header}\n",
                encoding="utf-8",
            )

            res_text = run_hygiene(proj, as_json=False)
            self.assertEqual(res_text.returncode, 1)
            self.assertNotIn(fake_aws, res_text.stdout)
            self.assertNotIn(fake_gh, res_text.stdout)
            self.assertNotIn(fake_key_header, res_text.stdout)

            res_json = run_hygiene(proj, as_json=True)
            self.assertEqual(res_json.returncode, 1)
            self.assertNotIn(fake_aws, res_json.stdout)
            self.assertNotIn(fake_gh, res_json.stdout)
            data = json.loads(res_json.stdout)
            rules = sorted(v["rule"] for v in data["violations"])
            self.assertEqual(
                rules,
                [
                    "secret-aws-access-key",
                    "secret-github-token",
                    "secret-private-key-header",
                ],
            )
            self.assertTrue(all(v["path"] == "config.txt" for v in data["violations"]))

    def test_invalid_comment_policy_reports_invalid_config(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "badcfg"
            create_sample_project(proj)
            cfg = proj / ".agents" / "project.yaml"
            cfg.write_text(
                cfg.read_text(encoding="utf-8").replace(
                    'comment_policy: "minimal-exceptions"',
                    'comment_policy: "unknown-mode"',
                ),
                encoding="utf-8",
            )
            res = run_hygiene(proj, as_json=True)
            self.assertEqual(res.returncode, 1)
            data = json.loads(res.stdout)
            self.assertEqual([v["rule"] for v in data["violations"]], ["invalid-config"])

    def test_broken_links_in_agents_and_readme_and_double_backtick_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "links"
            create_sample_project(proj)
            agents = proj / "AGENTS.md"
            agents.write_text(
                agents.read_text(encoding="utf-8")
                + "\n- 正常外链：[GitHub](https://github.com)\n"
                + "- 单反引号忽略：`[ignored](does-not-exist.md)`\n"
                + "- 双反引号忽略：``[x](nope.md)``\n"
                + "- 真实断链：[Missing](docs/missing-file.md)\n",
                encoding="utf-8",
            )
            readme = proj / "README.md"
            readme.write_text(
                readme.read_text(encoding="utf-8")
                + "\n- 双反引号忽略：``[x](nope-readme.md)``\n"
                + "- README 断链：[Broken](docs/missing-readme.md)\n",
                encoding="utf-8",
            )
            res = run_hygiene(proj, as_json=True)
            self.assertEqual(res.returncode, 1)
            data = json.loads(res.stdout)
            link_v = [v for v in data["violations"] if v["rule"] == "broken-link"]
            found = sorted((v["path"], v["message"]) for v in link_v)
            self.assertEqual(len(found), 2)
            self.assertEqual(found[0][0], "AGENTS.md")
            self.assertIn("docs/missing-file.md", found[0][1])
            self.assertEqual(found[1][0], "README.md")
            self.assertIn("docs/missing-readme.md", found[1][1])

    def test_validate_template_strip_markdown_code_handles_multi_backticks(self) -> None:
        prev_flag = sys.dont_write_bytecode
        sys.dont_write_bytecode = True
        try:
            spec = importlib.util.spec_from_file_location(
                "validate_template_mod", REPO_ROOT / "scripts" / "validate_template.py"
            )
            assert spec is not None and spec.loader is not None
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
        finally:
            sys.dont_write_bytecode = prev_flag

        sample = "text ``[x](nope.md)`` and `[y](also-nope.md)` and [real](ok.md)"
        cleaned = mod.strip_markdown_code(sample)
        self.assertNotIn("nope.md", cleaned)
        self.assertNotIn("also-nope.md", cleaned)
        self.assertIn("[real](ok.md)", cleaned)

    def test_knowledge_valid_fresh_and_unversioned_entries_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "knowledge-ok"
            create_sample_project(proj)
            kdir = proj / ".agents" / "knowledge"
            (kdir / "lib.md").write_text(
                "---\n"
                "topic: example-lib\n"
                "dependency: example-lib\n"
                "version: 1.2.3\n"
                "verified_at: 2026-01-01\n"
                "ttl_days: 90\n"
                "source: https://example.com/docs\n"
                "---\n\n"
                "- Verified fact.\n",
                encoding="utf-8",
            )
            (kdir / "rfc.md").write_text(
                "---\n"
                "topic: http-spec\n"
                "dependency: none\n"
                "version: none\n"
                "verified_at: 2026-02-01\n"
                "ttl_days: 60\n"
                "source: http://example.org/spec\n"
                "---\n\n"
                "- Unversioned protocol note.\n",
                encoding="utf-8",
            )
            res = run_hygiene(proj, as_json=True, today="2026-03-01")
            self.assertEqual(res.returncode, 0, res.stdout)
            data = json.loads(res.stdout)
            self.assertTrue(data["ok"])
            self.assertEqual(data["violations"], [])
            self.assertEqual(data["stale_knowledge"], [])

    def test_knowledge_stale_entry_is_non_blocking_notice(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "knowledge-stale"
            create_sample_project(proj)
            kdir = proj / ".agents" / "knowledge"
            (kdir / "old-lib.md").write_text(
                "---\n"
                "topic: old-lib\n"
                "dependency: old-lib\n"
                "version: 2.0.0\n"
                "verified_at: 2026-01-01\n"
                "ttl_days: 90\n"
                "source: https://example.com/old-lib\n"
                "---\n\n"
                "- Cached fact.\n",
                encoding="utf-8",
            )
            res_json = run_hygiene(proj, as_json=True, today="2026-05-01")
            self.assertEqual(res_json.returncode, 0, res_json.stdout)
            data = json.loads(res_json.stdout)
            self.assertTrue(data["ok"])
            self.assertEqual(data["violations"], [])
            self.assertEqual(
                data["stale_knowledge"],
                [
                    {
                        "path": ".agents/knowledge/old-lib.md",
                        "verified_at": "2026-01-01",
                        "ttl_days": 90,
                        "age_days": 120,
                    }
                ],
            )
            res_text = run_hygiene(proj, as_json=False, today="2026-05-01")
            self.assertEqual(res_text.returncode, 0, res_text.stdout)
            self.assertIn(
                "NOTE: stale knowledge (lazy-refresh on next use): "
                ".agents/knowledge/old-lib.md (verified 2026-01-01, ttl 90d)",
                res_text.stdout,
            )

    def test_knowledge_too_large_and_default_limit_when_key_omitted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "knowledge-big"
            create_sample_project(proj)
            cfg = proj / ".agents" / "project.yaml"
            cfg.write_text(
                cfg.read_text(encoding="utf-8").replace("  max_knowledge_kb: 4\n", ""),
                encoding="utf-8",
            )
            kdir = proj / ".agents" / "knowledge"
            (kdir / "huge.md").write_text(
                "---\n"
                "topic: huge\n"
                "dependency: none\n"
                "version: none\n"
                "verified_at: 2026-01-01\n"
                "ttl_days: 90\n"
                "source: https://example.com/huge\n"
                "---\n\n"
                + ("x" * 5000)
                + "\n",
                encoding="utf-8",
            )
            res = run_hygiene(proj, as_json=True, today="2026-01-10")
            self.assertEqual(res.returncode, 1)
            data = json.loads(res.stdout)
            self.assertEqual(
                [(v["path"], v["rule"]) for v in data["violations"]],
                [(".agents/knowledge/huge.md", "knowledge-too-large")],
            )

    def test_knowledge_invalid_frontmatter_cases_and_readme_skipped(self) -> None:
        cases = {
            "no-fm.md": "# Missing frontmatter\n",
            "missing-key.md": (
                "---\n"
                "topic: a\n"
                "dependency: none\n"
                "version: none\n"
                "verified_at: 2026-01-01\n"
                "ttl_days: 30\n"
                "---\n"
            ),
            "bad-date.md": (
                "---\n"
                "topic: a\n"
                "dependency: none\n"
                "version: none\n"
                "verified_at: 2026-02-30\n"
                "ttl_days: 30\n"
                "source: https://example.com\n"
                "---\n"
            ),
            "bad-ttl-zero.md": (
                "---\n"
                "topic: a\n"
                "dependency: none\n"
                "version: none\n"
                "verified_at: 2026-01-01\n"
                "ttl_days: 0\n"
                "source: https://example.com\n"
                "---\n"
            ),
            "bad-ttl-neg.md": (
                "---\n"
                "topic: a\n"
                "dependency: none\n"
                "version: none\n"
                "verified_at: 2026-01-01\n"
                "ttl_days: -10\n"
                "source: https://example.com\n"
                "---\n"
            ),
            "bad-source.md": (
                "---\n"
                "topic: a\n"
                "dependency: none\n"
                "version: none\n"
                "verified_at: 2026-01-01\n"
                "ttl_days: 30\n"
                "source: ftp://example.com/doc\n"
                "---\n"
            ),
        }
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "knowledge-bad"
            create_sample_project(proj)
            kdir = proj / ".agents" / "knowledge"
            for fname, body in cases.items():
                (kdir / fname).write_text(body, encoding="utf-8")
            res = run_hygiene(proj, as_json=True, today="2026-01-10")
            self.assertEqual(res.returncode, 1)
            data = json.loads(res.stdout)
            found = sorted((v["path"], v["rule"]) for v in data["violations"])
            expected = sorted((f".agents/knowledge/{fname}", "invalid-knowledge") for fname in cases)
            self.assertEqual(found, expected)

    def test_invalid_today_flag_exits_nonzero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "bad-today"
            create_sample_project(proj)
            for bad in ("2026/01/01", "2026-02-30", "not-a-date", "20260101"):
                res = run_hygiene(proj, today=bad)
                self.assertNotEqual(res.returncode, 0, f"Expected failure for --today {bad}")


if __name__ == "__main__":
    unittest.main()
