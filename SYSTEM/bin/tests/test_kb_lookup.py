"""Tests for kb_lookup.py, lookup_benchmark.py's contract and the kb_lookup MCP tool.
Run: python3 -m unittest discover -s SYSTEM/bin/tests"""
import contextlib
import importlib.util
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent.parent
F = json.loads((BIN / "kb-folders.json").read_text())
NOTE = f"{F['areas']}/Assets/example-bicycle.md"
RAW = "raw/2026-01-01-example-bicycle-serial.md"


def load(name, fname):
    spec = importlib.util.spec_from_file_location(name, BIN / fname)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class LookupTests(unittest.TestCase):
    def setUp(self):
        self.v = Path(tempfile.mkdtemp())
        for d in (f"{F['areas']}/Assets", "raw", "SYSTEM/log", "SYSTEM/log.d", "SYSTEM/stats",
                  f"{F['daily']}/2026-01-05", "Skills/DO"):
            (self.v / d).mkdir(parents=True)
        (self.v / NOTE).write_text(
            "---\ntype: area\ndescription: Example bicycle with a frame serial number.\n---\n"
            "# Example bicycle\n## Facts\n- **Frame serial:** `EX-0000` — stamped under the bracket.\n")
        (self.v / RAW).write_text("---\ntype: raw\n---\nBicycle serial: EX-0000\n")
        noise = "bicycle serial bicycle serial\n"
        (self.v / "SYSTEM/log/2026-01.md").write_text(noise)
        (self.v / "SYSTEM/log.d/2026-01.host.md").write_text(noise)
        (self.v / "SYSTEM/log.md").write_text(noise)
        (self.v / "SYSTEM/stats/trend.md").write_text(noise)
        (self.v / f"{F['daily']}/2026-01-05/2026-01-06.md").write_text(noise)
        (self.v / "Skills/DO/mirror.md").write_text(noise)
        (self.v / "raw/x.sync-conflict-1.md").write_text(noise)
        self.m = load("kb_lookup", "kb_lookup.py")

    def test_compiled_note_ranks_first_with_fact_line(self):
        hits, *_ = self.m.lookup(["bicycle", "serial"], self.v)
        self.assertEqual(hits[0][1], NOTE)
        self.assertTrue(any("EX-0000" in f for f in hits[0][4]))

    def test_noise_is_excluded(self):
        hits, searched, _, _ = self.m.lookup(["bicycle", "serial"], self.v)
        self.assertEqual(sorted(h[1] for h in hits), sorted([NOTE, RAW]))
        self.assertEqual(searched, 2)  # logs, stats, rolled-up week, Skills mirror, sync-conflict never scanned

    def test_loose_day_note_is_searched_below_compiled(self):
        (self.v / f"{F['daily']}/2026-01-12.md").write_text("bicycle serial\n")
        hits, searched, _, _ = self.m.lookup(["bicycle", "serial"], self.v)
        self.assertEqual(searched, 3)
        self.assertEqual(hits[0][1], NOTE)

    def test_stemming_finds_plural_forms(self):
        hits, *_ = self.m.lookup(["bicycles"], self.v)
        self.assertEqual(hits[0][1], NOTE)

    def test_no_match_states_its_scope(self):
        out = self.m.render(["zeppelin"], self.v)
        self.assertIn("NO MATCH", out)
        self.assertIn("Excluded as noise", out)

    def test_empty_query_raises(self):
        with self.assertRaises(ValueError):
            self.m.lookup([" "], self.v)

    def test_limit_is_clamped_to_at_least_one(self):
        for bad in (0, -1, -50):
            hits, _, _, total = self.m.lookup(["bicycle", "serial"], self.v, limit=bad)
            self.assertEqual([h[1] for h in hits], [NOTE])
            self.assertEqual(total, 2)
            self.assertIn("(1 more matches", self.m.render(["bicycle", "serial"], self.v, bad))

    def run_main(self, argv):
        self.m.VAULT = self.v
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = self.m.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_bad_arguments_give_one_line_usage_error(self):
        for argv in (["-n", "x", "bicycle"], ["bicycle", "-n"], [""], ["  "], ["-n", "3"]):
            code, out, err = self.run_main(argv)
            self.assertEqual(code, 2, argv)
            self.assertEqual(out, "", argv)
            self.assertEqual(len(err.strip().splitlines()), 1, argv)
            self.assertIn("usage: kb-lookup.sh", err)

    def test_main_accepts_n_and_clamps_it(self):
        code, out, _ = self.run_main(["-n", "0", "bicycle", "serial"])
        self.assertEqual(code, 0)
        self.assertIn(f"1. {NOTE}", out)
        self.assertNotIn("\n2. ", out)


