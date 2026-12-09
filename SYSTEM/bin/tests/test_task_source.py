"""Task-source switch: task_source.py (conf, mirror, records, lint check 22),
task_outbox.py, and every consumer in external mode against a fixture mirror.
Notes mode (the default) must behave exactly as before — see NotesModeTests.
Run: python3 -m unittest discover -s SYSTEM/bin/tests"""
import contextlib
import datetime as dt
import io
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BIN))
import task_source as T  # noqa: E402
import task_outbox as OB  # noqa: E402

P = "03 Projects"
NOW = dt.datetime(2026, 1, 15, 12, 0, 0)
PROJECT = ("---\ntype: project\ndescription: x.\nstatus: active\nupdated: 2026-01-01\narea: \"[[home]]\"\n---\n"
           "# {name}\n\n## Actions\n{body}\n## Related\n")


def mirror(records, generated=None, **extra):
    d = {"version": 1, "generated": (generated or dt.datetime.now(dt.timezone.utc)).isoformat(timespec="seconds"),
         "app": "Example Tasks", "records": records}
    d.update(extra)
    return d


def make_vault(files=None, conf=None, mirror_data=None, copy_bin=False) -> Path:
    v = Path(tempfile.mkdtemp(prefix="tsv-"))
    if copy_bin:
        shutil.copytree(BIN, v / "SYSTEM" / "bin", ignore=shutil.ignore_patterns("tests", "__pycache__"))
    else:
        (v / "SYSTEM" / "bin").mkdir(parents=True)
        shutil.copy(BIN / "kb-folders.json", v / "SYSTEM" / "bin" / "kb-folders.json")
    for rel, text in (files or {}).items():
        p = v / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    if conf is not None:
        (v / "SYSTEM" / "task-source.conf").write_text(conf, encoding="utf-8")
    if mirror_data is not None:
        p = v / "SYSTEM" / ".cache" / "task-mirror.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(mirror_data), encoding="utf-8")
    return v


def quiet(fn, *a, **k):
    """Call a CLI main() with its stdout/stderr swallowed; return its exit code."""
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return fn(*a, **k)


class Fixture(unittest.TestCase):
    def vault(self, *a, **k):
        v = make_vault(*a, **k)
        self.addCleanup(shutil.rmtree, v, ignore_errors=True)
        return v

    def run_bin(self, v, *cmd):
        return subprocess.run(list(cmd), cwd=v, capture_output=True, text=True)


