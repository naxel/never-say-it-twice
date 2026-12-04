import glob
import os
import re
import unittest

from tests import FIXTURES, ROOT, read
from nsit import frontmatter as FM

RULES = sorted(glob.glob(os.path.join(FIXTURES, "rules", "nsit-*.md")))
FORMAT_MD = os.path.join(os.path.dirname(ROOT), "docs", "FORMAT.md")


class RoundTrip(unittest.TestCase):
    def test_three_examples_exist(self):
        self.assertEqual(len(RULES), 3)

    def test_exact_round_trip(self):
        for path in RULES:
            with self.subTest(rule=os.path.basename(path)):
                text = read(path)
                meta, body = FM.split(text)
                self.assertEqual(FM.dump(meta, body), text)

    def test_values(self):
        meta, body = FM.split(read(os.path.join(FIXTURES, "rules", "nsit-no-coauthor.md")))
        self.assertEqual(meta["source"]["kind"], "person")
        self.assertEqual(meta["source"]["who"], "the person")
        self.assertEqual(meta["enforce"]["threshold"], 2)
        self.assertEqual(meta["on"], "Bash(git commit*)")
        self.assertEqual(meta["expires_when"], "never")
        self.assertTrue(body.startswith("Commits in this repo"))
        meta, _ = FM.split(read(os.path.join(FIXTURES, "rules", "nsit-picker-frozen.md")))
        self.assertEqual(meta["paths"], ["index.html"])
        self.assertEqual(meta["refs"], ["index.html#LEVELS"])
        self.assertEqual(meta["expires_when"], "confirmed-by-person: they have tried the picker on the tablet")

    def test_quoting(self):
        meta = {"why": 'has: colon and "quotes"', "n": 7, "s": "7", "paths": ["a, b", "c"], "status": "active"}
        meta2, body = FM.split(FM.dump(meta, "x\n"))
        self.assertEqual(dict(meta2), meta)
        self.assertEqual(body, "x\n")

    def test_errors(self):
        for bad in ("---\nno colon here\n---\n", "---\n  orphan: 1\n---\n", "---\nk: [\"a\"\n---\n", "---\nk: v\n"):
            with self.subTest(bad=bad):
                with self.assertRaises(FM.FrontmatterError):
                    FM.split(bad)

    def test_no_frontmatter(self):
        self.assertEqual(FM.split("just text\n"), ({}, "just text\n"))

    @unittest.skipUnless(os.path.exists(FORMAT_MD), "docs/ not shipped with the plugin")
    def test_fixtures_match_format_md(self):
        blocks = re.findall(r"```md\n(---\n.*?)```", read(FORMAT_MD), re.S)
        fixtures = [read(p) for p in RULES]
        self.assertEqual(sorted(blocks), sorted(fixtures))


if __name__ == "__main__":
    unittest.main()
