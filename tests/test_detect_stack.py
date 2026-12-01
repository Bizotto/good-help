import json
import tempfile
import unittest
from pathlib import Path

from helpers import write

from detect_stack import detect, prune


class DetectStackTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_prune_drops_empty_values_but_keeps_numbers(self):
        info = {"a": [], "b": False, "c": None, "d": {"x": {}, "y": 0.0}, "e": ["python"], "f": True}
        self.assertEqual(prune(info), {"d": {"y": 0.0}, "e": ["python"], "f": True})

    def test_empty_repo(self):
        info = detect(self.root)
        self.assertTrue(info["empty"])
        self.assertEqual(info["stacks"], [])

    def test_next_app_with_llm_and_pnpm(self):
        write(
            self.root,
            "package.json",
            json.dumps(
                {
                    "dependencies": {"next": "15", "react": "19", "@anthropic-ai/sdk": "1"},
                    "devDependencies": {"vitest": "3", "eslint": "9", "typescript": "5", "@playwright/test": "1"},
                    "scripts": {"test": "vitest", "lint": "eslint ."},
                }
            ),
        )
        write(self.root, "pnpm-lock.yaml")
        write(self.root, "src/features/cart/Cart.tsx", "export {}")
        info = detect(self.root)
        self.assertEqual(info["stacks"], ["node"])
        self.assertEqual(info["package_managers"], ["pnpm"])
        self.assertTrue({"nextjs", "react", "anthropic-sdk"} <= set(info["frameworks"]))
        self.assertEqual(set(info["app_kind"]), {"frontend", "llm-features"})
        self.assertTrue({"vitest", "playwright"} <= set(info["test_tools"]))
        self.assertIn("lint", info["node_scripts"])

    def test_fastapi_uv_hexagonal(self):
        write(
            self.root,
            "pyproject.toml",
            '[project]\nname = "x"\ndependencies = ["fastapi>=0.110", "pydantic"]\n'
            '[dependency-groups]\ndev = ["pytest", "pytest-benchmark", "ruff"]\n'
            "[tool.mypy]\nstrict = true\n",
        )
        write(self.root, "uv.lock")
        for layer in ("domain", "application", "infrastructure"):
            write(self.root, f"src/app/{layer}/__init__.py")
        info = detect(self.root)
        self.assertEqual(info["stacks"], ["python"])
        self.assertEqual(info["package_managers"], ["uv"])
        self.assertIn("fastapi", info["frameworks"])
        self.assertIn("pytest-benchmark", info["test_tools"])
        self.assertTrue({"ruff", "mypy"} <= set(info["linters"]))
        self.assertEqual(info["architecture"]["style"], "hexagonal-clean")
        self.assertIn("backend", info["app_kind"])

    def test_go_layered_with_ci_and_specs(self):
        write(self.root, "go.mod", "module x\n\nrequire github.com/go-chi/chi/v5 v5.0.0\n")
        for d in ("handlers", "services", "repository"):
            write(self.root, f"internal/{d}/x.go", "package x")
        write(self.root, ".github/workflows/ci.yml", "name: ci")
        write(self.root, "specs/orders.md", "AC-ORDERS-001")
        info = detect(self.root)
        self.assertIn("go", info["stacks"])
        self.assertIn("chi", info["frameworks"])
        self.assertEqual(info["architecture"]["style"], "layered")
        self.assertTrue(info["ci"]["has_test_workflow"])
        self.assertEqual(info["specs"]["dirs"], ["specs"])

    def test_monorepo_and_ignored_dirs(self):
        write(self.root, "package.json", json.dumps({"workspaces": ["apps/*", "packages/*"]}))
        write(self.root, "apps/web/index.ts")
        write(self.root, "packages/ui/index.ts")
        write(self.root, "node_modules/lib/index.py")
        info = detect(self.root)
        self.assertTrue(info["architecture"]["monorepo"])
        self.assertNotIn("python", info["languages"])

    def test_scaffolded_tools_do_not_change_stack(self):
        write(self.root, "package.json", "{}")
        write(self.root, "tools/slop_check.py", "")
        self.assertEqual(detect(self.root)["stacks"], ["node"])


if __name__ == "__main__":
    unittest.main()