class ConfTests(Fixture):
    def test_missing_conf_is_notes(self):
        self.assertEqual(T.load_conf(self.vault())["source"], "notes")

    def test_shipped_conf_is_notes(self):
        self.assertEqual(T.load_conf(BIN.parent.parent), dict(T.DEFAULTS))

    def test_external_with_options(self):
        c = T.load_conf(self.vault(conf="source=external  # mine\nmirror=SYSTEM/.cache/m.json\nmax_age_min=15\n"))
        self.assertEqual((c["source"], c["mirror"], c["max_age_min"]), ("external", "SYSTEM/.cache/m.json", 15))

    def test_hash_inside_value_is_not_a_comment(self):
        c = T.load_conf(self.vault(conf="# header\nsource=external # trailing\nmirror=SYSTEM/.cache/a#b.json\n"))
        self.assertEqual((c["source"], c["mirror"]), ("external", "SYSTEM/.cache/a#b.json"))

    def test_bad_conf_raises(self):
        for bad in ("source=todo-app\n", "colour=blue\n", "max_age_min=0\n", "max_age_min=soon\n",
                    "mirror=/abs/path.json\n", "outbox=../x\n", "outbox=.\n", "outbox=./SYSTEM/x\n", "outbox=Agents\n", "outbox=SYSTEM\n", "mirror=SYSTEM//m.json\n", "just words\n"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                T.load_conf(self.vault(conf=bad))

    def test_trailing_slash_is_fine(self):
        self.assertEqual(T.load_conf(self.vault(conf="outbox=SYSTEM/.cache/box/\n"))["outbox"], "SYSTEM/.cache/box")

    def test_lenient_falls_back_to_notes(self):
        self.assertEqual(quiet(T.load_conf_lenient, self.vault(conf="source=nope\n"))["source"], "notes")

    def test_cli_bad_conf_exit_2(self):
        v = self.vault(conf="source=nope\n")
        self.assertEqual(quiet(T.main, ["--vault", str(v), "status"]), 2)
        self.assertEqual(quiet(T.main, ["--vault", str(v), "lint"]), 2)


class MirrorTests(Fixture):
    def test_missing_mirror(self):
        v = self.vault(conf="source=external\n")
        st = T.mirror_status(v)
        self.assertTrue(st["in_use"] and st["stale"] and not st["exists"])
        self.assertIn("mirror missing", T.status_line(st))
        self.assertEqual(quiet(T.main, ["--vault", str(v), "status"]), 1)
        self.assertEqual(T.records(v), [])

    def test_fresh_and_stale(self):
        v = self.vault(conf="source=external\nmax_age_min=30\n", mirror_data=mirror([], generated=NOW))
        fresh = T.mirror_status(v, now=NOW + dt.timedelta(minutes=10))
        self.assertEqual((fresh["age_min"], fresh["stale"]), (10, False))
        stale = T.mirror_status(v, now=NOW + dt.timedelta(minutes=31))
        self.assertTrue(stale["stale"])
        self.assertIn("stale", T.status_line(stale))

    def test_naive_stamp_means_utc(self):
        v = self.vault(conf="source=external\n", mirror_data=mirror([], generated=NOW))   # naive
        st = T.mirror_status(v, now=(NOW + dt.timedelta(minutes=3)).replace(tzinfo=dt.timezone.utc))
        self.assertEqual((st["age_min"], st["stale"]), (3, False))

    def test_future_stamp_is_stale_and_warns(self):
        v = self.vault(conf="source=external\n", mirror_data=mirror([], generated=NOW + dt.timedelta(minutes=30)))
        st = T.mirror_status(v, now=NOW)
        self.assertTrue(st["future"] and st["stale"])
        found = T.lint_findings(v, now=NOW)
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].startswith("WARN") and "future" in found[0])
        ok = self.vault(conf="source=external\n", mirror_data=mirror([], generated=NOW + dt.timedelta(minutes=2)))
        self.assertFalse(T.mirror_status(ok, now=NOW)["stale"])   # small clock skew is fine

    def test_deeply_nested_json_is_unreadable_not_a_crash(self):
        v = self.vault(conf="source=external\n")
        p = v / "SYSTEM" / ".cache" / "task-mirror.json"
        p.parent.mkdir(parents=True)
        p.write_text("[" * 200000 + "]" * 200000, encoding="utf-8")
        self.assertIn("unreadable", T.read_mirror(v)["error"])
        self.assertEqual(T.records(v), [])
        self.assertTrue(T.lint_findings(v)[0].startswith("FAIL mirror"))

    def test_home_is_normalised(self):
        v = self.vault({"02 Areas/home.md": "# Home\n"}, conf="source=external\n", mirror_data=mirror(
            [{"text": "a", "home": "./02 Areas//home.md"}, {"text": "b", "home": "02 Areas/x/../home.md"}], generated=NOW))
        self.assertEqual({r["home"] for r in T.records(v)}, {"02 Areas/home.md"})
        self.assertEqual(T.lint_findings(v, now=NOW), [])

    def test_timezone_aware_generated(self):
        g = dt.datetime(2026, 1, 15, 12, 0, tzinfo=dt.timezone.utc)
        v = self.vault(conf="source=external\n", mirror_data=mirror([], generated=g))
        st = T.mirror_status(v, now=g + dt.timedelta(minutes=5))
        self.assertEqual(st["age_min"], 5)

    def test_bad_records_dropped_and_named(self):
        v = self.vault(conf="source=external\n", mirror_data=mirror([
            {"text": "ok", "home": None},
            {"text": "", "home": None},
            {"text": "bad home", "home": "/etc/passwd"},
            {"text": "bad due", "due": "Jan 3"},
            {"text": "bad flag", "priority": "yes"}]))
        m = T.read_mirror(v)
        self.assertEqual([r["text"] for r in m["records"]], ["ok"])
        self.assertIn("records[1]", m["error"])

    def test_unreadable_and_wrong_version(self):
        v = self.vault(conf="source=external\n")
        p = v / "SYSTEM" / ".cache" / "task-mirror.json"
        p.parent.mkdir(parents=True)
        p.write_text("{nope", encoding="utf-8")
        self.assertIn("unreadable", T.read_mirror(v)["error"])
        p.write_text(json.dumps({"version": 2, "records": []}), encoding="utf-8")
        self.assertIn("version-1", T.read_mirror(v)["error"])


