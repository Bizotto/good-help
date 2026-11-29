import contextlib
import io
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import write

import slop_check
from slop_check import RULES, check_block, parse_diff


def rules_hit(path: str, *lines: str) -> set[str]:
    block = list(enumerate(lines, start=1))
    return {f.rule for f in check_block(path, block, RULES)}


class RuleTests(unittest.TestCase):
    def test_conversation_leak_in_comment(self):
        self.assertIn("conversation-leak", rules_hit("a.py", "# Here's the updated code"))
        self.assertIn("conversation-leak", rules_hit("a.ts", "// I hope this helps!"))
        self.assertIn("conversation-leak", rules_hit("README.md", "Let me know if you need anything else."))

    def test_conversation_phrase_in_string_is_not_flagged(self):
        self.assertNotIn("conversation-leak", rules_hit("a.py", 'msg = "here is the updated price"'))

    def test_placeholder(self):
        self.assertIn("placeholder", rules_hit("a.py", "    # TODO: implement retry"))
        self.assertIn("placeholder", rules_hit("a.ts", "// ... existing code ..."))
        self.assertIn("placeholder", rules_hit("a.go", "// rest of the implementation"))
        self.assertNotIn("placeholder", rules_hit("a.py", "# TODO(#123): drop after v2 migration"))

    def test_not_implemented(self):
        self.assertIn("not-implemented", rules_hit("a.py", "    raise NotImplementedError"))
        self.assertNotIn("not-implemented", rules_hit("a.py", "    raise NotImplementedError  # slop-ok: abstract"))

    def test_swallowed_exception_python_single_and_multi_line(self):
        self.assertIn("swallowed-exception", rules_hit("a.py", "except Exception: pass"))
        self.assertIn("swallowed-exception", rules_hit("a.py", "try:", "    x()", "except:", "    pass"))
        self.assertNotIn("swallowed-exception", rules_hit("a.py", "except ValueError:", "    log.warning('bad')"))

    def test_swallowed_exception_js(self):
        self.assertIn("swallowed-exception", rules_hit("a.ts", "try { x() } catch (e) {}"))
        self.assertIn("swallowed-exception", rules_hit("a.js", "p.catch(() => {})"))

    def test_debug_leftovers(self):
        self.assertIn("debug-leftover", rules_hit("a.ts", 'console.log("x", y)'))
        self.assertIn("debug-leftover", rules_hit("a.py", "breakpoint()"))
        self.assertIn("debug-leftover", rules_hit("a.py", 'print(f"{value=}")'))
        self.assertNotIn("debug-leftover", rules_hit("a.py", 'print("Usage: tool FILE")'))
        self.assertNotIn("debug-leftover", rules_hit("a.py", 'logger.debug("x")'))

    def test_escape_hatches(self):
        self.assertIn("ts-escape-hatch", rules_hit("a.ts", "const a = b as any;"))
        self.assertIn("ts-escape-hatch", rules_hit("a.ts", "// @ts-ignore"))
        self.assertIn("ts-escape-hatch", rules_hit("a.ts", "// eslint-disable-next-line no-console"))
        self.assertNotIn("ts-escape-hatch", rules_hit("a.ts", "// eslint-disable-next-line no-console -- CLI output"))
        self.assertIn("ts-escape-hatch", rules_hit("a.py", "x = y  # type: ignore"))
        self.assertNotIn("ts-escape-hatch", rules_hit("a.py", "x = y  # type: ignore[attr-defined]"))

    def test_narration_and_obvious_comments(self):
        self.assertIn("narration-comment", rules_hit("a.py", "# Step 1: load the config"))
        self.assertIn("narration-comment", rules_hit("a.ts", "// Now we sort the list"))
        self.assertIn("obvious-comment", rules_hit("a.py", "# increment the counter"))
        self.assertNotIn("narration-comment", rules_hit("a.py", "# Retries are capped because the API bills per call"))

    def test_buzzword_and_emoji(self):
        self.assertIn("buzzword", rules_hit("README.md", "A seamless way to leverage data."))
        self.assertIn("emoji-heading", rules_hit("README.md", "## \U0001f680 Features"))
        self.assertNotIn("buzzword", rules_hit("a.py", "robust = True"))

    def test_secret_and_merge_marker(self):
        aws = "AKIA" + "ABCDEFGHIJKLMNOP"
        self.assertIn("secret", rules_hit("a.py", f'KEY = "{aws}"'))
        self.assertIn("secret", rules_hit("a.pem", "-----BEGIN RSA " + "PRIVATE KEY-----"))
        self.assertIn("merge-marker", rules_hit("a.py", "<<<<<<< HEAD"))
        self.assertNotIn("merge-marker", rules_hit("doc.md", "======="))

    def test_commented_out_code_needs_three_lines(self):
        self.assertIn("commented-out-code", rules_hit("a.py", "# x = load()", "# if x:", "#     return x"))
        self.assertNotIn("commented-out-code", rules_hit("a.py", "# x = load()", "real = 1"))

    def test_slop_ok_silences_line(self):
        self.assertEqual(rules_hit("a.ts", 'console.log("ready")  // slop-ok: CLI banner'), set())

    def test_clean_code_has_no_findings(self):
        code = [
            "def total(items):",
            '    """Sum line totals; prices are integer cents to avoid float drift."""',
            "    return sum(i.price * i.qty for i in items)",
        ]
        self.assertEqual(rules_hit("a.py", *code), set())


