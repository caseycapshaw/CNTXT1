"""Project-as-folder layout: kb_projects.py (which .md is a project note),
kb-folders.sh kb_is_project_note (its shell twin), and project_to_folder.py
(the safe one-project mover). Run: python3 -m unittest discover -s SYSTEM/bin/tests"""
import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import time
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
    f"{P}/archive.md": True,                  # a (badly named) flat note, not the archive folder:
    f"{P}/trails.md": True,                   #   lint 6a reports it, the mover refuses it (reserved)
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
        self.assertEqual(flat, [f"{P}/archive.md", f"{P}/archive/old.md", f"{P}/shed.md", f"{P}/trails.md"])


class MoverTests(unittest.TestCase):
    def run_mover(self, v, *args):
        return subprocess.run([sys.executable, str(BIN / "project_to_folder.py"), "--vault", str(v), *args],
                              capture_output=True, text=True, timeout=120)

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
        self.assertEqual(dry.stdout.replace("would move", "MOVE").replace("would edit", "EDIT").splitlines()[:-1],
                         r.stdout.splitlines()[:-1])
        self.assertIn("[b](../beta/beta.md) [g](../gamma/gamma.md) [o](../archive/old/old.md)",
                      (v / P / "alpha" / "alpha.md").read_text())
        self.assertIn("[a](../alpha/alpha.md#now)", (v / P / "beta" / "beta.md").read_text())
        self.assertIn("[a](../alpha/alpha.md)", (v / P / "gamma" / "gamma.md").read_text())  # links in are re-pointed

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

    # --- known gaps closed (2026-12-09) ---

    def test_incoming_links_across_vault_and_separate_runs(self):
        v = self.vault({f"{P}/alpha.md": NOTE + "[b](beta.md)\n",
                        f"{P}/beta.md": NOTE + "[a](alpha.md)\n",
                        "05 concepts/c.md": "[a](../03%20Projects/alpha.md#x) [b](<../03 Projects/alpha.md> \"T\") "
                                            "[o](./other.md) [[alpha]]\n",
                        "05 concepts/other.md": "o",
                        ".claude/skills/s/SKILL.md": "[a](../../../03%20Projects/alpha.md)\n",
                        "raw/2026-01-01-x.md": "[a](../03%20Projects/alpha.md)\n",
                        "Skills/DO/S.md": "[a](../../03%20Projects/alpha.md)\n",
                        ".obsidian/x.md": "[a](../03%20Projects/alpha.md)\n"})
        (v / "05 concepts" / "crlf.md").write_bytes(b"\xef\xbb\xbf[a](../03%20Projects/alpha.md)\r\nend\r\n")
        r = self.run_mover(v, "alpha", "--write")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((v / "05 concepts" / "c.md").read_text(),
                         "[a](../03%20Projects/alpha/alpha.md#x) [b](<../03 Projects/alpha/alpha.md> \"T\") "
                         "[o](./other.md) [[alpha]]\n")
        self.assertEqual((v / "05 concepts" / "crlf.md").read_bytes(),
                         b"\xef\xbb\xbf[a](../03%20Projects/alpha/alpha.md)\r\nend\r\n")
        self.assertEqual((v / ".claude/skills/s/SKILL.md").read_text(), "[a](../../../03%20Projects/alpha/alpha.md)\n")
        self.assertIn("[a](alpha/alpha.md)", (v / P / "beta.md").read_text())
        for untouched in ("raw/2026-01-01-x.md", "Skills/DO/S.md", ".obsidian/x.md"):
            self.assertIn("03%20Projects/alpha.md)", (v / untouched).read_text(), untouched)
        self.assertIn("WARN left raw/2026-01-01-x.md alone (append-only)", r.stderr)
        # a later run picks up where the first left off, in both directions
        r = self.run_mover(v, "beta", "--write")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("[a](../alpha/alpha.md)", (v / P / "beta" / "beta.md").read_text())
        self.assertIn("[b](../beta/beta.md)", (v / P / "alpha" / "alpha.md").read_text())

    def test_human_and_append_only_text_is_never_rewritten(self):
        link = "[a](../03%20Projects/alpha.md)"
        v = self.vault({f"{P}/alpha.md": NOTE,
                        "SYSTEM/log.md": "- 2026-01-01 — opened [a](../03%20Projects/alpha.md)\n",
                        "SYSTEM/decisions.md": "- ruled " + "[a](../03%20Projects/alpha.md)\n",
                        "SYSTEM/Journal.md": link + "\n",
                        "SYSTEM/skill-impact.md": link + "\n",
                        "SYSTEM/log.d/2026-01.laptop.md": "- " + link.replace("](../", "](../../") + "\n",
                        "Agents/life-coach/journal-log.md": link.replace("](../", "](../../") + "\n",
                        "05 concepts/mine.md": "---\ntype: concept\nauthor_type: human\n---\n" + link + "\n",
                        "05 concepts/mixed.md": "before " + link + "\n> [!human]\n> my words " + link + "\n\nafter " + link + "\n"})
        r = self.run_mover(v, "alpha", "--write")
        self.assertEqual(r.returncode, 0, r.stderr)
        for rel in ("SYSTEM/log.md", "SYSTEM/decisions.md", "SYSTEM/Journal.md", "SYSTEM/skill-impact.md",
                    "SYSTEM/log.d/2026-01.laptop.md", "Agents/life-coach/journal-log.md", "05 concepts/mine.md"):
            self.assertIn("03%20Projects/alpha.md)", (v / rel).read_text(), rel)
            self.assertIn(f"WARN left {rel} alone", r.stderr)
        mixed = (v / "05 concepts" / "mixed.md").read_text()
        self.assertEqual(mixed, "before [a](../03%20Projects/alpha/alpha.md)\n> [!human]\n> my words " + link +
                         "\n\nafter [a](../03%20Projects/alpha/alpha.md)\n")
        self.assertIn("left the > [!human] lines of 05 concepts/mixed.md alone", r.stderr)

    def test_linking_note_vanishing_mid_run_is_a_warning(self):
        v = self.vault({f"{P}/alpha.md": NOTE, "05 concepts/c.md": "[a](../03%20Projects/alpha.md)\n"})
        import project_to_folder as M
        real = M._move

        def rename_then_delete(a, b, vault):
            real(a, b, vault)
            (v / "05 concepts" / "c.md").unlink()
        M._move = rename_then_delete
        try:
            err = io.StringIO()
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                rc = M.main(["--vault", str(v), "alpha", "--write"])
        finally:
            M._move = real
        self.assertEqual(rc, 3)  # links left stale: a script can notice
        self.assertIn("05 concepts/c.md vanished while running — not edited", err.getvalue())

    def test_human_callout_forms_and_frontmatter_scope(self):
        link = "[a](../03%20Projects/alpha.md)"
        new = "[a](../03%20Projects/alpha/alpha.md)"
        cases = {  # note body -> body after the move
            "nested.md": ("> [!note]\n> > [!human]\n> > mine " + link + "\n", None),
            "listed.md": ("- > [!human]\n  > mine " + link + "\n", None),
            "quoted-list.md": ("> - > [!human]\n> mine " + link + "\n", None),
            "list-in-list.md": ("1. - > [!human]\n   mine " + link + "\n", None),
            "yaml-comment.md": ("---\nauthor_type: human  # mine\n---\n" + link + "\n", None),
            "yaml-forms.md": ("--- \nauthor_type : Human\n---\n" + link + "\n", None),
            "yaml-list.md": ("---\nauthor_type: [human]\n---\n" + link + "\n", None),
            "lazy.md": ("> [!human]\n> mine\nlazy " + link + "\n\nafter " + link + "\n",
                        "> [!human]\n> mine\nlazy " + link + "\n\nafter " + new + "\n"),
            "bodyline.md": ("---\ntype: concept\n---\nauthor_type: human\n" + link + "\n",
                            "---\ntype: concept\n---\nauthor_type: human\n" + new + "\n"),
            "assisted.md": ("---\nauthor_type: human-assisted\n---\n" + link + "\n",
                            "---\nauthor_type: human-assisted\n---\n" + new + "\n"),
        }
        v = self.vault({f"{P}/alpha.md": NOTE, **{f"05 concepts/{n}": body for n, (body, _) in cases.items()}})
        r = self.run_mover(v, "alpha", "--write")
        self.assertEqual(r.returncode, 0, r.stderr)
        for name, (body, after) in cases.items():
            with self.subTest(name):
                self.assertEqual((v / "05 concepts" / name).read_text(), after or body)

    def test_moved_note_human_text(self):
        v = self.vault({f"{P}/alpha.md": "---\ntype: project\nauthor_type: human\n---\n[s](alpha/s.md)\n",
                        f"{P}/alpha/s.md": "s",
                        f"{P}/beta.md": NOTE + "[s](beta/s.md)\n> [!human]\n> [s](beta/s.md)\n", f"{P}/beta/s.md": "s"})
        r = self.run_mover(v, "alpha", "--write")
        self.assertEqual(r.returncode, 1)
        self.assertIn(f"refusing {P}/alpha.md: author_type: human", r.stderr)
        r = self.run_mover(v, "beta", "--write")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((v / P / "beta" / "beta.md").read_text(), NOTE + "[s](s.md)\n> [!human]\n> [s](beta/s.md)\n")
        self.assertIn(f"left the > [!human] lines of {P}/beta.md alone", r.stderr)

    def test_same_note_named_twice_moves_once(self):
        v = self.vault({f"{P}/alpha.md": NOTE, "05 concepts/c.md": "[a](../03%20Projects/alpha.md)\n"})
        r = self.run_mover(v, "alpha", f"{P}/alpha.md", "--write")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("1 note(s) moved, 1 linking note(s) edited", r.stdout)
        self.assertEqual((v / "05 concepts/c.md").read_text(), "[a](../03%20Projects/alpha/alpha.md)\n")

    def test_edited_notes_keep_mode_and_mtime(self):
        v = self.vault({f"{P}/alpha.md": NOTE + "[s](alpha/s.md)\n", f"{P}/alpha/s.md": "s",
                        "05 concepts/c.md": "[a](../03%20Projects/alpha.md)\n"})
        old_ns = 1_600_000_000_123_456_789  # not a round number: no float rounding allowed
        for f in (v / P / "alpha.md", v / "05 concepts/c.md"):
            f.chmod(0o640)
            os.utime(f, ns=(old_ns, old_ns))
        r = self.run_mover(v, "alpha", "--write")
        self.assertEqual(r.returncode, 0, r.stderr)
        moved, linking = (v / P / "alpha" / "alpha.md").stat(), (v / "05 concepts/c.md").stat()
        self.assertEqual((moved.st_mode & 0o777, moved.st_mtime_ns), (0o640, old_ns))  # the moved note: as it was
        self.assertEqual((linking.st_mode & 0o777, linking.st_mtime_ns), (0o640, old_ns + 1_000_000))  # own mtime + 1 ms

    def test_long_crlf_frontmatter_is_fast(self):
        fm = "---\r\n" + "".join(f"k{i}: v\r\n" for i in range(60)) + "---\r\n"
        v = self.vault({f"{P}/alpha.md": NOTE})
        (v / "05 concepts").mkdir()
        (v / "05 concepts/c.md").write_bytes((fm + "[a](../03%20Projects/alpha.md)\r\n").encode())
        t = time.monotonic()
        r = self.run_mover(v, "alpha")
        self.assertLess(time.monotonic() - t, 10)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("would edit 05 concepts/c.md", r.stdout)

    def test_unknown_or_malformed_options_are_refused(self):
        v = self.vault({f"{P}/alpha.md": NOTE})
        for args in (("--vault=" + str(v), "alpha"), ("--vault", "--write", "alpha"), ("--force", "alpha")):
            with self.subTest(args=args):
                r = subprocess.run([sys.executable, str(BIN / "project_to_folder.py"), *args],
                                   capture_output=True, text=True)
                self.assertEqual(r.returncode, 2)
        self.assertTrue((v / P / "alpha.md").is_file())

    def test_moved_note_edited_during_the_moves_keeps_the_edit(self):
        # alpha moves first; while it does, an autosave lands in beta (after the batch-wide check)
        v = self.vault({f"{P}/alpha.md": NOTE, f"{P}/beta.md": NOTE + "[s](beta/s.md)\n", f"{P}/beta/s.md": "s"})
        import project_to_folder as M
        real = M._move

        def rename_then_autosave(a, b, vault):
            real(a, b, vault)
            if str(a).endswith("alpha.md"):
                with open(v / P / "beta.md", "a") as fh:
                    fh.write("mine\n")
        M._move = rename_then_autosave
        try:
            err = io.StringIO()
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                rc = M.main(["--vault", str(v), "alpha", "beta", "--write"])
        finally:
            M._move = real
        self.assertEqual(rc, 3)
        self.assertEqual((v / P / "beta" / "beta.md").read_text(), NOTE + "[s](beta/s.md)\nmine\n")
        self.assertIn("was edited during the run", err.getvalue())

    def test_vault_flag_without_a_path_is_refused(self):
        r = subprocess.run([sys.executable, str(BIN / "project_to_folder.py"), "--vault"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("--vault needs a path", r.stderr)

    def test_moved_note_edited_after_the_plan_stops_the_run(self):
        v = self.vault({f"{P}/alpha.md": NOTE + "[s](alpha/s.md)\n", f"{P}/alpha/s.md": "s", f"{P}/beta.md": NOTE})
        import project_to_folder as M
        real = M._blocked

        def edit_then_check(moves, edits):
            with open(v / P / "alpha.md", "a") as fh:
                fh.write("autosaved\n")
            return real(moves, edits)
        M._blocked = edit_then_check
        try:
            err = io.StringIO()
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                rc = M.main(["--vault", str(v), "--all", "--write"])
        finally:
            M._blocked = real
        self.assertEqual(rc, 1)
        self.assertIn(f"changed while planning: {P}/alpha.md", err.getvalue())
        self.assertTrue((v / P / "alpha.md").read_text().endswith("autosaved\n"))
        self.assertTrue((v / P / "beta.md").is_file())  # nothing moved

    def test_hand_kept_templates_beside_mirrors_are_edited(self):
        v = self.vault({f"{P}/alpha.md": NOTE,
                        "Skills/Skill TEMPLATE.md": "[a](../03%20Projects/alpha.md)\n",
                        "Agents/domain-advisor TEMPLATE.md": "[a](../03%20Projects/alpha.md)\n",
                        "Agents/coach.md": "[a](../03%20Projects/alpha.md)\n"})
        r = self.run_mover(v, "alpha", "--write")
        self.assertEqual(r.returncode, 0, r.stderr)
        for rel in ("Skills/Skill TEMPLATE.md", "Agents/domain-advisor TEMPLATE.md"):
            self.assertEqual((v / rel).read_text(), "[a](../03%20Projects/alpha/alpha.md)\n", rel)
        self.assertEqual((v / "Agents/coach.md").read_text(), "[a](../03%20Projects/alpha.md)\n")  # mirror

    def test_angle_bracket_and_titled_links(self):
        v = self.vault({f"{P}/shed.md": NOTE + "[a](<shed/my quote.md>) [b](shed/q.md \"Title\") "
                                              "![c](<shed/my quote.md#top> 'alt') [d](shed/q.md#s (paren)) "
                                              "[e](shed/my%20quote.md)\n",
                        f"{P}/shed/my quote.md": "q", f"{P}/shed/q.md": "q"})
        r = self.run_mover(v, "shed", "--write")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("[a](<my quote.md>) [b](q.md \"Title\") ![c](<my quote.md#top> 'alt') [d](q.md#s (paren)) "
                      "[e](my%20quote.md)", (v / P / "shed" / "shed.md").read_text())

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root ignores permissions")
    def test_permission_problem_refuses_whole_batch(self):
        v = self.vault({f"{P}/alpha.md": NOTE, f"{P}/shed.md": NOTE, f"{P}/shed/q.md": "q",
                        "05 concepts/c.md": "[a](../03%20Projects/alpha.md)\n"})
        ro_dir, ro_file = v / P / "shed", v / "05 concepts" / "c.md"
        ro_dir.chmod(0o555)
        ro_file.chmod(0o444)
        self.addCleanup(ro_dir.chmod, 0o755)  # runs before the vault's rmtree (cleanups are LIFO)
        for extra in ((), ("--write",)):
            r = self.run_mover(v, "--all", *extra)
            with self.subTest(write=bool(extra)):
                self.assertEqual(r.returncode, 1)
                self.assertIn(f"refusing: no write permission on {P}/shed, 05 concepts/c.md", r.stderr)
        self.assertTrue((v / P / "alpha.md").is_file())
        self.assertFalse((v / P / "alpha").exists())
        self.assertTrue((v / P / "shed.md").is_file())

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root ignores permissions")
    def test_read_only_folder_of_a_linking_note_refuses_the_batch(self):
        v = self.vault({f"{P}/alpha.md": NOTE, "05 concepts/c.md": "[a](../03%20Projects/alpha.md)\n"})
        ro_dir = v / "05 concepts"
        ro_dir.chmod(0o555)
        self.addCleanup(ro_dir.chmod, 0o755)
        r = self.run_mover(v, "alpha", "--write")
        self.assertEqual(r.returncode, 1)
        self.assertIn("refusing: no write permission on 05 concepts —", r.stderr)
        self.assertTrue((v / P / "alpha.md").is_file())

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root ignores permissions")
    def test_unreadable_sibling_folder_is_refused_not_a_traceback(self):
        v = self.vault({f"{P}/shed.md": NOTE, f"{P}/shed/q.md": "q"})
        (v / P / "shed").chmod(0o000)
        self.addCleanup((v / P / "shed").chmod, 0o755)
        r = self.run_mover(v, "shed", "--write")
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn(f"refusing {P}/shed.md: can't read {P}/shed/", r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        self.assertTrue((v / P / "shed.md").is_file())

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root ignores permissions")
    def test_unreadable_folder_elsewhere_is_a_warning(self):
        v = self.vault({f"{P}/alpha.md": NOTE, "05 concepts/locked/c.md": "[a](../../03%20Projects/alpha.md)\n"})
        (v / "05 concepts" / "locked").chmod(0o000)
        self.addCleanup((v / "05 concepts" / "locked").chmod, 0o755)
        r = self.run_mover(v, "alpha")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("WARN skipped 05 concepts/locked/: can't read the folder", r.stderr)

    def _with_rename_hook(self, v, hook, *args):
        """Run the mover in-process; hook(src) runs right after each move."""
        import project_to_folder as M
        from unittest import mock
        real = M._move

        def move_then(a, b, vault):
            real(a, b, vault)
            hook(Path(a))
        err = io.StringIO()
        with mock.patch.object(M, "_move", move_then), contextlib.redirect_stderr(err), \
                contextlib.redirect_stdout(io.StringIO()):
            rc = M.main(["--vault", str(v), *args, "--write"])
        return rc, err.getvalue()

    def test_moved_note_vanishing_mid_batch_is_a_warning(self):
        v = self.vault({f"{P}/alpha.md": NOTE + "[b](beta.md)\n", f"{P}/beta.md": NOTE, f"{P}/gamma.md": NOTE})

        def delete_beta(src):
            if src.name == "alpha.md":
                (v / P / "beta.md").unlink()
        rc, err = self._with_rename_hook(v, delete_beta, "alpha", "beta", "gamma")
        self.assertEqual(rc, 3)
        self.assertIn(f"WARN {P}/beta.md not moved (vanished)", err)
        self.assertFalse((v / P / "beta").exists())             # the folder made for it is gone again
        self.assertTrue((v / P / "gamma" / "gamma.md").is_file())  # the batch went on
        self.assertTrue((v / P / "alpha" / "alpha.md").is_file())

    def test_dest_appearing_mid_batch_is_never_overwritten(self):
        # a sync tool delivers beta/beta.md after the plan: beta stays put and every link keeps reaching it
        v = self.vault({f"{P}/alpha.md": NOTE + "[b](beta.md)\n", f"{P}/beta.md": NOTE + "mine [a](alpha.md)\n",
                        "05 concepts/c.md": "[a](../03%20Projects/alpha.md) [b](../03%20Projects/beta.md)\n"})

        def deliver_copy(src):
            if src.name == "alpha.md":
                (v / P / "beta").mkdir()
                (v / P / "beta" / "beta.md").write_text("synced copy [a](../alpha.md)")
        rc, err = self._with_rename_hook(v, deliver_copy, "alpha", "beta")
        self.assertEqual(rc, 3)
        self.assertIn(f"WARN {P}/beta.md not moved ({P}/beta/beta.md appeared meanwhile)", err)
        self.assertEqual((v / P / "beta" / "beta.md").read_text(), "synced copy [a](../alpha.md)")  # not ours
        self.assertIn(f"WARN left {P}/beta/beta.md alone (it appeared during the run); now stale: "
                      "../alpha.md -> ../alpha/alpha.md", err)
        self.assertEqual((v / P / "beta.md").read_text(), NOTE + "mine [a](alpha/alpha.md)\n")  # left behind,
        # its own link follows alpha
        self.assertEqual((v / P / "alpha" / "alpha.md").read_text(), NOTE + "[b](../beta.md)\n")
        self.assertEqual((v / "05 concepts" / "c.md").read_text(),
                         "[a](../03%20Projects/alpha/alpha.md) [b](../03%20Projects/beta.md)\n")

    def _deliver_beta_copy(self, v):
        def hook(src):
            if src.name == "alpha.md":
                (v / P / "beta").mkdir()
                (v / P / "beta" / "beta.md").write_text("synced copy")
        return hook

    def test_note_left_behind_names_its_human_links_correctly(self):
        v = self.vault({f"{P}/alpha.md": NOTE, f"{P}/beta.md": NOTE + "> [!human] see [a](alpha.md)\n"})
        rc, err = self._with_rename_hook(v, self._deliver_beta_copy(v), "alpha", "beta")
        self.assertEqual(rc, 3)
        self.assertIn(f"WARN left the > [!human] lines of {P}/beta.md alone; now stale there: "
                      "alpha.md -> alpha/alpha.md", err)
        self.assertEqual((v / P / "beta.md").read_text(), NOTE + "> [!human] see [a](alpha.md)\n")

    def test_note_left_behind_and_edited_meanwhile_keeps_the_edit(self):
        v = self.vault({f"{P}/alpha.md": NOTE, f"{P}/beta.md": NOTE + "[a](alpha.md)\n"})
        deliver = self._deliver_beta_copy(v)

        def deliver_and_edit(src):
            deliver(src)
            if src.name == "alpha.md":
                with open(v / P / "beta.md", "a") as fh:
                    fh.write("mine\n")
        rc, err = self._with_rename_hook(v, deliver_and_edit, "alpha", "beta")
        self.assertEqual(rc, 3)
        self.assertNotIn("Traceback", err)  # the rescan read the edit: it is kept and the link still follows
        self.assertEqual((v / P / "beta.md").read_text(), NOTE + "[a](alpha/alpha.md)\nmine\n")

    def test_moved_note_human_links_named_with_the_real_target(self):
        v = self.vault({f"{P}/alpha.md": NOTE + "> [!human] see [b](beta.md)\n", f"{P}/beta.md": NOTE})
        rc, err = self._with_rename_hook(v, self._deliver_beta_copy(v), "alpha", "beta")
        self.assertEqual(rc, 3)
        self.assertIn(f"WARN left the > [!human] lines of {P}/alpha/alpha.md alone; now stale there: "
                      "beta.md -> ../beta.md", err)

    def test_human_warning_then_a_failed_edit_still_counts_and_finishes(self):
        # a rescan WARN, then a moved note edited before its link rewrite: counted, no crash
        v = self.vault({f"{P}/alpha.md": NOTE + "[s](alpha/s.md)\n", f"{P}/alpha/s.md": "s",
                        f"{P}/beta.md": NOTE + "> [!human] see [a](alpha.md)\n"})
        deliver = self._deliver_beta_copy(v)

        def deliver_and_edit(src):
            deliver(src)
            if src.name == "alpha.md":
                with open(v / P / "alpha" / "alpha.md", "a") as fh:
                    fh.write("mine\n")
        rc, err = self._with_rename_hook(v, deliver_and_edit, "alpha", "beta")
        self.assertEqual(rc, 3)
        self.assertIn(f"lines of {P}/beta.md alone; now stale there: alpha.md -> alpha/alpha.md", err)
        self.assertIn(f"WARN {P}/alpha/alpha.md was edited during the run", err)
        self.assertNotIn("Traceback", err)

    def test_after_a_skipped_move_other_notes_human_links_are_rescanned(self):
        v = self.vault({f"{P}/alpha.md": NOTE, f"{P}/beta.md": NOTE,
                        "05 concepts/c.md": "> [!human] [a](../03%20Projects/alpha.md) [b](../03%20Projects/beta.md)\n"})
        rc, err = self._with_rename_hook(v, self._deliver_beta_copy(v), "alpha", "beta")
        self.assertEqual(rc, 3)
        after = err.split("rescanning")[1]
        self.assertIn("left the > [!human] lines of 05 concepts/c.md alone; now stale there: "
                      "../03%20Projects/alpha.md -> ../03%20Projects/alpha/alpha.md", after)
        self.assertNotIn("beta", after.split("05 concepts/c.md")[1].splitlines()[0])  # beta didn't move

    def _with_move_patch(self, v, patches, *args):
        import project_to_folder as M
        from unittest import mock
        err = io.StringIO()
        with contextlib.ExitStack() as stack:
            for target, name, value in patches:
                stack.enter_context(mock.patch.object(target, name, value))
            stack.enter_context(contextlib.redirect_stderr(err))
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            rc = M.main(["--vault", str(v), *args, "--write"])
        return rc, err.getvalue()

    def test_dest_written_right_before_the_move_is_not_replaced(self):
        # the copy lands after the plan, as the move starts: the last-moment check catches it
        import project_to_folder as M
        v = self.vault({f"{P}/beta.md": NOTE + "mine\n"})
        real = M._move

        def copy_lands_then_move(a, b, vault):
            b.write_text("synced copy")
            real(a, b, vault)
        rc, err = self._with_move_patch(v, [(M, "_move", copy_lands_then_move)], "beta")
        self.assertEqual(rc, 3)
        self.assertIn(f"WARN {P}/beta.md not moved ({P}/beta/beta.md appeared meanwhile)", err)
        self.assertEqual((v / P / "beta" / "beta.md").read_text(), "synced copy")
        self.assertEqual((v / P / "beta.md").read_text(), NOTE + "mine\n")

    def test_folder_turned_symlink_is_not_moved_into(self):
        outside = Path(tempfile.mkdtemp(prefix="outside-"))
        self.addCleanup(shutil.rmtree, outside, ignore_errors=True)
        v = self.vault({f"{P}/alpha.md": NOTE, f"{P}/beta.md": NOTE})

        def swap_in_symlink(src):
            if src.name == "alpha.md":
                (v / P / "beta").symlink_to(outside, target_is_directory=True)
        rc, err = self._with_rename_hook(v, swap_in_symlink, "alpha", "beta")
        self.assertEqual(rc, 3)
        self.assertIn(f"WARN {P}/beta.md not moved ({P}/beta is now a symlink)", err)
        self.assertTrue((v / P / "beta.md").is_file())
        self.assertEqual(list(outside.iterdir()), [])

    def test_copy_in_a_differently_cased_folder_is_left_alone(self):
        v = self.vault({f"{P}/alpha.md": NOTE, f"{P}/beta.md": NOTE})
        (v / P / "probe").mkdir()
        if not (v / P / "PROBE").exists():
            self.skipTest("case-sensitive filesystem: Beta/ and beta/ are two folders here")

        def deliver_cased_copy(src):
            if src.name == "alpha.md":
                (v / P / "Beta").mkdir()
                (v / P / "Beta" / "beta.md").write_text("synced copy [a](../alpha.md)")
        rc, err = self._with_rename_hook(v, deliver_cased_copy, "alpha", "beta")
        self.assertEqual(rc, 3)
        self.assertEqual((v / P / "Beta" / "beta.md").read_text(), "synced copy [a](../alpha.md)")
        self.assertIn("alone (it appeared during the run)", err)

    def test_all_with_a_slug_is_refused(self):
        v = self.vault({f"{P}/alpha.md": NOTE, f"{P}/beta.md": NOTE})
        r = self.run_mover(v, "--all", "alpha", "--write")
        self.assertEqual(r.returncode, 2)
        self.assertIn("--all takes no slug or path", r.stderr)
        self.assertTrue((v / P / "beta.md").is_file())

    def test_case_only_clash_refused(self):
        v = self.vault({f"{P}/Shed.md": NOTE, f"{P}/shed/q.md": "q", f"{P}/barn.md": NOTE})
        r = self.run_mover(v, "--all", "--write")
        self.assertEqual(r.returncode, 1)
        self.assertIn(f"refusing {P}/Shed.md: name differs only by letter case from {P}/shed", r.stderr)
        self.assertTrue((v / P / "Shed.md").is_file())
        self.assertEqual(sorted(os.listdir(v / P / "shed")), ["q.md"])
        self.assertTrue((v / P / "barn.md").is_file())

    def test_case_only_clash_inside_existing_folder(self):
        v = self.vault({f"{P}/shed.md": NOTE, f"{P}/shed/SHED.md": "other"})
        r = self.run_mover(v, "shed", "--write")
        self.assertEqual(r.returncode, 1)
        self.assertIn(f"refusing to overwrite {P}/shed/", r.stderr)
        self.assertEqual((v / P / "shed" / "SHED.md").read_text(), "other")
        self.assertTrue((v / P / "shed.md").is_file())

    def test_two_notes_differing_only_by_case(self):
        v = self.vault({f"{P}/shed.md": NOTE})
        (v / P / "Shed.md").write_text("other")
        if (v / P / "shed.md").read_text() == "other":
            self.skipTest("case-insensitive filesystem: two such notes can't exist here")
        r = self.run_mover(v, "--all", "--write")
        self.assertEqual(r.returncode, 1)
        self.assertIn(f"refusing {P}/Shed.md: name differs only by letter case from {P}/shed.md", r.stderr)
        self.assertEqual(sorted(os.listdir(v / P)), ["Shed.md", "shed.md"])

    def test_reserved_slug_refused(self):
        for rel in (f"{P}/archive.md", f"{P}/Trails.md", f"{P}/archive/trails.md"):
            with self.subTest(rel=rel):
                v = self.vault({rel: NOTE, f"{P}/barn.md": NOTE, f"{P}/archive/old/old.md": NOTE})
                r = self.run_mover(v, "--all", "--write")
                self.assertEqual(r.returncode, 1)
                self.assertIn(f"refusing {rel}: '{Path(rel).stem}' is a reserved folder name", r.stderr)
                self.assertIn("rename the note", r.stderr)
                self.assertTrue((v / rel).is_file())
                self.assertTrue((v / P / "barn.md").is_file())
                self.assertTrue((v / P / "archive" / "old" / "old.md").is_file())

    def test_no_args_is_usage(self):
        self.assertEqual(self.run_mover(self.vault({}),).returncode, 2)


if __name__ == "__main__":
    unittest.main()