class RecordsTests(Fixture):
    def test_notes_mode_is_actions_scan(self):
        sys.path.insert(0, str(BIN))
        import actions
        v = self.vault({f"{P}/shed/shed.md": PROJECT.format(name="Shed", body="- [ ] Buy lumber #action #priority\n")})
        rows = T.records(v)
        self.assertEqual([dict(r, source="notes") for r in actions.scan(v)], rows)
        self.assertEqual(rows[0]["text"], "Buy lumber")

    def test_external_mode_reads_mirror_plus_auto_lines(self):
        v = self.vault({f"{P}/shed/shed.md": PROJECT.format(
                           name="Shed", body="- [ ] hand line #action\n- [ ] queue line #action #auto\n")},
                       conf="source=external\n",
                       mirror_data=mirror([{"text": "Buy lumber", "home": f"{P}/shed/shed.md", "priority": True,
                                            "date": "2026-01-01", "due": "2026-02-01"},
                                           {"text": "Loose task", "home": None, "available": False}]))
        rows = T.records(v, today=dt.date(2026, 1, 11))
        self.assertEqual([(r["text"], r["source"]) for r in rows],
                         [("Buy lumber", "external"), ("Loose task", "external"), ("queue line", "notes-auto")])
        self.assertEqual(rows[0]["age_days"], 10)
        self.assertEqual(rows[1]["home"], "")
        self.assertEqual([r["text"] for r in T.open_for(v, f"{P}/shed/shed.md", recs=rows)],
                         ["Buy lumber", "queue line"])


class BlockTests(unittest.TestCase):
    def test_insert_before_related_then_replace(self):
        text = "# X\n\nbody\n\n## Related\n- a\n"
        once = T.upsert_block(text, "- one")
        self.assertIn("## Tasks\n\n" + T.BLOCK_START + "\n- one\n" + T.BLOCK_END + "\n\n## Related", once)
        twice = T.upsert_block(once, "- two")
        self.assertEqual(twice, once.replace("- one", "- two"))
        self.assertEqual(T.block_state(twice), "ok")

    def test_append_when_no_anchor(self):
        self.assertTrue(T.upsert_block("# X\n", "").endswith(T.BLOCK_START + "\n" + T.BLOCK_END + "\n"))

    def test_broken_markers_never_rewritten(self):
        for text in (T.BLOCK_START, T.BLOCK_END + T.BLOCK_START, T.BLOCK_START * 2 + T.BLOCK_END):
            with self.subTest(text=text), self.assertRaises(T.BrokenBlock):
                T.upsert_block(text, "- x")

    def test_tags_match_whole(self):
        self.assertFalse(T.is_handwritten_action("- [ ] fix the #actionable list"))
        self.assertTrue(T.is_handwritten_action("- [ ] read about #automation #action"))
        self.assertFalse(T.is_handwritten_action("- [ ] queued #action #auto"))
        self.assertTrue(T.is_handwritten_action("- [ ] filed under home #action/home"))

    def test_wrapped_bullets_are_joined(self):
        text = ("- [ ] a long task that wraps\n    onto a second line #action\n"
                "- [ ] a machine queue line #action\n  #auto\n"
                "- [ ] plain checkbox\n")
        found = [b for b in T.open_bullets(text) if T.is_handwritten_action(b)]
        self.assertEqual(found, ["- [ ] a long task that wraps onto a second line #action"])
        nested = "- [ ] parent\n  - [x] done child #action\n  - note #action\n"
        self.assertEqual([b for b in T.open_bullets(nested) if T.is_handwritten_action(b)], [])

    def test_is_handwritten_action(self):
        self.assertTrue(T.is_handwritten_action("- [ ] do it #action"))
        self.assertTrue(T.is_handwritten_action("  - [ ] nested #action #priority"))
        for line in ("- [x] done #action", "- [ ] queue #action #auto", "- [ ] write `#action` lines",
                     "- plain bullet #action", "- [ ] no tag"):
            with self.subTest(line=line):
                self.assertFalse(T.is_handwritten_action(line))


