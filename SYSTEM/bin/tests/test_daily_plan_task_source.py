"""daily-plan.sh's read_task_source: which warning the morning plan shows when
task_source.py can't say where tasks live. Runs that one shell function alone,
against the real task_source.py, a broken stand-in, or none."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "SYSTEM/optional/automation/daily-plan.sh"
FUNC = re.search(r"^read_task_source\(\) \{\n.*?^\}\n", SCRIPT.read_text(encoding="utf-8"), re.M | re.S).group(0)


class ReadTaskSourceTests(unittest.TestCase):
    def vault(self, conf=None, ts="real"):
        v = Path(tempfile.mkdtemp(prefix="dp-"))
        self.addCleanup(shutil.rmtree, v, ignore_errors=True)
        (v / "SYSTEM/bin").mkdir(parents=True)
        if ts == "real":
            shutil.copy(ROOT / "SYSTEM/bin/task_source.py", v / "SYSTEM/bin/task_source.py")
        elif ts:
            (v / "SYSTEM/bin/task_source.py").write_text(ts, encoding="utf-8")
        if conf is not None:
            (v / "SYSTEM/task-source.conf").write_text(conf, encoding="utf-8")
        return v

    def run_func(self, v):
        script = FUNC + 'read_task_source; printf "%s\\n%s" "$task_src" "$conf_note"'
        r = subprocess.run(["bash", "-c", script], capture_output=True, text=True, timeout=60,
                           env={"PATH": os.path.dirname(sys.executable) + os.pathsep + os.environ.get("PATH", ""),
                                "VAULT": str(v), "ts": str(v / "SYSTEM/bin/task_source.py")})
        self.assertEqual(r.returncode, 0, r.stderr)
        src, _, note = r.stdout.partition("\n")
        return src, note

    def test_external_conf_is_read(self):
        self.assertEqual(self.run_func(self.vault("source=external\n")), ("external", ""))

    def test_no_conf_means_notes(self):
        self.assertEqual(self.run_func(self.vault()), ("notes", ""))

    def test_malformed_conf_says_the_conf_has_an_error(self):
        src, note = self.run_func(self.vault("source=bogus\n"))
        self.assertEqual(src, "notes")
        self.assertIn("task-source.conf has an error", note)

    def test_crashing_script_says_it_failed_to_run(self):
        src, note = self.run_func(self.vault("source=external\n", ts="raise SystemExit(1)\n"))
        self.assertEqual(src, "notes")
        self.assertIn("task_source.py failed to run (exit 1)", note)
        self.assertNotIn("conf has an error", note)

    def test_exit_2_without_a_conf_is_not_blamed_on_the_conf(self):
        src, note = self.run_func(self.vault(ts="raise SystemExit(2)\n"))
        self.assertIn("failed to run (exit 2)", note)

    def test_vault_older_than_task_source_is_silent(self):
        self.assertEqual(self.run_func(self.vault("source=external\n", ts=None)), ("notes", ""))


if __name__ == "__main__":
    unittest.main()
