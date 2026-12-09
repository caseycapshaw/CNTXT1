"""Tests for validate_frontmatter.py --coverage (frontmatter v2).

The validator needs pydantic + PyYAML, so each case runs it through `uv run`
(the same way lint check 9 does) against a throwaway vault passed with --vault.
Skipped when uv is not installed.
"""
import shutil, subprocess, tempfile, unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
VALIDATOR = REPO / "SYSTEM" / "bin" / "validate_frontmatter.py"
UV = shutil.which("uv")

REGISTRY = """# Tag registry

| Tag | Meaning |
| :-- | :-- |
| `method` | reusable method |
| `home` | house and household |
"""

CLEAN = {
    "05 concepts/karpathy.md": "---\ntype: concept\ndescription: The method.\ncreated: 2026-01-01\nupdated: 2026-01-02\ntags: [method]\n---\nBody\n",
    "05 concepts/index.md": "# generated index, no frontmatter\n",
    "02 Areas/home.md": ("---\ntype: area\ndescription: The house.\nupdated: 2026-01-01\nreview: monthly\n"
                         "reviewed: 2026-01-01\ntags: [home]\n---\n"),
    "02 Areas/garden/plants.md": '---\ntype: note\nof: "[[garden]]"\ndescription: What is in the shed.\n---\n',
    "02 Areas/trails/home-trail.md": '---\ntype: trail\nof: "[[home]]"\n---\n- 2026-01-01 — moved\n',
    "02 Areas/Area TEMPLATE.md": "---\ntype: area\ntags: [area, <domain>]\n---\n",
    "03 Projects/shed/shed.md": ('---\ntype: project\ndescription: Build a shed.\nstatus: active\nupdated: 2026-01-01\n'
                            'area: "[[home]]"\npeople: ["[[Pat Example]]"]\n---\n'),
    "04 People/Pat Example.md": "---\ntype: person\ndescription: A friend.\n---\n",
    "01 Horizons/Goals/index.md": ("---\ntype: horizon\nlevel: H3\ndescription: Goals.\nupdated: 2026-01-01\n"
                                   "review: quarterly\nreviewed: 2026-01-01\n---\n"),
    "raw/2026-01-01-shed-quote.md": "---\ntype: raw\ncaptured: 2026-01-01\nvia: test\n---\nThe quote.\n",
    "00 daily/2026-01-01.md": "---\ntype: daily\ndate: 2026-01-01\n---\n# Day\n",
    "Agents/compile.md": "---\nname: compile\ndescription: Compile worker.\ntags: [method]\n---\n",
    "Agents/compile/scratch.md": '---\ntype: note\nof: "[[compile]]"\n---\n',
    "SYSTEM/tags.md": REGISTRY,
}


