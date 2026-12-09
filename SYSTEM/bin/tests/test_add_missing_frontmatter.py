"""add_missing_frontmatter.py: prepends a minimal v2 block to day notes and raw
captures that have none, never touching a body.
Run: python3 -m unittest discover -s SYSTEM/bin/tests"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent.parent
DAILY = json.loads((BIN / "kb-folders.json").read_text())["daily"]

FILES = {
    f"{DAILY}/2026-01-01.md": b"# Thursday\n- did things\n",
    f"{DAILY}/2026-W01/2026-01-02.md": b"week rollup day\r\nsecond line\r\n",
    f"{DAILY}/scratch.md": b"no date here\n",
    "raw/2026-01-03-quote.md": b"---not a fence\nThe quote.\n",
    "raw/sub/notes.md": b"\xef\xbb\xbfundated capture\n",
    "raw/2026-01-04-has.md": b"---\ntype: raw\n---\nkeep\n",
    "raw/index.md": b"# generated\n",
}


class BackfillTests(unittest.TestCase):
    def setUp(self):
        self.v = Path(tempfile.mkdtemp(prefix="fmv-"))
        self.addCleanup(shutil.rmtree, self.v, ignore_errors=True)
        for rel, data in FILES.items():
            p = self.v / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)

    def run_tool(self, *args):
        return subprocess.run([sys.executable, str(BIN / "add_missing_frontmatter.py"), "--vault", str(self.v), *args],
                              capture_output=True, text=True)

    def read(self, rel):
        return (self.v / rel).read_bytes()

    def test_dry_run_writes_nothing(self):
        r = self.run_tool()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("4 file(s) to update", r.stdout)
        for rel, data in FILES.items():
            self.assertEqual(self.read(rel), data)

    def test_write_prepends_minimal_blocks_and_keeps_bodies(self):
        r = self.run_tool("--write")
        self.assertEqual(r.returncode, 0, r.stderr)
        want = {
            f"{DAILY}/2026-01-01.md": b"---\ntype: daily\ndate: 2026-01-01\n---\n",
            f"{DAILY}/2026-W01/2026-01-02.md": b"---\r\ntype: daily\r\ndate: 2026-01-02\r\n---\r\n",
            "raw/2026-01-03-quote.md": b"---\ntype: raw\ncaptured: 2026-01-03\n---\n",
        }
        for rel, block in want.items():
            with self.subTest(rel=rel):
                self.assertEqual(self.read(rel), block + FILES[rel])  # body byte for byte
        # a BOM stays first, ahead of the block; the rest of the body is unchanged
        self.assertEqual(self.read("raw/sub/notes.md"), b"\xef\xbb\xbf---\ntype: raw\n---\nundated capture\n")
        for rel in (f"{DAILY}/scratch.md", "raw/2026-01-04-has.md", "raw/index.md"):
            self.assertEqual(self.read(rel), FILES[rel])
        self.assertIn(f"SKIP {DAILY}/scratch.md", r.stdout)
        self.assertIn("0 file(s) to update", self.run_tool().stdout)  # idempotent

    def test_symlinks_are_never_written_through(self):
        target = self.v / "outside.md"
        target.write_bytes(b"outside body\n")
        (self.v / "raw/2026-01-05-link.md").symlink_to(target)
        r = self.run_tool("--write")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("2026-01-05-link.md", r.stdout)
        self.assertEqual(target.read_bytes(), b"outside body\n")
        self.assertTrue((self.v / "raw/2026-01-05-link.md").is_symlink())

    @unittest.skipUnless(shutil.which("uv"), "uv not installed")
    def test_result_validates(self):
        self.run_tool("--write")
        (self.v / f"{DAILY}/scratch.md").unlink()
        (self.v / "SYSTEM").mkdir()
        (self.v / "SYSTEM/tags.md").write_text("| Tag | Meaning |\n| :-- | :-- |\n| `home` | house |\n")
        repo = BIN.parents[1]
        r = subprocess.run(["uv", "run", "--project", str(repo), "python", str(BIN / "validate_frontmatter.py"),
                            "--coverage", "--summary", "--vault", str(self.v)], capture_output=True, text=True, cwd=repo)
        self.assertEqual(r.stdout.strip(), "coverage: 0 issues in 0 files; 0 unknown tags")


if __name__ == "__main__":
    unittest.main()
