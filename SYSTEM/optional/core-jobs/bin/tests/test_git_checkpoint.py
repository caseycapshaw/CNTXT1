#!/usr/bin/env python3
"""One git writer (SYSTEM/SCHEMA.md): bin/git-checkpoint commits only on the writer host named in
SYSTEM/writer-host.conf. Run: python3 -m unittest discover -s bin/tests"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHECKPOINT = HERE.parent / "git-checkpoint"
LOG_LINE = HERE.parents[3] / "bin" / "log-line"


def git(v, *args):
    return subprocess.run(["git", "-C", str(v), *args], check=True, capture_output=True, text=True).stdout


class GitCheckpointWriterTests(unittest.TestCase):
    def setUp(self):
        self.v = Path(tempfile.mkdtemp(prefix="ckptv-"))
        self.addCleanup(shutil.rmtree, self.v, ignore_errors=True)
        (self.v / "SYSTEM/bin").mkdir(parents=True)
        shutil.copy(LOG_LINE, self.v / "SYSTEM/bin/log-line")
        (self.v / "SYSTEM/writer-host.conf").write_text("host=writer-box\n")
        git(self.v, "init", "-q")
        git(self.v, "config", "user.name", "Test")
        git(self.v, "config", "user.email", "test@example.com")
        (self.v / "note.md").write_text("an edit\n")

    def run_it(self, host):
        env = dict(os.environ, VAULT=str(self.v), LOG_LINE_HOST=host, CHECKPOINT_PUSH="0")
        return subprocess.run(["bash", str(CHECKPOINT)], capture_output=True, text=True, env=env)

    def commits(self):
        r = subprocess.run(["git", "-C", str(self.v), "rev-list", "--count", "HEAD"], capture_output=True, text=True)
        return int(r.stdout.strip()) if r.returncode == 0 else 0

    def test_refuses_off_the_writer_host(self):
        r = self.run_it("laptop")
        self.assertEqual(r.returncode, 1)
        self.assertIn("only the writer host (writer-box) commits", r.stderr)
        self.assertEqual(self.commits(), 0)

    def test_single_machine_vault_commits_anywhere(self):
        (self.v / "SYSTEM/writer-host.conf").unlink()
        r = self.run_it("laptop")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.commits(), 1)

    def test_commits_on_the_writer_host(self):
        r = self.run_it("writer-box")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.commits(), 1)


if __name__ == "__main__":
    unittest.main()
