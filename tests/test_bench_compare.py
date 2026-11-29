import json
import tempfile
import unittest
from pathlib import Path

from helpers import write

import bench_compare
from bench_compare import compare, load


class LoadTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_generic(self):
        p = write(self.root, "g.json", json.dumps([{"name": "parse", "unit": "ms", "value": 12.5}]))
        self.assertEqual(load(p), {"parse": (12.5, "ms")})

    def test_pytest_benchmark_uses_median(self):
        p = write(
            self.root,
            "p.json",
            json.dumps(
                {
                    "benchmarks": [
                        {"name": "test_a", "fullname": "tests/b.py::test_a", "stats": {"median": 0.002, "mean": 0.003}}
                    ]
                }
            ),
        )
        self.assertEqual(load(p), {"tests/b.py::test_a": (0.002, "s")})

    def test_vitest(self):
        p = write(
            self.root,
            "v.json",
            json.dumps(
                {
                    "files": [
                        {
                            "groups": [
                                {
                                    "fullName": "sort.bench.ts",
                                    "benchmarks": [{"name": "quick", "mean": 1.5, "median": 1.4}],
                                }
                            ]
                        }
                    ]
                }
            ),
        )
        self.assertEqual(load(p), {"sort.bench.ts > quick": (1.4, "ms")})

    def test_go_text_takes_median_of_counts(self):
        text = "\n".join(
            [
                "goos: linux",
                "BenchmarkParse-8   1000   100 ns/op   16 B/op   1 allocs/op",
                "BenchmarkParse-8   1000   300 ns/op   16 B/op   1 allocs/op",
                "BenchmarkParse-8   1000   200 ns/op   16 B/op   1 allocs/op",
                "PASS",
            ]
        )
        self.assertEqual(load(write(self.root, "go.txt", text)), {"BenchmarkParse": (200.0, "ns")})

    def test_rust_bencher(self):
        text = "test parse_small ... bench:       1,234 ns/iter (+/- 56)\n"
        self.assertEqual(load(write(self.root, "r.txt", text)), {"parse_small": (1234.0, "ns")})

    def test_empty_list(self):
        self.assertEqual(load(write(self.root, "e.json", "[]")), {})


class CompareTests(unittest.TestCase):
    def test_regression_and_improvement(self):
        base = {"a": (100.0, "ns"), "b": (100.0, "ns"), "c": (100.0, "ns"), "old": (1.0, "ns")}
        head = {"a": (115.0, "ns"), "b": (80.0, "ns"), "c": (105.0, "ns"), "new": (1.0, "ns")}
        rows, regressed = compare(base, head, threshold=10, higher_is_better=False)
        status = {r["name"]: r["status"] for r in rows}
        self.assertTrue(regressed)
        self.assertEqual(status, {"a": "REGRESSION", "b": "improved", "c": "ok", "old": "removed", "new": "new"})

    def test_higher_is_better(self):
        _, regressed = compare({"rps": (1000.0, "")}, {"rps": (850.0, "")}, 10, higher_is_better=True)
        self.assertTrue(regressed)
        _, regressed = compare({"rps": (1000.0, "")}, {"rps": (1200.0, "")}, 10, higher_is_better=True)
        self.assertFalse(regressed)

    def test_cli_exit_code_and_markdown(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = write(root, "base.json", json.dumps([{"name": "x", "unit": "ms", "value": 10}]))
            head = write(root, "head.json", json.dumps([{"name": "x", "unit": "ms", "value": 13}]))
            md = root / "out.md"
            import contextlib
            import io

            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(bench_compare.main([str(base), str(head), "--markdown", str(md)]), 1)
                self.assertEqual(bench_compare.main([str(base), str(head), "--threshold", "50"]), 0)
                self.assertEqual(bench_compare.main([str(root / "missing.json"), str(head)]), 0)
            self.assertIn("**REGRESSION**", md.read_text())


if __name__ == "__main__":
    unittest.main()
