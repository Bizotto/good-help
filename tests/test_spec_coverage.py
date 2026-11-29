import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from helpers import write

import spec_coverage


class SpecCoverageTests(unittest.TestCase):
    def run_cli(self, root: Path, *extra: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = spec_coverage.main(["--specs", str(root / "specs"), "--tests", str(root), *extra])
        return code, out.getvalue()

    def test_all_styles_of_reference_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write(
                root,
                "specs/orders.md",
                "- **AC-ORDERS-001**: create\n- **AC-ORDERS-002**: reject\n"
                "- **AC-ORDERS-003**: list\n- **AC-ORDERS-004**: tag\n",
            )
            write(root, "specs/TEMPLATE.md", "- **AC-AREA-001**: ignored template\n")
            write(root, "tests/test_orders.py", '@pytest.mark.spec("AC-ORDERS-001")\ndef test_create(): ...\n')
            write(root, "web/orders.spec.ts", 'test("AC-ORDERS-002: rejects bad input", () => {})\n')
            write(root, "orders_test.go", "func TestList_AC_ORDERS_003_Paginates(t *testing.T) {}\n")
            write(root, "features/orders.feature", "@AC-ORDERS-004\nScenario: tag\n")
            code, out = self.run_cli(root)
            self.assertEqual(code, 0, out)
            self.assertIn("4/4", out)

    def test_missing_and_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write(root, "specs/auth.md", "AC-AUTH-001 login\nAC-AUTH-002 logout\n")
            write(root, "tests/test_auth.py", "# AC-AUTH-001\n# AC-AUTH-999\n")
            code, out = self.run_cli(root)
            self.assertEqual(code, 1)
            self.assertIn("MISSING  AC-AUTH-002", out)
            self.assertIn("UNKNOWN  AC-AUTH-999", out)
            self.assertEqual(self.run_cli(root, "--warn-only")[0], 0)

    def test_spec_files_are_not_counted_as_tests(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write(root, "specs/a.md", "AC-A-001\n")
            self.assertEqual(self.run_cli(root)[0], 1)

    def test_no_specs_folder_is_not_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self.run_cli(Path(tmp))[0], 0)


if __name__ == "__main__":
    unittest.main()
