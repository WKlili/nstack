from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
INIT_SCRIPT = REPO_ROOT / "scripts" / "init_project.py"
RUNTIME_SKILLS = {
    "task-router",
    "task-framing",
    "spec",
    "issue-tester",
    "issue-reviewer",
    "create-verify-skill",
    "release",
}
EXPECTED_JSON_KEYS = {
    "ok",
    "mode",
    "in_place",
    "dry_run",
    "target",
    "project_name",
    "template_version",
    "tester_mode",
    "comment_policy",
    "created",
    "skipped",
    "overwritten",
    "removed",
    "next_steps",
}


def run_init(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(INIT_SCRIPT), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def run_hygiene(project_dir: Path, *, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            str(project_dir / "scripts" / "check_hygiene.py"),
            "--root",
            str(project_dir),
        ],
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        check=False,
    )


class TestInitProject(unittest.TestCase):
    def _assert_common_skeleton(self, target: Path, *, hygiene_cwd: Path | None = None) -> None:
        self.assertFalse((target / ".codex").exists(), ".codex must never be created")
        self.assertFalse((target / "profiles").exists(), "profiles must never be created")
        skills_dir = target / ".agents" / "skills"
        self.assertTrue(skills_dir.is_dir())
        installed_skills = {p.name for p in skills_dir.iterdir() if p.is_dir()}
        self.assertEqual(installed_skills, RUNTIME_SKILLS)
        self.assertFalse((skills_dir / "setup-project").exists())

        hygiene_script = target / "scripts" / "check_hygiene.py"
        comments_mod = target / "scripts" / "hygiene_comments.py"
        knowledge_readme = target / ".agents" / "knowledge" / "README.md"
        self.assertTrue(hygiene_script.is_file())
        self.assertTrue(comments_mod.is_file())
        self.assertTrue(knowledge_readme.is_file())
        self.assertTrue(os.access(hygiene_script, os.X_OK))

        for rel in ("AGENTS.md", ".agents/project.yaml", "README.md"):
            content = (target / rel).read_text(encoding="utf-8")
            self.assertNotIn("{{", content, f"Unrendered placeholder left in {rel}")
            self.assertNotIn("}}", content, f"Unrendered placeholder left in {rel}")

        hygiene_res = run_hygiene(target, cwd=hygiene_cwd or target.parent)
        self.assertEqual(
            hygiene_res.returncode,
            0,
            f"check_hygiene failed:\nstdout={hygiene_res.stdout}\nstderr={hygiene_res.stderr}",
        )

    def test_new_language_agnostic(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "demo-app"
            res = run_init(
                "--target",
                str(target),
                "--name",
                "demo-app",
                "--description",
                "通用示例项目",
                "--mode",
                "new",
                "--json",
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            payload = json.loads(res.stdout)
            self.assertEqual(set(payload.keys()), EXPECTED_JSON_KEYS)
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["mode"], "new")
            self.assertFalse(payload["in_place"])
            self.assertEqual(payload["comment_policy"], "minimal-exceptions")
            self.assertEqual(payload["tester_mode"], "write-tests")
            self.assertFalse((target / "llms.txt").exists())
            self._assert_common_skeleton(target)
            yaml_text = (target / ".agents" / "project.yaml").read_text(encoding="utf-8")
            self.assertIn('name: "demo-app"', yaml_text)
            self.assertNotIn("stacks:", yaml_text)
            self.assertIn('lint: ""', yaml_text)
            self.assertIn('typecheck: ""', yaml_text)
            self.assertIn('test: ""', yaml_text)
            self.assertIn('build: ""', yaml_text)
            self.assertIn('hygiene: "python3 scripts/check_hygiene.py"', yaml_text)
            self.assertIn('check: "python3 scripts/check_hygiene.py"', yaml_text)
            self.assertIn('mode: "write-tests"', yaml_text)
            self.assertIn('comment_policy: "minimal-exceptions"', yaml_text)
            self.assertIn("max_knowledge_kb: 4", yaml_text)

    def test_stack_flag_removed_and_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "legacy-flag"
            res = run_init("--target", str(target), "--stack", "rust", "--mode", "new")
            self.assertNotEqual(res.returncode, 0)

    def test_new_refuses_non_empty_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "existing"
            target.mkdir()
            (target / "README.md").write_text("# Existing\n", encoding="utf-8")
            res = run_init("--target", str(target), "--mode", "new", "--json")
            self.assertNotEqual(res.returncode, 0)
            payload = json.loads(res.stdout)
            self.assertFalse(payload["ok"])

    def test_adopt_dry_run_and_preserves_existing_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "legacy-app"
            target.mkdir()
            orig_readme = b"# Legacy App\nCustom content.\n"
            orig_gitignore = b"custom-build/\n"
            orig_agents = b"# Existing AGENTS\nKeep me.\n"
            (target / "README.md").write_bytes(orig_readme)
            (target / ".gitignore").write_bytes(orig_gitignore)
            (target / "AGENTS.md").write_bytes(orig_agents)

            dry = run_init("--target", str(target), "--mode", "adopt", "--dry-run", "--json")
            self.assertEqual(dry.returncode, 0, dry.stderr)
            dry_payload = json.loads(dry.stdout)
            self.assertTrue(dry_payload["dry_run"])
            self.assertIn("AGENTS.md", dry_payload["skipped"])
            self.assertFalse((target / ".agents").exists())
            self.assertFalse((target / "scripts").exists())

            res = run_init("--target", str(target), "--mode", "adopt", "--json")
            self.assertEqual(res.returncode, 0, res.stderr)
            payload = json.loads(res.stdout)
            self.assertEqual(payload["created"], dry_payload["created"])
            self.assertEqual(payload["skipped"], dry_payload["skipped"])
            self.assertIn("AGENTS.md", payload["skipped"])
            self.assertNotIn("README.md", payload["skipped"])
            self.assertNotIn(".gitignore", payload["skipped"])
            self.assertEqual((target / "README.md").read_bytes(), orig_readme)
            self.assertEqual((target / ".gitignore").read_bytes(), orig_gitignore)
            self.assertEqual((target / "AGENTS.md").read_bytes(), orig_agents)
            self.assertTrue((target / ".agents" / "project.yaml").is_file())
            self.assertTrue((target / ".agents" / "knowledge" / "README.md").is_file())
            self.assertTrue((target / "scripts" / "check_hygiene.py").is_file())
            self.assertTrue((target / "scripts" / "hygiene_comments.py").is_file())
            self.assertFalse((target / "profiles").exists())
            self.assertFalse((target / ".codex").exists())
            hygiene_res = run_hygiene(target)
            self.assertEqual(hygiene_res.returncode, 0, hygiene_res.stdout)

    def test_adopt_preserves_existing_knowledge_readme(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "adopt-knowledge"
            kdir = target / ".agents" / "knowledge"
            kdir.mkdir(parents=True)
            orig_knowledge = b"# Custom Knowledge Index\nKeep custom rows.\n"
            (kdir / "README.md").write_bytes(orig_knowledge)

            res = run_init("--target", str(target), "--mode", "adopt", "--json")
            self.assertEqual(res.returncode, 0, res.stderr)
            payload = json.loads(res.stdout)
            self.assertIn(".agents/knowledge/README.md", payload["skipped"])
            self.assertEqual((kdir / "README.md").read_bytes(), orig_knowledge)
            hygiene_res = run_hygiene(target)
            self.assertEqual(hygiene_res.returncode, 0, hygiene_res.stdout)

    def test_dry_run_makes_no_changes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "dry-app"
            res = run_init("--target", str(target), "--mode", "new", "--dry-run", "--json")
            self.assertEqual(res.returncode, 0, res.stderr)
            payload = json.loads(res.stdout)
            self.assertTrue(payload["dry_run"])
            self.assertGreater(len(payload["created"]), 0)
            self.assertFalse(target.exists())

    def test_tester_mode_and_comment_policy_options(self) -> None:
        for policy in ("minimal-exceptions", "strict", "off"):
            with tempfile.TemporaryDirectory() as tmp:
                target = Path(tmp) / f"app-{policy}"
                res = run_init(
                    "--target",
                    str(target),
                    "--tester-mode",
                    "read-only",
                    "--comment-policy",
                    policy,
                    "--json",
                )
                self.assertEqual(res.returncode, 0, res.stderr)
                payload = json.loads(res.stdout)
                self.assertEqual(payload["tester_mode"], "read-only")
                self.assertEqual(payload["comment_policy"], policy)
                yaml_text = (target / ".agents" / "project.yaml").read_text(encoding="utf-8")
                self.assertIn('mode: "read-only"', yaml_text)
                self.assertIn(f'comment_policy: "{policy}"', yaml_text)
                self._assert_common_skeleton(target, hygiene_cwd=Path("/tmp"))

        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "bad-policy"
            bad = run_init("--target", str(target), "--comment-policy", "invalid-mode")
            self.assertNotEqual(bad.returncode, 0)

    def test_multiline_description_folded_and_blank_name_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "multi-desc"
            res = run_init(
                "--target",
                str(target),
                "--name",
                "demo\r\napp",
                "--description",
                "line1\nline2\r\nline3",
                "--json",
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            yaml_text = (target / ".agents" / "project.yaml").read_text(encoding="utf-8")
            self.assertIn('name: "demo app"', yaml_text)
            self.assertIn('description: "line1 line2 line3"', yaml_text)
            self._assert_common_skeleton(target)

            blank = run_init(
                "--target",
                str(Path(tmp) / "blank-name"),
                "--name",
                "  \n\r\t ",
                "--json",
            )
            self.assertNotEqual(blank.returncode, 0)
            blank_payload = json.loads(blank.stdout)
            self.assertFalse(blank_payload["ok"])

    def test_in_place_refuses_without_marker(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "not-template"
            target.mkdir()
            (target / "README.md").write_text("# Ordinary repo\n", encoding="utf-8")
            res = run_init("--target", str(target), "--in-place", "--json")
            self.assertNotEqual(res.returncode, 0)
            payload = json.loads(res.stdout)
            self.assertFalse(payload["ok"])
            self.assertIn(".nstack-root", payload["error"])

    def test_in_place_on_template_copy_with_strict_policy_and_tmp_cwd(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            copy_dir = Path(tmp) / "my-new-service"
            shutil.copytree(
                REPO_ROOT,
                copy_dir,
                ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc"),
            )
            (copy_dir / ".git").mkdir()
            (copy_dir / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")

            dry_res = subprocess.run(
                [
                    sys.executable,
                    str(copy_dir / "scripts" / "init_project.py"),
                    "--target",
                    str(copy_dir),
                    "--name",
                    "my-new-service",
                    "--description",
                    "从模板原地初始化的服务",
                    "--comment-policy",
                    "strict",
                    "--in-place",
                    "--dry-run",
                    "--json",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(dry_res.returncode, 0, dry_res.stderr)
            self.assertTrue((copy_dir / ".nstack-root").is_file())

            res = subprocess.run(
                [
                    sys.executable,
                    str(copy_dir / "scripts" / "init_project.py"),
                    "--target",
                    str(copy_dir),
                    "--name",
                    "my-new-service",
                    "--description",
                    "从模板原地初始化的服务",
                    "--comment-policy",
                    "strict",
                    "--in-place",
                    "--json",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            payload = json.loads(res.stdout)
            self.assertEqual(set(payload.keys()), EXPECTED_JSON_KEYS)
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["mode"], "in-place")
            self.assertTrue(payload["in_place"])
            self.assertEqual(payload["comment_policy"], "strict")

            dry_payload = json.loads(dry_res.stdout)
            self.assertEqual(payload["created"], dry_payload["created"])
            self.assertEqual(payload["overwritten"], dry_payload["overwritten"])
            self.assertEqual(payload["removed"], dry_payload["removed"])
            self.assertIn(".github/workflows/ci.yml", payload["removed"])
            self.assertIn("llms.txt", payload["removed"])
            self.assertIn("README.zh-CN.md", payload["removed"])
            self.assertIn("docs/workflow-contract.zh-CN.md", payload["removed"])
            self.assertIn("evals", payload["removed"])

            for gone in (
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
                ".github/workflows/ci.yml",
            ):
                self.assertFalse((copy_dir / gone).exists(), f"{gone} should be removed")
            self.assertFalse((copy_dir / "evals").exists())

            self.assertIn(".gitignore", payload["overwritten"])
            self.assertNotIn("evals/.runs/", (copy_dir / ".gitignore").read_text(encoding="utf-8"))
            self.assertTrue((copy_dir / ".git" / "HEAD").is_file())
            self.assertTrue((copy_dir / "LICENSE").is_file())
            self.assertIn("# my-new-service", (copy_dir / "README.md").read_text(encoding="utf-8"))
            self._assert_common_skeleton(copy_dir, hygiene_cwd=Path("/tmp"))

    def test_in_place_keep_workflows_preserves_ci_and_blocks_rerun(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            copy_dir = Path(tmp) / "my-template-app"
            shutil.copytree(
                REPO_ROOT,
                copy_dir,
                ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc"),
            )
            (copy_dir / ".git").mkdir()
            (copy_dir / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
            ci_path = copy_dir / ".github" / "workflows" / "ci.yml"
            orig_ci = ci_path.read_bytes()

            res = subprocess.run(
                [
                    sys.executable,
                    str(copy_dir / "scripts" / "init_project.py"),
                    "--target",
                    str(copy_dir),
                    "--name",
                    "my-template-app",
                    "--description",
                    "",
                    "--comment-policy",
                    "minimal-exceptions",
                    "--in-place",
                    "--keep-workflows",
                    "--json",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            payload = json.loads(res.stdout)
            self.assertTrue(payload["ok"])
            self.assertNotIn(".github/workflows/ci.yml", payload["removed"])
            self.assertTrue(ci_path.is_file())
            self.assertEqual(ci_path.read_bytes(), orig_ci)
            self.assertNotIn("evals/.runs/", (copy_dir / ".gitignore").read_text(encoding="utf-8"))

            for gone in (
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
            ):
                self.assertFalse((copy_dir / gone).exists(), f"{gone} should be removed")

            self.assertIn("# my-template-app", (copy_dir / "README.md").read_text(encoding="utf-8"))
            yaml_text = (copy_dir / ".agents" / "project.yaml").read_text(encoding="utf-8")
            self.assertIn('name: "my-template-app"', yaml_text)
            self.assertIn('description: "Short project description (update after init)"', yaml_text)
            self._assert_common_skeleton(copy_dir, hygiene_cwd=Path("/tmp"))

            rerun = run_init("--target", str(copy_dir), "--in-place", "--keep-workflows", "--json")
            self.assertNotEqual(rerun.returncode, 0)
            rerun_payload = json.loads(rerun.stdout)
            self.assertFalse(rerun_payload["ok"])
            self.assertIn(".nstack-root", rerun_payload["error"])


if __name__ == "__main__":
    unittest.main()
