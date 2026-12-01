import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from helpers import write

import scaffold


def run(root: Path, *args: str) -> str:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = scaffold.main([str(root), *args])
    assert code == 0, out.getvalue()
    return out.getvalue()


class ScaffoldTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def read(self, rel: str) -> str:
        return (self.root / rel).read_text()

    def test_python_uv_project(self):
        write(
            self.root,
            "pyproject.toml",
            '[project]\nname="x"\ndependencies=["fastapi"]\n'
            '[dependency-groups]\ndev=["pytest","pytest-cov","ruff","pytest-benchmark"]\n'
            "[tool.mypy]\nstrict=true\n",
        )
        write(self.root, "uv.lock")
        write(self.root, "tests/acceptance/test_a.py")
        run(self.root, "--all")
        pre = self.read(".pre-commit-config.yaml")
        self.assertIn("ruff-check", pre)
        self.assertIn("id: mypy", pre)
        self.assertIn("good-help-slop", pre)
        self.assertNotIn("eslint", pre)
        tests = self.read(".github/workflows/tests.yml")
        self.assertIn("astral-sh/setup-uv", tests)
        self.assertIn("uv run pytest --ignore=tests/acceptance --cov", tests)
        self.assertIn("Acceptance tests (specs)", tests)
        self.assertIn("Type check", tests)
        self.assertNotIn("__", tests.replace("__init__", ""))
        bench = self.read(".github/workflows/benchmarks.yml")
        self.assertIn('--benchmark-json="$BENCH_OUT"', bench)
        self.assertNotIn("__", bench)
        for tool in ("slop_check.py", "spec_coverage.py", "bench_compare.py"):
            self.assertTrue((self.root / "tools" / tool).exists())
        self.assertIn('"uv"', self.read(".github/dependabot.yml"))
        self.assertTrue((self.root / "specs" / "TEMPLATE.md").exists())

    def test_python_without_optional_tools_drops_steps(self):
        write(self.root, "requirements.txt", "flask\n")
        out = run(self.root, "--ci-tests", "--pre-commit")
        tests = self.read(".github/workflows/tests.yml")
        self.assertNotIn("Type check", tests)
        self.assertNotIn("Acceptance tests", tests)
        self.assertNotIn("--cov", tests)
        self.assertIn("python -m pytest", tests)
        self.assertNotIn("id: mypy", self.read(".pre-commit-config.yaml"))
        self.assertIn("pytest-cov", out)

    def test_node_project_uses_only_existing_scripts_and_tools(self):
        write(
            self.root,
            "package.json",
            json.dumps(
                {
                    "devDependencies": {"eslint": "9", "typescript": "5", "vitest": "3"},
                    "scripts": {"lint": "eslint .", "test": "vitest run"},
                }
            ),
        )
        write(self.root, "package-lock.json", "{}")
        write(self.root, ".nvmrc", "22\n")
        run(self.root, "--ci-tests", "--ci-bench", "--pre-commit")
        tests = self.read(".github/workflows/tests.yml")
        self.assertIn("node-version-file: .nvmrc", tests)
        self.assertIn("npm ci", tests)
        self.assertIn("run: npm run lint", tests)
        self.assertIn("run: npm run test", tests)
        self.assertNotIn("Build", tests)
        pre = self.read(".pre-commit-config.yaml")
        self.assertIn("id: eslint", pre)
        self.assertNotIn("id: prettier", pre)
        self.assertIn("vitest bench", self.read(".github/workflows/benchmarks.yml"))

    def test_go_bench_and_custom_options(self):
        write(self.root, "go.mod", "module x\n")
        write(self.root, "main.go", "package main")
        run(self.root, "--ci-bench", "--base-branch", "develop", "--tools-dir", "scripts/ci", "--higher-is-better")
        bench = self.read(".github/workflows/benchmarks.yml")
        self.assertIn("branches: [develop]", bench)
        self.assertIn("go test -run '^$' -bench", bench)
        self.assertIn("scripts/ci/bench_compare.py", bench)
        self.assertIn("--higher-is-better", bench)
        self.assertTrue((self.root / "scripts/ci/bench_compare.py").exists())

    def test_existing_files_are_not_overwritten(self):
        write(self.root, "go.mod", "module x\n")
        write(self.root, ".pre-commit-config.yaml", "repos: []\n")
        out = run(self.root, "--pre-commit")
        self.assertIn("skipped", out)
        self.assertEqual(self.read(".pre-commit-config.yaml"), "repos: []\n")
        run(self.root, "--pre-commit", "--force")
        self.assertIn("golangci-lint", self.read(".pre-commit-config.yaml"))

    def test_dry_run_writes_nothing(self):
        write(self.root, "go.mod", "module x\n")
        out = run(self.root, "--all", "--dry-run")
        self.assertIn("would write .github/workflows/tests.yml", out)
        self.assertFalse((self.root / ".github").exists())
        self.assertNotIn("jobs:", out, "dry run lists files; contents only with --show")

    def test_show_prints_only_the_requested_file(self):
        write(self.root, "go.mod", "module x\n")
        out = run(self.root, "--all", "--show", ".github/workflows/tests.yml")
        self.assertIn("----- .github/workflows/tests.yml -----", out)
        self.assertIn("jobs:", out)
        self.assertNotIn("----- .pre-commit-config.yaml", out)
        self.assertFalse((self.root / ".github").exists(), "--show implies --dry-run")

    def test_drop_step_helper(self):
        wf = "      - name: A\n        run: a\n      - name: B\n        run: |\n          b\n      - uses: x\n"
        self.assertEqual(scaffold.drop_step(wf, "B"), "      - name: A\n        run: a\n      - uses: x\n")


if __name__ == "__main__":
    unittest.main()
