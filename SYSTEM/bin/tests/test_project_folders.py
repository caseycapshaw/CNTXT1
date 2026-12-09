"""Project-as-folder layout: kb_projects.py (which .md is a project note),
kb-folders.sh kb_is_project_note (its shell twin), and project_to_folder.py
(the safe one-project mover). Run: python3 -m unittest discover -s SYSTEM/bin/tests"""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BIN))
import kb_projects as K  # noqa: E402

P = K.PROJECTS
NOTE = "---\ntype: project\ndescription: x.\nupdated: 2026-01-01\narea: \"[[home]]\"\n---\n"

# rel path -> is it a project note?
CASES = {
    f"{P}/shed/shed.md": True,
    f"{P}/shed.md": True,                     # legacy flat: still a note (lint 6a reports it)
    f"{P}/archive/old/old.md": True,
    f"{P}/archive/old.md": True,
    f"{P}/shed/notes.md": False,              # supporting file
    f"{P}/shed/drafts/drafts.md": False,      # too deep
    f"{P}/index.md": False,
    f"{P}/Project TEMPLATE.md": False,
    f"{P}/trails/shed-trail.md": False,
    f"{P}/trails/trails.md": False,
    f"{P}/archive/index.md": False,
    f"{P}/shed/shed.sync-conflict-20260101-x.md": False,
    f"{P}/.hidden/.hidden.md": False,
    "05 concepts/shed.md": False,
}


def make_vault(files: dict) -> Path:
    root = Path(tempfile.mkdtemp(prefix="projv-"))
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return root


class RuleTests(unittest.TestCase):
    def test_is_project_rel(self):
        for rel, want in CASES.items():
            with self.subTest(rel=rel):
                self.assertEqual(K.is_project_rel(rel), want)

    def test_shell_twin_agrees(self):
        v = make_vault({rel: NOTE for rel in CASES})
        self.addCleanup(shutil.rmtree, v, ignore_errors=True)
        for rel, want in CASES.items():
            if not rel.startswith(P + "/"):
                continue
            base = f"{P}/archive" if rel.startswith(f"{P}/archive/") else P
            r = subprocess.run(["bash", "-c", f'. "{BIN}/kb-folders.sh"; kb_is_project_note "$1" "$2"', "_", rel, base],
                               cwd=v)
            with self.subTest(rel=rel):
                self.assertEqual(r.returncode == 0, want)

    def test_project_notes_and_flat(self):
        v = make_vault({rel: NOTE for rel in CASES})
        self.addCleanup(shutil.rmtree, v, ignore_errors=True)
        got = sorted(p.relative_to(v).as_posix() for p in K.all_project_notes(v / P))
        self.assertEqual(got, sorted(r for r, ok in CASES.items() if ok))
        flat = sorted(p.relative_to(v).as_posix() for p in K.flat_project_notes(v / P))
        self.assertEqual(flat, [f"{P}/archive/old.md", f"{P}/shed.md"])