class WriteBlockTests(unittest.TestCase):
    """write_block(): the mirror never clobbers a note being edited (compare-and-swap)."""

    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, ignore_errors=True)
        self.note = self.d / "n.md"
        self.note.write_text("# N\n\n## Related\n", encoding="utf-8")
        os.utime(self.note, ns=(1_700_000_000_000_000_000, 1_700_000_000_000_000_000))

    def test_writes_with_the_notes_own_mtime_plus_one_ms(self):
        before = self.note.stat()
        self.assertEqual(T.write_block(self.note, "- Buy lumber"), "written")
        self.assertIn("- Buy lumber", self.note.read_text())
        after = self.note.stat()
        self.assertEqual(after.st_mtime_ns, before.st_mtime_ns + 1_000_000)
        self.assertEqual(after.st_mode, before.st_mode)
        self.assertEqual([p.name for p in self.d.iterdir()], ["n.md"])  # no temp file left

    def test_same_block_is_unchanged(self):
        T.write_block(self.note, "- a")
        self.assertEqual(T.write_block(self.note, "- a"), "unchanged")

    def test_stale_expected_text_is_skipped(self):
        self.assertEqual(T.write_block(self.note, "- a", expected="# older\n"), "changed")
        self.assertNotIn("- a", self.note.read_text())

    def test_edit_landing_mid_write_wins(self):
        real = T.upsert_block

        def edit_then_upsert(text, body):
            self.note.write_text("# N\n\nA human typed this.\n", encoding="utf-8")
            return real(text, body)
        orig, T.upsert_block = T.upsert_block, edit_then_upsert
        try:
            self.assertEqual(T.write_block(self.note, "- a"), "changed")
        finally:
            T.upsert_block = orig
        self.assertEqual(self.note.read_text(), "# N\n\nA human typed this.\n")
        self.assertEqual([p.name for p in self.d.iterdir()], ["n.md"])

    def test_broken_markers_are_left_alone(self):
        self.note.write_text("# N\n" + T.BLOCK_START + "\n- x\n", encoding="utf-8")
        self.assertEqual(T.write_block(self.note, "- a"), "broken")

    def test_crlf_note_keeps_its_line_endings(self):
        self.note.write_bytes(b"# N\r\n\r\nbody\r\n")
        self.assertEqual(T.write_block(self.note, "- a"), "written")
        data = self.note.read_bytes()
        self.assertIn(b"# N\r\n\r\nbody\r\n", data)
        self.assertIn(b"- a\r\n", data)
        self.assertEqual(data.count(b"\n"), data.count(b"\r\n"))  # no bare LF mixed in
        self.assertEqual(T.write_block(self.note, "- a"), "unchanged")

    def test_non_utf8_note_is_left_alone(self):
        self.note.write_bytes(b"# N\xff\n")
        self.assertEqual(T.write_block(self.note, "- a"), "unreadable")
        self.assertEqual(self.note.read_bytes(), b"# N\xff\n")

    def test_symlinked_note_stays_a_symlink(self):
        link = self.d / "link.md"
        link.symlink_to(self.note)
        self.assertEqual(T.write_block(link, "- a"), "written")
        self.assertTrue(link.is_symlink())
        self.assertIn("- a", self.note.read_text())


