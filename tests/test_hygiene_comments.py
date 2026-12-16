from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
INIT_SCRIPT = REPO_ROOT / "scripts" / "init_project.py"


def create_project(root: Path, policy: str = "minimal-exceptions") -> None:
    res = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(root),
            "--name",
            "comment-fixture",
            "--mode",
            "new",
            "--comment-policy",
            policy,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        raise RuntimeError(res.stderr or res.stdout)


def run_hygiene(root: Path, *, as_json: bool = True) -> subprocess.CompletedProcess[str]:
    cmd = [
        sys.executable,
        str(root / "scripts" / "check_hygiene.py"),
        "--root",
        str(root),
    ]
    if as_json:
        cmd.append("--json")
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


class TestHygieneComments(unittest.TestCase):
    def test_rust_char_literals_line_continuation_and_strings_no_false_positives(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "rust-edge"
            create_project(proj)
            src = proj / "src"
            src.mkdir()
            rust_clean = (
                "fn parse<'a>(ch: char) -> &'a str {\n"
                "    match ch {\n"
                "        '\\'' | '\"' => \"https://example.com\",\n"
                "        '\\u{10FFFF}' => r#\"// not a comment /* nope */\"#,\n"
                "        _ => br##\"still // not comment\"##.len().to_string().leak(),\n"
                "    }\n"
                "}\n"
                "fn cstr() {\n"
                "    let _s = c\"// c string\";\n"
                "    let _b = b\"/* byte string */\";\n"
                "    let _allow_str = \"#[allow(dead_code)]\";\n"
                "}\n"
            )
            (src / "clean.rs").write_text(rust_clean, encoding="utf-8")
            res = run_hygiene(proj)
            self.assertEqual(res.returncode, 0, res.stdout)

            rust_cont = (
                "fn cont() -> &'static str {\n"
                "    let s = \"hello \\\n"
                "world\";\n"
                "    // real comment on line 4\n"
                "    s\n"
                "}\n"
            )
            (src / "cont.rs").write_text(rust_cont, encoding="utf-8")
            res2 = run_hygiene(proj)
            self.assertEqual(res2.returncode, 1)
            data = json.loads(res2.stdout)
            v = [x for x in data["violations"] if x["path"] == "src/cont.rs"]
            self.assertEqual(len(v), 1)
            self.assertEqual(v[0]["rule"], "forbidden-comment")
            self.assertEqual(v[0]["line"], 4)

    def test_multilang_strings_and_templates_do_not_false_positive(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "strings"
            create_project(proj)
            src = proj / "src"
            src.mkdir()
            (src / "app.ts").write_text(
                "const u = 'https://example.com/a//b';\n"
                "const t = `prefix // ${`inner /* ${'\"'} */`} suffix`;\n"
                "const re = /https?:\\/\\//g;\n",
                encoding="utf-8",
            )
            (src / "main.go").write_text(
                "package main\n"
                "const raw = `// raw line\n/* block */`\n"
                "const q = '\\''\n"
                "const u = \"https://example.com\"\n",
                encoding="utf-8",
            )
            (src / "tool.py").write_text(
                "#!/usr/bin/env python3\n"
                'DOC = """\n# inside triple quotes\n"""\n'
                "URL = 'https://example.com/#frag'\n",
                encoding="utf-8",
            )
            res = run_hygiene(proj)
            self.assertEqual(res.returncode, 0, res.stdout)

    def test_multilang_narrative_separator_deadcode_comments_caught(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "bad-comments"
            create_project(proj)
            src = proj / "src"
            src.mkdir()
            (src / "a.rs").write_text("fn a() {\n    // ----\n}\n", encoding="utf-8")
            (src / "b.ts").write_text("const x = 1;\n// narrative note\n", encoding="utf-8")
            (src / "c.js").write_text("/* deadCode(); */\nconst y = 2;\n", encoding="utf-8")
            (src / "d.go").write_text("package p\n// explain without url\n", encoding="utf-8")
            (src / "e.py").write_text("x = 1\n# narrative note\n", encoding="utf-8")

            res = run_hygiene(proj)
            self.assertEqual(res.returncode, 1)
            data = json.loads(res.stdout)
            hits = {(v["path"], v["line"], v["rule"]) for v in data["violations"]}
            self.assertEqual(
                hits,
                {
                    ("src/a.rs", 2, "forbidden-comment"),
                    ("src/b.ts", 2, "forbidden-comment"),
                    ("src/c.js", 1, "forbidden-comment"),
                    ("src/d.go", 2, "forbidden-comment"),
                    ("src/e.py", 2, "forbidden-comment"),
                },
            )

            text_res = run_hygiene(proj, as_json=False)
            self.assertEqual(text_res.returncode, 1)
            self.assertIn("[forbidden-comment] src/b.ts:2", text_res.stdout)
            self.assertNotIn("narrative note", text_res.stdout)

    def test_syntax_families_c_hash_dash_and_config_exemptions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "families"
            create_project(proj)
            src = proj / "src"
            src.mkdir()

            (src / "Main.java").write_text(
                'class Main { String u = "https://example.com//ok /* no */"; }\n',
                encoding="utf-8",
            )
            (src / "calc.cpp").write_text(
                'int main() { int n = 1\'000; const char* s = "a \\\n// not comment"; return n; }\n',
                encoding="utf-8",
            )
            (src / "App.swift").write_text(
                'let msg = "https://example.com // safe"\n',
                encoding="utf-8",
            )
            (src / "deploy.sh").write_text(
                "#!/usr/bin/env bash\n"
                'URL="https://example.com/#frag"\n'
                "echo $# ${#URL}\n",
                encoding="utf-8",
            )
            (src / "worker.rb").write_text(
                'puts "https://example.com/#ok"\n',
                encoding="utf-8",
            )
            (src / "query.sql").write_text(
                "SELECT 'it''s -- not a comment', 'multi\n/* still string */' FROM t;\n",
                encoding="utf-8",
            )
            (src / "script.lua").write_text(
                "local a = 'escaped \\' -- safe'\nlocal b = \"/* safe */\"\n",
                encoding="utf-8",
            )
            (proj / "config.yaml").write_text("# yaml comment allowed\nkey: 1\n", encoding="utf-8")
            (proj / "settings.toml").write_text("# toml comment allowed\nval = 2\n", encoding="utf-8")

            res_clean = run_hygiene(proj)
            self.assertEqual(res_clean.returncode, 0, res_clean.stdout)

            (src / "Bad.java").write_text("class Bad {\n  // java comment\n}\n", encoding="utf-8")
            (src / "bad.cpp").write_text(
                'const char* s = "line1 \\\nline2";\n/* cpp block */\n',
                encoding="utf-8",
            )
            (src / "Bad.swift").write_text("let a = 1\n// swift note\n", encoding="utf-8")
            (src / "bad.sh").write_text("#!/usr/bin/env bash\n# shell note\necho ok\n", encoding="utf-8")
            (src / "bad.rb").write_text("x = 1\n# ruby note\n", encoding="utf-8")
            (src / "stats.R").write_text("x <- 1\n# r note\n", encoding="utf-8")
            (src / "bad.sql").write_text(
                "SELECT 1;\n-- sql line note\n/* sql block */\n",
                encoding="utf-8",
            )
            (src / "bad.lua").write_text(
                "local x = 1\n-- lua line\n--[[ multi\nline ]]\n",
                encoding="utf-8",
            )

            res_bad = run_hygiene(proj)
            self.assertEqual(res_bad.returncode, 1)
            data = json.loads(res_bad.stdout)
            hits = {(v["path"], v["line"], v["rule"]) for v in data["violations"]}
            self.assertEqual(
                hits,
                {
                    ("src/Bad.java", 2, "forbidden-comment"),
                    ("src/bad.cpp", 3, "forbidden-comment"),
                    ("src/Bad.swift", 2, "forbidden-comment"),
                    ("src/bad.sh", 2, "forbidden-comment"),
                    ("src/bad.rb", 2, "forbidden-comment"),
                    ("src/stats.R", 2, "forbidden-comment"),
                    ("src/bad.sql", 2, "forbidden-comment"),
                    ("src/bad.sql", 3, "forbidden-comment"),
                    ("src/bad.lua", 2, "forbidden-comment"),
                    ("src/bad.lua", 3, "forbidden-comment"),
                },
            )

    def test_minimal_exceptions_whitelist_and_rejects_url_only_or_multiline(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "whitelist"
            create_project(proj, policy="minimal-exceptions")
            src = proj / "src"
            src.mkdir()
            (src / "ok.py").write_text(
                "#!/usr/bin/env python3\n"
                "# -*- coding: utf-8 -*-\n"
                "# SPDX-License-Identifier: MIT\n"
                "# upstream bug: https://example.com/issues/1\n"
                "x = 1\n",
                encoding="utf-8",
            )
            (src / "ok.ts").write_text(
                "/// <reference types=\"node\" />\n"
                "// prettier-ignore\n"
                "// @jsxImportSource react\n"
                "// vendor quirk: https://example.com/doc\n"
                "export const v = 1;\n",
                encoding="utf-8",
            )
            (src / "ok.rs").write_text(
                "// rustfmt::skip\n"
                "// upstream issue: https://example.com/1\n"
                "fn ok() {}\n",
                encoding="utf-8",
            )
            res_ok = run_hygiene(proj)
            self.assertEqual(res_ok.returncode, 0, res_ok.stdout)

            (src / "bad_url.ts").write_text(
                "// https://example.com/issues/1\n"
                "/* upstream bug:\n"
                "   https://example.com/issues/2 */\n"
                "// TODO: https://example.com/issues/3\n"
                "export const z = 1;\n",
                encoding="utf-8",
            )
            res_bad = run_hygiene(proj)
            self.assertEqual(res_bad.returncode, 1)
            data = json.loads(res_bad.stdout)
            lines = [v["line"] for v in data["violations"] if v["path"] == "src/bad_url.ts"]
            self.assertEqual(lines, [1, 2, 4])

    def test_suppression_comments_always_forbidden(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "suppressions"
            create_project(proj, policy="minimal-exceptions")
            src = proj / "src"
            src.mkdir()
            (src / "s.ts").write_text(
                "// eslint-disable-next-line\n"
                "// @ts-ignore https://example.com/issues/1\n"
                "// @ts-expect-error\n"
                "// @ts-nocheck\n"
                "export const n = 1;\n",
                encoding="utf-8",
            )
            (src / "s.rs").write_text(
                "#[allow(dead_code)]\nfn unused() {}\n",
                encoding="utf-8",
            )
            (src / "s.py").write_text(
                "a = 1  # noqa: E501\n"
                "b = 2  # type: ignore\n",
                encoding="utf-8",
            )
            (src / "s.go").write_text(
                "package s\n"
                "func f() {} //nolint:unused\n",
                encoding="utf-8",
            )

            res = run_hygiene(proj)
            self.assertEqual(res.returncode, 1)
            data = json.loads(res.stdout)
            self.assertEqual(len(data["violations"]), 8)
            self.assertTrue(
                all(v["rule"] == "forbidden-suppression" for v in data["violations"]),
                data["violations"],
            )

    def test_strict_and_off_policies(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj_strict = Path(tmp) / "strict-proj"
            create_project(proj_strict, policy="strict")
            src = proj_strict / "src"
            src.mkdir()
            (src / "run.py").write_text(
                "#!/usr/bin/env python3\n"
                "# upstream bug: https://example.com/1\n"
                "x = 1\n",
                encoding="utf-8",
            )
            (src / "fmt.ts").write_text(
                "// prettier-ignore\n"
                "// eslint-disable-next-line\n"
                "export const a = 1;\n",
                encoding="utf-8",
            )
            res_strict = run_hygiene(proj_strict)
            self.assertEqual(res_strict.returncode, 1)
            data = json.loads(res_strict.stdout)
            hits = {(v["path"], v["line"], v["rule"]) for v in data["violations"]}
            self.assertEqual(
                hits,
                {
                    ("src/run.py", 2, "forbidden-comment"),
                    ("src/fmt.ts", 1, "forbidden-comment"),
                    ("src/fmt.ts", 2, "forbidden-suppression"),
                },
            )

            proj_off = Path(tmp) / "off-proj"
            create_project(proj_off, policy="off")
            src_off = proj_off / "src"
            src_off.mkdir()
            (src_off / "any.ts").write_text(
                "// narrative comment\n// @ts-ignore\nexport const a = 1;\n",
                encoding="utf-8",
            )
            res_off = run_hygiene(proj_off)
            self.assertEqual(res_off.returncode, 0, res_off.stdout)


if __name__ == "__main__":
    unittest.main()