class DiffTests(unittest.TestCase):
    def test_parse_diff_tracks_new_line_numbers(self):
        diff = (
            "diff --git a/x.py b/x.py\n--- a/x.py\n+++ b/x.py\n"
            "@@ -1,2 +1,3 @@\n line1\n+added2\n line3\n@@ -10,0 +11,2 @@\n+a11\n+a12\n"
        )
        self.assertEqual(parse_diff(diff), {"x.py": [(2, "added2"), (11, "a11"), (12, "a12")]})

    def test_deleted_file_is_ignored(self):
        diff = "--- a/x.py\n+++ /dev/null\n@@ -1 +0,0 @@\n-gone\n"
        self.assertEqual(parse_diff(diff), {})


class CliTests(unittest.TestCase):
    def run_cli(self, *args: str, cwd: Path) -> tuple[int, str]:
        out = io.StringIO()
        old = os.getcwd()
        os.chdir(cwd)
        try:
            with contextlib.redirect_stdout(out):
                code = slop_check.main(list(args))
        finally:
            os.chdir(old)
        return code, out.getvalue()

    def test_exit_codes_and_strict(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write(root, "warn.ts", 'console.log("x")\n')
            self.assertEqual(self.run_cli("warn.ts", cwd=root)[0], 0)
            self.assertEqual(self.run_cli("--strict", "warn.ts", cwd=root)[0], 1)
            write(root, "err.py", "# I hope this helps\n")
            self.assertEqual(self.run_cli("err.py", cwd=root)[0], 1)

    def test_slopignore_and_disable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write(root, "docs/examples.md", "I hope this helps\n")
            write(root, ".slopignore", "docs/\n")
            self.assertEqual(self.run_cli(".", cwd=root)[0], 0)
            write(root, "a.py", "# I hope this helps\n")
            self.assertEqual(self.run_cli("--disable", "conversation-leak", "a.py", cwd=root)[0], 0)

    @unittest.skipUnless(subprocess.run(["git", "--version"], capture_output=True).returncode == 0, "git missing")
    def test_staged_mode_checks_only_added_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env = {
                **os.environ,
                "GIT_AUTHOR_NAME": "t",
                "GIT_AUTHOR_EMAIL": "t@example.com",
                "GIT_COMMITTER_NAME": "t",
                "GIT_COMMITTER_EMAIL": "t@example.com",
            }

            def git(*a):
                subprocess.run(["git", *a], cwd=root, check=True, capture_output=True, env=env)

            git("init", "-q")
            write(root, "a.py", "# I hope this helps\n")  # legacy slop, already committed
            git("add", ".")
            git("commit", "-qm", "init")
            write(root, "a.py", "# I hope this helps\nvalue = 1\n")
            git("add", ".")
            self.assertEqual(self.run_cli("--staged", cwd=root)[0], 0)
            write(root, "a.py", "# I hope this helps\nvalue = 1\n# Here's the updated code\n")
            git("add", ".")
            code, out = self.run_cli("--staged", cwd=root)
            self.assertEqual(code, 1)
            self.assertIn("a.py:3", out)


if __name__ == "__main__":
    unittest.main()
