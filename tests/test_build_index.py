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

    def test_every_route_resolves_and_index_stays_small(self):
        content = build_index.build()
        self.assertIn("## By task", content)
        # The index exists to save tokens; keep it well below reading the references.
        self.assertLess(build_index.estimate_tokens(content), 2500)

    def test_headings_inside_code_fences_are_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write(Path(tmp), "x.md", "# T\n\n## Real\n\ntext\n\n```markdown\n## Fake\n```\n\n## Next\nmore\n")
            secs = build_index.parse_sections(path)
            self.assertEqual([(s.title, s.start, s.end) for s in secs], [("Real", 3, 9), ("Next", 11, 12)])

    def test_missing_route_section_fails(self):
        bad = [("Broken", [("backend", "No such heading")])]
        with mock.patch.object(build_index, "ROUTES", bad), self.assertRaises(SystemExit):
            build_index.build()

    def test_check_detects_stale_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            stale = write(Path(tmp), "INDEX.md", "old\n")
            with mock.patch.object(build_index, "INDEX", stale), \
                    contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(build_index.main(["--check"]), 1)


if __name__ == "__main__":
    unittest.main()
