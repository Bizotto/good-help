"""Pre-commit templates must reference hook ids that exist at the pinned rev.

The offline test keeps every config on the same rev per repo. The online test
fetches each repo's .pre-commit-hooks.yaml at that rev; it runs when
GOOD_HELP_NETWORK_TESTS=1 (set in CI).
"""

import os
import re
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIGS = [ROOT / ".pre-commit-config.yaml", *sorted((ROOT / "skills/good-help/assets/pre-commit").glob("*.yaml"))]


def pinned_hooks() -> dict[tuple[str, str], set[str]]:
    """Map (github repo, rev) -> hook ids used, across all configs."""
    found: dict[tuple[str, str], set[str]] = {}
    for config in CONFIGS:
        repo = rev = None
        for line in config.read_text(encoding="utf-8").splitlines():
            if m := re.match(r"\s*- repo: https://github.com/(\S+)", line):
                repo, rev = m.group(1), None
            elif line.strip().startswith("- repo:"):
                repo = None  # local hooks
            elif repo and (m := re.match(r"\s*rev: (\S+)", line)):
                rev = m.group(1)
            elif repo and rev and (m := re.match(r"\s*- id: (\S+)", line)):
                found.setdefault((repo, rev), set()).add(m.group(1))
    return found


class HookRevTests(unittest.TestCase):
    def test_one_rev_per_repo(self):
        revs: dict[str, set[str]] = {}
        for repo, rev in pinned_hooks():
            revs.setdefault(repo, set()).add(rev)
        drift = {repo: sorted(r) for repo, r in revs.items() if len(r) > 1}
        self.assertEqual(drift, {}, "the same hook repo is pinned to different revs")

    @unittest.skipUnless(os.environ.get("GOOD_HELP_NETWORK_TESTS") == "1", "set GOOD_HELP_NETWORK_TESTS=1")
    def test_hook_ids_exist_at_pinned_rev(self):
        missing = []
        for (repo, rev), ids in sorted(pinned_hooks().items()):
            url = f"https://raw.githubusercontent.com/{repo}/{rev}/.pre-commit-hooks.yaml"
            with urllib.request.urlopen(url, timeout=30) as resp:
                text = resp.read().decode("utf-8")
            available = set(re.findall(r"^-\s+id:\s*(\S+)", text, re.MULTILINE))
            missing += [f"{repo}@{rev}: {hook}" for hook in sorted(ids - available)]
        self.assertEqual(missing, [], "hook ids not present at the pinned rev; bump rev or rename the hook")


if __name__ == "__main__":
    unittest.main()