class MoverTests(unittest.TestCase):
    def run_mover(self, v, *args):
        return subprocess.run([sys.executable, str(BIN / "project_to_folder.py"), "--vault", str(v), *args],
                              capture_output=True, text=True)

    def vault(self, files):
        v = make_vault(files)
        self.addCleanup(shutil.rmtree, v, ignore_errors=True)
        return v

    def test_dry_run_changes_nothing(self):
        v = self.vault({f"{P}/shed.md": NOTE})
        r = self.run_mover(v, "--all")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(f"would move {P}/shed.md -> {P}/shed/shed.md", r.stdout)
        self.assertTrue((v / P / "shed.md").is_file())
        self.assertFalse((v / P / "shed").exists())

    def test_all_write_moves_live_and_archive_and_keeps_body(self):
        v = self.vault({f"{P}/shed.md": NOTE + "body\n", f"{P}/archive/old.md": NOTE,
                        f"{P}/done/done.md": NOTE})
        r = self.run_mover(v, "--all", "--write")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((v / P / "shed" / "shed.md").read_text(), NOTE + "body\n")
        self.assertTrue((v / P / "archive" / "old" / "old.md").is_file())
        self.assertFalse((v / P / "shed.md").exists())
        self.assertIn("2 note(s) moved", r.stdout)

    def test_moves_into_existing_sibling_folder_and_rewrites_links(self):
        v = self.vault({f"{P}/shed.md": NOTE + "[quote](shed/quote.md) [map](../SYSTEM/map.md) [[home]] [gone](nope.md)\n",
                        f"{P}/shed/quote.md": "q", "SYSTEM/map.md": "m"})
        r = self.run_mover(v, "shed", "--write")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("(into existing folder)", r.stdout)
        text = (v / P / "shed" / "shed.md").read_text()
        self.assertIn("[quote](quote.md)", text)
        self.assertIn("[map](../../SYSTEM/map.md)", text)
        self.assertIn("[[home]] [gone](nope.md)", text)
        self.assertEqual((v / P / "shed" / "quote.md").read_text(), "q")

    def test_refuses_to_overwrite(self):
        v = self.vault({f"{P}/shed.md": NOTE, f"{P}/shed/shed.md": "other", f"{P}/barn.md": NOTE})
        r = self.run_mover(v, "--all", "--write")
        self.assertEqual(r.returncode, 1)
        self.assertIn("refusing", r.stderr)
        self.assertEqual((v / P / "shed" / "shed.md").read_text(), "other")
        self.assertTrue((v / P / "barn.md").is_file())  # nothing moves if any one is refused

    def test_refuses_non_project_paths(self):
        v = self.vault({"05 concepts/x.md": NOTE, f"{P}/index.md": "i"})
        for arg in ("05 concepts/x.md", f"{P}/index.md", "missing-slug"):
            with self.subTest(arg=arg):
                r = self.run_mover(v, arg, "--write")
                self.assertEqual(r.returncode, 1)
                self.assertIn("not a flat project note", r.stderr)

    def test_links_between_projects_in_one_batch(self):
        v = self.vault({f"{P}/alpha.md": NOTE + "[b](beta.md) [g](gamma/gamma.md) [o](archive/old.md)\n",
                        f"{P}/beta.md": NOTE + "[a](alpha.md#now)\n",
                        f"{P}/gamma/gamma.md": NOTE + "[a](../alpha.md)\n",
                        f"{P}/archive/old.md": NOTE})
        dry = self.run_mover(v, "--all")
        r = self.run_mover(v, "--all", "--write")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(dry.stdout.replace("would move", "MOVE").splitlines()[:-1], r.stdout.splitlines()[:-1])
        self.assertIn("[b](../beta/beta.md) [g](../gamma/gamma.md) [o](../archive/old/old.md)",
                      (v / P / "alpha" / "alpha.md").read_text())
        self.assertIn("[a](../alpha/alpha.md#now)", (v / P / "beta" / "beta.md").read_text())
        self.assertIn("[a](../alpha.md)", (v / P / "gamma" / "gamma.md").read_text())  # not in the batch: untouched

    def test_crlf_is_kept(self):
        v = self.vault({})
        (v / P).mkdir(parents=True)
        (v / P / "shed.md").write_bytes(NOTE.replace("\n", "\r\n").encode() + b"[q](shed/q.md)\r\nend\r\n")
        (v / P / "shed").mkdir()
        (v / P / "shed" / "q.md").write_text("q")
        r = self.run_mover(v, "--all", "--write")
        self.assertEqual(r.returncode, 0, r.stderr)
        data = (v / P / "shed" / "shed.md").read_bytes()
        self.assertIn(b"[q](q.md)\r\nend\r\n", data)
        self.assertNotIn(b"\n", data.replace(b"\r\n", b""))

    def test_undecodable_note_refused_before_any_move(self):
        v = self.vault({f"{P}/alpha.md": NOTE})
        (v / P / "beta.md").write_bytes(NOTE.encode() + b"\xff\xfe bad\n")
        r = self.run_mover(v, "--all", "--write")
        self.assertEqual(r.returncode, 1)
        self.assertIn(f"refusing {P}/beta.md: not valid UTF-8", r.stderr)
        self.assertTrue((v / P / "alpha.md").is_file())
        self.assertFalse((v / P / "alpha").exists())

    def test_symlinked_note_refused(self):
        v = self.vault({"elsewhere/real.md": NOTE, f"{P}/alpha.md": NOTE})
        (v / P / "linked.md").symlink_to(v / "elsewhere" / "real.md")
        r = self.run_mover(v, "--all", "--write")
        self.assertEqual(r.returncode, 1)
        self.assertIn(f"refusing {P}/linked.md: symlink — move it by hand", r.stderr)
        self.assertTrue((v / P / "linked.md").is_symlink())
        self.assertTrue((v / P / "alpha.md").is_file())

    def test_no_args_is_usage(self):
        self.assertEqual(self.run_mover(self.vault({}),).returncode, 2)


if __name__ == "__main__":
    unittest.main()