@unittest.skipUnless(UV, "uv not installed")
class CoverageTests(unittest.TestCase):
    def vault(self, files: dict) -> Path:
        root = Path(tempfile.mkdtemp(prefix="cov-"))
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        for rel, text in files.items():
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        return root

    def run_cov(self, files: dict, *flags):
        r = subprocess.run([UV, "run", "--project", str(REPO), "python", str(VALIDATOR), "--coverage",
                            "--vault", str(self.vault(files)), *flags],
                           capture_output=True, text=True, cwd=REPO)
        return r.returncode, r.stdout

    def test_clean_vault_passes_strict(self):
        rc, out = self.run_cov(CLEAN, "--summary", "--strict")
        self.assertEqual(out.strip(), "coverage: 0 issues in 0 files; 0 unknown tags")
        self.assertEqual(rc, 0)

    def test_missing_frontmatter_fails_strict_only(self):
        files = dict(CLEAN, **{"raw/2026-01-02-bare.md": "# no frontmatter\n"})
        rc, out = self.run_cov(files)
        self.assertIn("raw/2026-01-02-bare.md: no frontmatter", out)
        self.assertEqual(rc, 0)  # report mode never fails
        rc, out = self.run_cov(files, "--summary", "--strict")
        self.assertEqual(out.strip(), "coverage: 1 issues in 1 files; 0 unknown tags")
        self.assertEqual(rc, 1)

    def test_compiled_note_needs_description(self):
        files = dict(CLEAN, **{"04 People/Pat Example.md": "---\ntype: person\n---\n"})
        rc, out = self.run_cov(files)
        self.assertIn("04 People/Pat Example.md: description: Field required", out)

    def test_tag_equal_to_type_and_unknown_tag_flagged(self):
        files = dict(CLEAN, **{"05 concepts/karpathy.md": CLEAN["05 concepts/karpathy.md"].replace(
            "tags: [method]", "tags: [concept, boats]")})
        rc, out = self.run_cov(files, "--strict")
        self.assertIn("tag 'concept' repeats the note's type", out)
        self.assertIn("unknown tag 'boats'", out)
        self.assertEqual(rc, 1)

    def test_missing_registry_fails_loud(self):
        files = {k: v for k, v in CLEAN.items() if k != "SYSTEM/tags.md"}
        rc, out = self.run_cov(files, "--summary", "--strict")
        self.assertEqual(out.strip(), "coverage: 0 issues in 0 files; 1 unknown tags")
        self.assertEqual(rc, 1)

    def test_owner_folder_note_needs_of(self):
        files = dict(CLEAN, **{"02 Areas/garden/plants.md": "---\ntype: note\ndescription: x\n---\n"})
        rc, out = self.run_cov(files)
        self.assertIn("02 Areas/garden/plants.md: of: Field required", out)

    def test_datetime_and_compact_dates_rejected(self):
        files = dict(CLEAN, **{
            "00 daily/2026-01-01.md": "---\ntype: daily\ndate: 2026-01-01T09:00:00Z\n---\n",
            "raw/2026-01-01-shed-quote.md": "---\ntype: raw\ncaptured: '20260101'\n---\n",
        })
        rc, out = self.run_cov(files)
        self.assertIn("00 daily/2026-01-01.md: date:", out)
        self.assertIn("raw/2026-01-01-shed-quote.md: captured:", out)

    def test_relations_must_be_wikilinks(self):
        files = dict(CLEAN, **{"03 Projects/shed/shed.md": CLEAN["03 Projects/shed/shed.md"].replace(
            '["[[Pat Example]]"]', "[Pat Example]")})
        rc, out = self.run_cov(files)
        self.assertIn("03 Projects/shed/shed.md: people:", out)

    def test_missing_type_is_an_issue(self):
        files = dict(CLEAN, **{"raw/2026-01-03-empty.md": "---\n---\nbody\n",
                               "raw/2026-01-04-desc-only.md": "---\ndescription: just a line\n---\n"})
        rc, out = self.run_cov(files, "--strict")
        self.assertIn("raw/2026-01-03-empty.md: type: missing (expected type: raw)", out)
        self.assertIn("raw/2026-01-04-desc-only.md: type: missing", out)
        self.assertEqual(rc, 1)

    def test_type_must_match_the_folder(self):
        files = dict(CLEAN, **{"raw/2026-01-01-shed-quote.md": "---\ntype: concept\ndescription: x\n---\n"})
        rc, out = self.run_cov(files)
        self.assertIn("raw/2026-01-01-shed-quote.md: type:", out)

    def test_non_slug_tag_is_named_as_such(self):
        files = dict(CLEAN, **{"05 concepts/karpathy.md": CLEAN["05 concepts/karpathy.md"].replace(
            "tags: [method]", "tags: [Home, home/garden, snake_case]")})
        rc, out = self.run_cov(files)
        for t in ("'Home'", "'home/garden'", "'snake_case'"):
            self.assertIn(f"tag {t} is not a slug", out)

    def test_malformed_registry_row_fails_loud(self):
        files = dict(CLEAN, **{"SYSTEM/tags.md": REGISTRY + "| Home | capitalised |\n| `garden` |\n"})
        rc, out = self.run_cov(files, "--strict")
        self.assertIn("SYSTEM/tags.md:7: malformed registry row", out)
        self.assertIn("SYSTEM/tags.md:8: malformed registry row", out)
        self.assertEqual(rc, 1)

    def test_project_folder_note_is_the_project(self):
        # <slug>/<slug>.md is validated as the project; an empty block fails as one.
        files = dict(CLEAN, **{"03 Projects/shed/shed.md": "---\ntype: project\n---\n"})
        rc, out = self.run_cov(files)
        self.assertIn("03 Projects/shed/shed.md: description: Field required", out)
        self.assertIn("03 Projects/shed/shed.md: updated: Field required", out)

    def test_project_folder_supporting_files_are_notes(self):
        files = dict(CLEAN, **{
            "03 Projects/shed/quote-comparison.md": '---\ntype: note\nof: "[[shed]]"\n---\n',
            "03 Projects/shed/drafts/plan.md": '---\ntype: note\nof: "[[shed]]"\n---\n',
        })
        rc, out = self.run_cov(files, "--summary", "--strict")
        self.assertEqual(out.strip(), "coverage: 0 issues in 0 files; 0 unknown tags")
        files = dict(CLEAN, **{"03 Projects/shed/quote-comparison.md": CLEAN["03 Projects/shed/shed.md"]})
        rc, out = self.run_cov(files)
        self.assertIn("03 Projects/shed/quote-comparison.md: type: Input should be 'note'", out)
        self.assertIn("03 Projects/shed/quote-comparison.md: of: Field required", out)

    def test_archived_project_folder(self):
        done = ('---\ntype: project\ndescription: Old shed.\nstatus: done\nupdated: 2026-01-01\n'
                'completed: 2026-01-01\n---\n')
        files = dict(CLEAN, **{
            "03 Projects/archive/old-shed/old-shed.md": done,
            "03 Projects/archive/old-shed/receipt-notes.md": '---\ntype: note\nof: "[[old-shed]]"\n---\n',
        })
        rc, out = self.run_cov(files, "--summary", "--strict")
        self.assertEqual(out.strip(), "coverage: 0 issues in 0 files; 0 unknown tags")
        files["03 Projects/archive/old-shed/receipt-notes.md"] = done
        rc, out = self.run_cov(files)
        self.assertIn("03 Projects/archive/old-shed/receipt-notes.md: of: Field required", out)

    def test_legacy_flat_project_still_validates_as_project(self):
        files = {k: v for k, v in CLEAN.items() if k != "03 Projects/shed/shed.md"}
        files["03 Projects/shed.md"] = CLEAN["03 Projects/shed/shed.md"]
        rc, out = self.run_cov(files, "--summary", "--strict")
        self.assertEqual(out.strip(), "coverage: 0 issues in 0 files; 0 unknown tags")

    def test_leading_bom_does_not_hide_frontmatter(self):
        files = dict(CLEAN, **{"00 daily/2026-01-01.md": "\ufeff" + CLEAN["00 daily/2026-01-01.md"]})
        rc, out = self.run_cov(files, "--summary", "--strict")
        self.assertEqual(out.strip(), "coverage: 0 issues in 0 files; 0 unknown tags")

    def test_trailing_spaces_on_opening_fence_still_frontmatter(self):
        day = CLEAN["00 daily/2026-01-01.md"]
        assert day.startswith("---\n")
        files = dict(CLEAN, **{"00 daily/2026-01-01.md": "---  \n" + day[4:]})
        rc, out = self.run_cov(files, "--summary", "--strict")
        self.assertEqual(out.strip(), "coverage: 0 issues in 0 files; 0 unknown tags")


class TemplateTests(unittest.TestCase):
    """The shipped templates emit v2 frontmatter: no tag repeating the type,
    no `status: current`, and a `created:` key."""

    def test_content_templates_are_v2(self):
        roots = ["00 daily", "01 Horizons", "02 Areas", "03 Projects", "04 People", "05 concepts"]
        templates = [p for r in roots for p in (REPO / r).rglob("* TEMPLATE.md")]
        self.assertTrue(templates)
        for p in templates:
            fm = p.read_text(encoding="utf-8").split("---", 2)[1]
            ntype = next(l.split(":", 1)[1].strip() for l in fm.splitlines() if l.startswith("type:"))
            tags_line = next((l for l in fm.splitlines() if l.startswith("tags:")), "tags: []")
            tags = tags_line.split("#", 1)[0].split(":", 1)[1].strip().strip("[]").replace(" ", "").split(",")
            with self.subTest(template=p.name):
                self.assertNotIn(ntype, tags)
                self.assertNotIn("\nstatus: current", "\n" + fm)
                self.assertIn("\ncreated:", "\n" + fm)


if __name__ == "__main__":
    unittest.main()