class LintCheckTests(Fixture):
    BODY = ("- [ ] hand-written #action\n- [ ] queue #action #auto\n- [x] history #action\n"
            "```\n- [ ] example #action\n```\n"
            f"{T.BLOCK_START}\n- [ ] generated-looking #action\n{T.BLOCK_END}\n")

    def test_notes_mode_fires_nothing(self):
        v = self.vault({f"{P}/shed/shed.md": PROJECT.format(name="Shed", body=self.BODY)})
        self.assertEqual(T.lint_findings(v), [])
        self.assertEqual(quiet(T.main, ["--vault", str(v), "lint"]), 0)

    def test_external_fails_only_handwritten_lines(self):
        v = self.vault({f"{P}/shed/shed.md": PROJECT.format(name="Shed", body=self.BODY),
                        f"{P}/archive/old/old.md": PROJECT.format(name="Old", body="- [ ] old #action\n"),
                        "00 daily/2026-01-15.md": "- [ ] daily scribble #action\n"},
                       conf="source=external\n", mirror_data=mirror([], generated=NOW))
        found = T.lint_findings(v, now=NOW)
        self.assertEqual(len(found), 1, found)
        self.assertTrue(found[0].startswith("FAIL 03 Projects/shed/shed.md: hand-written #action"))
        self.assertEqual(quiet(T.main, ["--vault", str(v), "lint"]), 1)

    def test_external_broken_markers_fail(self):
        v = self.vault({"02 Areas/home.md": f"# Home\n{T.BLOCK_START}\n"}, conf="source=external\n",
                       mirror_data=mirror([], generated=NOW))
        self.assertTrue(any("markers unbalanced" in f for f in T.lint_findings(v, now=NOW)))

    def test_external_stale_or_missing_mirror_warns(self):
        v = self.vault(conf="source=external\n")
        self.assertTrue(T.lint_findings(v)[0].startswith("WARN") and "missing" in T.lint_findings(v)[0])
        v2 = self.vault(conf="source=external\n", mirror_data=mirror([], generated=NOW))
        found = T.lint_findings(v2, now=NOW + dt.timedelta(hours=3))
        self.assertTrue(found[0].startswith("WARN") and "stale" in found[0])
        self.assertEqual(quiet(T.main, ["--vault", str(v2), "lint"]), 0)   # WARN never fails

    def test_external_missing_generated_fails(self):
        d = mirror([])
        del d["generated"]
        v = self.vault(conf="source=external\n", mirror_data=d)
        found = T.lint_findings(v)
        self.assertTrue(found[0].startswith("FAIL mirror") and "generated" in found[0], found)

    def test_external_unknown_home_warns(self):
        v = self.vault({"02 Areas/home.md": "# Home\n"}, conf="source=external\n", mirror_data=mirror(
            [{"text": "a", "home": "02 Areas/home.md"}, {"text": "b", "home": "02 Areas/gone.md"}], generated=NOW))
        self.assertEqual(T.lint_findings(v, now=NOW),
                         ["WARN mirror record home 02 Areas/gone.md is not a note in the vault — moved or renamed? fix it in the task app"])

    def test_external_impossible_date_fails_naming_record(self):
        v = self.vault(conf="source=external\n", mirror_data=mirror(
            [{"text": "ok"}, {"text": "bad", "date": "2026-02-30"}, {"text": "worse", "due": "2026-13-45"}], generated=NOW))
        found = T.lint_findings(v, now=NOW)
        self.assertTrue(found[0].startswith("FAIL mirror"), found)
        self.assertIn("records[1]: date", found[0])
        self.assertIn("records[2]: due", found[0])
        self.assertEqual([r["text"] for r in T.records(v)], ["ok"])

    def test_records_never_raise_on_a_passed_in_mirror(self):
        v = self.vault(conf="source=external\n")
        m = {"records": [{"text": "bad", "date": "2026-02-30"}, "junk", {"text": "ok", "due": "2026-02-28"}]}
        self.assertEqual([r["text"] for r in T.records(v, mirror=m)], ["ok"])

    def test_external_contract_breach_fails(self):
        v = self.vault(conf="source=external\n", mirror_data=mirror([{"text": ""}], generated=NOW))
        self.assertTrue(T.lint_findings(v, now=NOW)[0].startswith("FAIL mirror"))

    def check22(self, v, strict=False):
        """Run lint.sh's check 22 block alone, with lint.sh's own helpers (the whole
        lint needs uv + every generator)."""
        src = (BIN / "lint.sh").read_text(encoding="utf-8")
        helpers = src[src.index("fail=0\n"):src.index("staleFAIL()")]
        block = src[src.index("# ---- 22."):src.index('\necho\nif [ "$fail" = 0 ]')]
        env = dict(os.environ, LINT_STRICT="1" if strict else "0")
        return subprocess.run(["bash", "-c", helpers + block + "\nexit $fail\n"], cwd=v,
                              capture_output=True, text=True, env=env)

    def test_lint_sh_check_22(self):
        notes = self.vault({f"{P}/shed/shed.md": PROJECT.format(name="Shed", body=self.BODY)}, copy_bin=True)
        r = self.check22(notes)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "PASS  task source: notes (SYSTEM/task-source.conf)"))
        ext = self.vault({f"{P}/shed/shed.md": PROJECT.format(name="Shed", body=self.BODY)}, copy_bin=True,
                         conf="source=external\n", mirror_data=mirror([]))
        r = self.check22(ext)
        self.assertEqual(r.returncode, 1)
        self.assertIn("FAIL  task source: 1 problem(s)", r.stdout)
        bad = self.vault(copy_bin=True, conf="source=nope\n")
        r = self.check22(bad)
        self.assertEqual(r.returncode, 1)
        self.assertIn("FAIL  SYSTEM/task-source.conf is malformed", r.stdout)
        stale = self.vault(copy_bin=True, conf="source=external\n", mirror_data=mirror([], generated=NOW))
        r = self.check22(stale)
        self.assertEqual(r.returncode, 0)
        self.assertIn("WARN  task source: Example Tasks — mirror", r.stdout)
        r = self.check22(stale, strict=True)   # LINT_STRICT escalates the stale-mirror WARN
        self.assertEqual(r.returncode, 1)
        self.assertIn("FAIL  task source: Example Tasks — mirror", r.stdout)


