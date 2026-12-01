import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from helpers import write

import build_index


class BuildIndexTests(unittest.TestCase):
    def test_committed_index_is_up_to_date(self):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(build_index.main(["--check"]), 0, "run scripts/build_index.py")

    def test_routes_live_in_skill_md_and_activation_stays_small(self):
        routes = build_index.build_routes()
        self.assertIn("**Start a new project", routes)
        skill = build_index.SKILL.read_text(encoding="utf-8")
        self.assertIn(routes, skill)
        # Activation loads SKILL.md only; keep it well below reading the references.
        self.assertLess(build_index.estimate_tokens(skill), 1800)
        self.assertLess(build_index.estimate_tokens(build_index.build()), 1200)

    def test_subsections_are_routable(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write(Path(tmp), "x.md", "# T\n\n## A\n\n### One\nx\n\n### Two\ny\n\n## B\nz\n")
            sec_a, sec_b = build_index.parse_sections(path)
            self.assertEqual((sec_a.start, sec_a.end), (3, 9))
            self.assertEqual([(c.title, c.start, c.end) for c in sec_a.children], [("One", 5, 6), ("Two", 8, 9)])
            self.assertEqual((sec_b.title, sec_b.start), ("B", 11))

    def test_duplicate_headings_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write(Path(tmp), "x.md", "## A\n### Setup\n## B\n### Setup\n")
            with self.assertRaises(SystemExit):
                build_index.all_sections({"x": build_index.parse_sections(path)})

    def test_skill_without_markers_fails(self):
        with self.assertRaises(SystemExit):
            build_index.with_routes("no markers here\n")

    def test_headings_inside_code_fences_are_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write(Path(tmp), "x.md", "# T\n\n## Real\n\ntext\n\n```markdown\n## Fake\n```\n\n## Next\nmore\n")
            secs = build_index.parse_sections(path)
            self.assertEqual([(s.title, s.start, s.end) for s in secs], [("Real", 3, 9), ("Next", 11, 12)])

    def test_missing_route_section_fails(self):
        bad = [("Broken", [("backend", "No such heading")])]
        with mock.patch.object(build_index, "ROUTES", bad), self.assertRaises(SystemExit):
            build_index.build_routes()

    def test_check_detects_stale_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            stale = write(Path(tmp), "INDEX.md", "old\n")
            with mock.patch.object(build_index, "INDEX", stale), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(build_index.main(["--check"]), 1)


if __name__ == "__main__":
    unittest.main()