class BenchmarkTests(unittest.TestCase):
    setUp = LookupTests.setUp

    def run_rows(self, *rows):
        b = load("lookup_benchmark", "lookup_benchmark.py")
        b.VAULT, b.TSV = self.v, self.v / "SYSTEM/lookup-benchmark.tsv"
        b.TSV.write_text("# comment\n" + "".join(r + "\n" for r in rows))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = b.main()
        return rc, buf.getvalue()

    def test_found_row_passes(self):
        rc, out = self.run_rows("bicycle serial\t{areas}/Assets/example-bicycle.md\tEX-0000")
        self.assertEqual(rc, 0)
        self.assertIn("lookup benchmark: 1/1\n", out)

    def test_missing_target_warns_without_failing(self):
        rc, out = self.run_rows("bicycle serial\t{areas}/Assets/example-bicycle.md",
                                "gone thing\t{concepts}/gone-thing.md")
        self.assertEqual(rc, 0)
        self.assertIn('WARN  "gone thing"', out)
        self.assertNotIn("FAIL", out)
        self.assertIn("lookup benchmark: 1/1, 1 skipped", out)

    def test_existing_target_not_ranked_fails(self):
        rc, out = self.run_rows("zebra crossing\t{areas}/Assets/example-bicycle.md")
        self.assertEqual(rc, 1)
        self.assertIn('FAIL  "zebra crossing"', out)

    def test_target_outside_lookup_scope_fails(self):
        (self.v / "excalidraw").mkdir(exist_ok=True)
        (self.v / "excalidraw/bike-diagram.md").write_text("bicycle serial EX-0000\n")
        rc, out = self.run_rows("bicycle diagram\texcalidraw/bike-diagram.md")
        self.assertEqual(rc, 1)
        self.assertIn("outside what kb_lookup searches", out)
        self.assertNotIn("WARN", out)

    def test_unknown_folder_key_fails(self):
        rc, out = self.run_rows("bicycle\t{nosuchkey}/example-bicycle.md")
        self.assertEqual(rc, 1)
        self.assertIn("unknown folder key", out)


class McpTests(unittest.TestCase):
    def test_tool_registered_and_runs(self):
        m = load("kbmcp", "kb-mcp-server.py")
        self.assertIn("kb_lookup", [t["name"] for t in m.TOOLS])
        self.assertIn("kb_lookup", m.TOOL_FNS)
        self.assertIn("kb-lookup", m.tool_kb_lookup({"query": "method", "limit": 1}))
        with self.assertRaises(ValueError):
            m.tool_kb_lookup({"query": ""})
        for bad in (0, -3):
            out = m.tool_kb_lookup({"query": "method", "limit": bad})
            self.assertIn("\n1. ", out)
            self.assertNotIn("\n2. ", out)


class KbFindTests(unittest.TestCase):
    """kb_find's stdlib frontmatter reader and filters (frontmatter v2)."""

    def setUp(self):
        self.m = load("kbmcp_find", "kb-mcp-server.py")
        self.m.VAULT = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.m.VAULT, ignore_errors=True)
        notes = {
            "05 concepts/quoted.md": '---\ntype: concept\ndescription: "Say \\"hi\\"\\nthen go"\n'
                                     "updated: 2026-02-01\ntags:\n  - method\n---\nBody\n",
            "05 concepts/no-created.md": "---\ntype: concept\nupdated: 2026-03-01\n---\n",
            "05 concepts/created.md": "---\ntype: concept\ncreated: 2026-03-01\n---\n",
            "05 concepts/fence.md": "---\ntype: concept\nnote: a---\ntags: [method]\n---\nbody\n---\n",
            ".claude/skills/x/SKILL.md": "---\nname: x\nmetadata:\n  tags:\n    - nested\n---\n",
            "raw/bom.md": "\ufeff---\ntype: raw\n---\n",
        }
        for rel, text in notes.items():
            f = self.m.VAULT / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text, encoding="utf-8")

    def test_double_quoted_scalars_are_unescaped(self):
        d = self.m.parse_frontmatter((self.m.VAULT / "05 concepts/quoted.md").read_text())
        self.assertEqual(d["description"], 'Say "hi"\nthen go')
        self.assertEqual(d["tags"], ["method"])

    def test_explicit_date_field_does_not_fall_back(self):
        out = self.m.tool_kb_find({"since": "2026-03-01", "date_field": "created"})
        self.assertIn("created.md", out)
        self.assertNotIn("no-created.md", out)
        self.assertIn("no-created.md", self.m.tool_kb_find({"since": "2026-03-01"}))

    def test_block_ends_at_a_line_that_is_exactly_dashes(self):
        d = self.m.parse_frontmatter((self.m.VAULT / "05 concepts/fence.md").read_text())
        self.assertEqual(d["note"], "a---")
        self.assertEqual(d["tags"], ["method"])

    def test_nested_list_items_do_not_attach_to_top_level_keys(self):
        d = self.m.parse_frontmatter((self.m.VAULT / ".claude/skills/x/SKILL.md").read_text())
        self.assertNotIn("nested", d.get("metadata", []))
        self.assertNotIn("tags", d)

    def test_leading_bom_is_ignored(self):
        self.assertIn("raw/bom.md", self.m.tool_kb_find({"type": "raw"}))

    def test_unicode_escapes_are_decoded(self):
        self.assertEqual(self.m._scalar('"M\\u00fcller"'), "M\u00fcller")

    def test_malformed_dates_are_rejected(self):
        for bad in ("2026-3-1", "20260301", "March"):
            with self.assertRaises(ValueError):
                self.m.tool_kb_find({"since": bad})


if __name__ == "__main__":
    unittest.main()