class OutboxTests(Fixture):
    def test_add_list_and_validate(self):
        v = self.vault({f"{P}/shed/shed.md": "x"}, conf="source=external\n")
        p = OB.add("agent", "Buy lumber", f"{P}/shed/shed.md", "2026-01-20", priority=True, vault=v)
        req = json.loads(p.read_text(encoding="utf-8"))
        self.assertEqual((req["name"], req["priority"], req["dedupe"]), ("Buy lumber", True, p.stem))
        self.assertEqual(OB.pending(v), [p])
        for kw in ({"origin": "Bad Origin", "name": "x"}, {"origin": "a", "name": ""},
                   {"origin": "a", "name": "x", "due": "soon"}, {"origin": "a", "name": "x", "due": "2026-02-30"}, {"origin": "a", "name": "x", "note": "nope.md"}):
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                OB.add(vault=v, **kw)

    def test_outbox_path_that_is_a_file(self):
        v = self.vault(conf="source=external\noutbox=SYSTEM/box\n", mirror_data=mirror([]))
        (v / "SYSTEM" / "box").write_text("oops", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "is a file, not a folder"):
            OB.add("agent", "x", vault=v)
        self.assertEqual(quiet(OB.main, ["--vault", str(v), "add", "--origin", "a", "--name", "x"]), 2)
        self.assertIn("is a file, not a folder", OB.lint_findings(v)[0])

    def test_cli_refuses_in_notes_mode(self):
        v = self.vault()
        self.assertEqual(quiet(OB.main, ["--vault", str(v), "add", "--origin", "a", "--name", "x"]), 2)
        self.assertEqual(OB.pending(v), [])

    def test_lint_warns_on_stuck_requests(self):
        v = self.vault(conf="source=external\n", mirror_data=mirror([]))
        p = OB.add("agent", "x", vault=v)
        self.assertEqual(OB.lint_findings(v), [])
        old = time.time() - 3 * 3600
        os.utime(p, (old, old))
        self.assertIn("undrained", OB.lint_findings(v)[0])
        (p.parent / "junk.json").write_text("{", encoding="utf-8")
        self.assertTrue(any("unparseable" in f for f in T.lint_findings(v)))


