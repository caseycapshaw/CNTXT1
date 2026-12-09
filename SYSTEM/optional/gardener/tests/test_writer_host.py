"""One git writer (SYSTEM/SCHEMA.md): the gardener commits, so off the writer
host named in SYSTEM/writer-host.conf it refuses to run."""
import contextlib
import io
import os
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gardener as g  # noqa: E402
from vaultfixture import make_vault  # noqa: E402

LOG_LINE = HERE.parents[1] / "bin" / "log-line"


class WriterHostTests(unittest.TestCase):
    def setUp(self):
        self.vault = make_vault()
        self.addCleanup(shutil.rmtree, self.vault, ignore_errors=True)
        (self.vault / "SYSTEM" / "bin").mkdir(parents=True, exist_ok=True)
        shutil.copy(LOG_LINE, self.vault / "SYSTEM" / "bin" / "log-line")
        (self.vault / "SYSTEM" / "writer-host.conf").write_text("host=writer-box\n", encoding="utf-8")

    def run_main(self, host):
        err = io.StringIO()
        env = {"VAULT": str(self.vault), "LOG_LINE_HOST": host}
        with mock.patch.dict(os.environ, env), mock.patch.object(g, "run") as run, \
                contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            run.return_value = {"mode": "propose", "stages": []}
            code = g.main(["--mode", "propose"])
        return code, run.called, err.getvalue()

    def test_refuses_off_the_writer_host(self):
        code, ran, err = self.run_main("laptop")
        self.assertEqual(code, 2)
        self.assertFalse(ran)
        self.assertIn("writer-box", err)

    def test_single_machine_vault_runs_anywhere(self):
        (self.vault / "SYSTEM" / "writer-host.conf").unlink()
        code, ran, _ = self.run_main("laptop")
        self.assertEqual(code, 0)
        self.assertTrue(ran)

    def test_runs_on_the_writer_host(self):
        code, ran, _ = self.run_main("writer-box")
        self.assertEqual(code, 0)
        self.assertTrue(ran)


if __name__ == "__main__":
    unittest.main()
