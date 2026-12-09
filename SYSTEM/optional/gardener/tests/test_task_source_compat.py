"""The gardener's machine-written to-dos must pass lint check 22 when the KB's
task source is external (SYSTEM/task-source.conf source=external): every
`#action` line it tells the model to write carries `#auto`."""
import datetime as dt
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
BIN = HERE.parents[1] / "bin"
sys.path.insert(0, str(BIN))
import gardener as g  # noqa: E402
import task_source as T  # noqa: E402


class GardenerExternalSourceTests(unittest.TestCase):
    def test_every_prompted_action_is_machine_made(self):
        prompts = [v for k, v in vars(g).items() if k.endswith("_PROMPT") and isinstance(v, str)]
        prompts.append((HERE / "PROMPTS.md").read_text(encoding="utf-8"))
        for text in prompts:
            for span in re.findall(r"`([^`]*#action[^`]*)`", text):
                with self.subTest(span=span):
                    self.assertIn("#auto", span)

    def test_inbox_fallthrough_line_passes_check_22(self):
        line = re.search(r"`(- \[ \] [^`]*#action[^`]*)`", g.INBOX_PROMPT).group(1)
        written = line.replace("<the gap>", "No branch fits Inbox item.md")
        v = Path(tempfile.mkdtemp(prefix="gts-"))
        self.addCleanup(shutil.rmtree, v, ignore_errors=True)
        (v / "SYSTEM" / "bin").mkdir(parents=True)
        shutil.copy(BIN / "kb-folders.json", v / "SYSTEM" / "bin" / "kb-folders.json")
        (v / "SYSTEM" / "task-source.conf").write_text("source=external\n", encoding="utf-8")
        cache = v / "SYSTEM" / ".cache"
        cache.mkdir()
        (cache / "task-mirror.json").write_text(json.dumps(
            {"version": 1, "generated": dt.datetime.now(dt.timezone.utc).isoformat(), "records": []}), encoding="utf-8")
        note = v / "05 concepts" / "kb-systems.md"
        note.parent.mkdir()
        note.write_text("# KB systems\n\n" + written + "\n", encoding="utf-8")
        self.assertEqual(T.lint_findings(v), [])
        self.assertEqual([r["text"] for r in T.records(v)], ["No branch fits Inbox item.md"])


if __name__ == "__main__":
    unittest.main()