class ExternalConsumerTests(Fixture):
    """Every consumer reads the fixture mirror once source=external — and survives
    an impossible date in one record (it is skipped; lint names it)."""
    def setUp(self):
        shed, deck, idle = f"{P}/shed/shed.md", f"{P}/deck/deck.md", f"{P}/idle/idle.md"
        self.v = self.vault({
            shed: PROJECT.format(name="Shed", body="- [x] old history #action\n"),
            deck: PROJECT.format(name="Deck", body=""),
            idle: PROJECT.format(name="Idle", body=""),
            "02 Areas/home.md": "---\ntype: area\n---\n# Home\n- [ ] Clean gutters #action #auto\n",
            "Actions.md": "# Actions\n<!-- actions:auto:start -->\n<!-- actions:auto:end -->\n",
            "SYSTEM/log.md": "- 2026-01-01 start\n",
        }, copy_bin=True, conf="source=external\n", mirror_data=mirror([
            {"text": "Buy lumber", "home": shed, "priority": True, "date": "2026-01-01"},
            {"text": "Pour footings", "home": shed, "due": "2026-02-01"},
            {"text": "Wait for permit", "home": deck, "available": False},
            {"text": "Call the plumber", "home": None, "priority": True},
            {"text": "Impossible date", "home": shed, "priority": True, "date": "2026-02-30", "due": "2026-13-45"}]))

    def test_lint_names_the_bad_record(self):
        found = T.lint_findings(self.v)
        self.assertTrue(any(f.startswith("FAIL mirror") and "records[4]: due" in f for f in found), found)

    def test_actions_census(self):
        r = self.run_bin(self.v, sys.executable, "SYSTEM/bin/actions.py", "--write")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("5 open", r.stdout)
        md = (self.v / "Actions.md").read_text(encoding="utf-8")
        self.assertIn("_task source: Example Tasks — mirror 0 min old ⚠ records[4]: due", md)
        self.assertIn("- Buy lumber ← [[shed]]", md)
        self.assertIn("- Call the plumber ← _(no note)_", md)
        self.assertIn("| _(no note)_ | 1 | 1 | 0 |", md)
        j = json.loads(self.run_bin(self.v, sys.executable, "SYSTEM/bin/actions.py", "--json").stdout)
        self.assertEqual((j["open"], j["priority"], j["auto"]), (5, 2, 1))

    def test_next_action_audit(self):
        r = self.run_bin(self.v, "bash", "SYSTEM/bin/audit-project-next-actions.sh")
        self.assertEqual(r.returncode, 1)
        self.assertIn("PASS  03 Projects/shed/shed.md", r.stdout)
        self.assertIn("FAIL  03 Projects/deck/deck.md — active but no open task in your task app", r.stdout)
        self.assertIn("2 of 3 active projects lack", r.stdout)

    def test_active_projects(self):
        r = self.run_bin(self.v, "bash", "SYSTEM/bin/active-projects.sh")
        self.assertIn("[[shed]]\n  next: Buy lumber\n", r.stdout)
        self.assertIn("[[deck]]\n  next: (no open actions)\n", r.stdout)

    def test_boot_bundle_priority(self):
        r = self.run_bin(self.v, "bash", "SYSTEM/bin/build_boot_bundle.sh")
        block = r.stdout[r.stdout.index("=== PRIORITY"):r.stdout.index("=== LOG TAIL")]
        self.assertIn("open priority tasks — 2; task source: Example Tasks", block)
        self.assertIn("- Buy lumber  ← 03 Projects/shed/shed.md", block)
        self.assertIn("- Call the plumber  ← (no note)", block)

    def test_kb_stats_gauge(self):
        code = "import sys; sys.path.insert(0,'SYSTEM/bin'); import kb_stats, json; print(json.dumps(kb_stats.gauge_actions()))"
        g = json.loads(self.run_bin(self.v, sys.executable, "-c", code).stdout)
        self.assertEqual((g["open"], g["priority"], g["auto"], g["homes"]), (5, 2, 1, 4))
        self.assertIn("Example Tasks", g["source"])

    def mcp(self):
        spec = importlib.util.spec_from_file_location("kbmcp", self.v / "SYSTEM" / "bin" / "kb-mcp-server.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m

    def test_mcp_tools(self):
        m = self.mcp()
        out = m.tool_kb_actions({})
        self.assertTrue(out.startswith("task source: Example Tasks"))
        self.assertIn("03 Projects/shed/shed.md: - [ ] Buy lumber #priority", out)
        self.assertIn("03 Projects/deck/deck.md: - [ ] Wait for permit (blocked)", out)
        self.assertNotIn("Impossible date", out)
        for bad in ({}, {"name": ""}, {"name": 7}, {"name": "x" * 501}, {"name": "x", "text": ""},
                    {"name": "x", "text": ["a"]}, {"name": "x", "priority": "yes"}, {"name": "x", "priority": 1},
                    {"name": "x", "note": 3}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                m.tool_kb_task_request(bad)
        self.assertEqual(OB.pending(self.v), [])
        msg = m.tool_kb_task_request({"name": "Order gravel", "note": f"{P}/shed/shed.md", "priority": True})
        self.assertIn("Queued SYSTEM/.cache/task-outbox/", msg)
        (req,) = OB.pending(self.v)
        self.assertEqual(json.loads(req.read_text(encoding="utf-8"))["origin"], "mcp")
        (self.v / "SYSTEM" / "task-source.conf").write_text("source=notes\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            m.tool_kb_task_request({"name": "x"})
        self.assertIn("Clean gutters", m.tool_kb_actions({}))

    def test_cli_list_is_a_rollback_aid(self):
        r = self.run_bin(self.v, sys.executable, "SYSTEM/bin/task_source.py", "list")
        self.assertTrue(r.stdout.startswith("## 03 Projects/shed/shed.md\n- [ ] Buy lumber #action #priority\n"
                                            "- [ ] Pour footings #action 📅 2026-02-01\n\n"), r.stdout)
        self.assertIn("## (no note)\n- [ ] Call the plumber #action #priority", r.stdout)
        self.assertNotIn("←", r.stdout)
        self.assertNotIn("Clean gutters", r.stdout)   # #auto queue line is already in its note


class NotesModeTests(Fixture):
    """Default mode: consumers must give the same answers as the pre-switch grep code."""
    def test_consumers_unchanged(self):
        body = "- [ ] Buy lumber #action #priority\n- [ ] wrapped\n  #action\n"
        v = self.vault({f"{P}/shed/shed.md": PROJECT.format(name="Shed", body=body),
                        f"{P}/deck/deck.md": PROJECT.format(name="Deck", body="- [ ] untagged\n"),
                        "SYSTEM/log.md": "- 2026-01-01 start\n"}, copy_bin=True)
        audit = self.run_bin(v, "bash", "SYSTEM/bin/audit-project-next-actions.sh").stdout
        self.assertIn("FAIL  03 Projects/deck/deck.md — active but no open #action (rewrite", audit)
        self.assertIn("PASS  03 Projects/shed/shed.md", audit)
        act = self.run_bin(v, "bash", "SYSTEM/bin/active-projects.sh").stdout
        self.assertIn("[[shed]]\n  next: Buy lumber #action #priority\n", act)
        boot = self.run_bin(v, "bash", "SYSTEM/bin/build_boot_bundle.sh").stdout
        self.assertIn("=== PRIORITY (open #action #priority — 1;", boot)
        r = self.run_bin(v, sys.executable, "SYSTEM/bin/actions.py")
        self.assertIn("Same numbers Claude sees; the Tasks-plugin views below stay the click-to-complete surface._\n\n**2 open**", r.stdout)
        self.assertNotIn("task source", r.stdout)


if __name__ == "__main__":
    unittest.main()
