import contextlib, io, shutil, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import check_skills as C

GOOD = """---
name: do-a-thing
description: Do a thing to a file and record it. Use when the owner asks to do the thing.
metadata:
  title: Do a Thing
  version: "1.0"
---

# Skill — Do a Thing

See [reference.md](reference.md) for the long list.
"""


def make(skills: dict, case: unittest.TestCase) -> Path:
    root = Path(tempfile.mkdtemp(prefix="skills-"))
    case.addCleanup(shutil.rmtree, root, ignore_errors=True)
    for slug, files in skills.items():
        d = root / slug
        d.mkdir()
        for name, text in files.items():
            (d / name).write_text(text, encoding="utf-8")
    return root


class CheckSkillsTests(unittest.TestCase):
    def warnings(self, body):
        d = make({"do-a-thing": {"SKILL.md": GOOD + body}}, self) / "do-a-thing"
        return C.warn_skill(d)

    def test_dated_detail_in_gotchas_warns(self):
        w = self.warnings("\n## Gotchas / rules\n- On 2026-10-03 the preset was wrong.\n- Currently broken.\n")
        self.assertEqual(len(w), 2)
        self.assertEqual(C.check_skill(make({"do-a-thing": {"SKILL.md": GOOD + "\n## Steps\n1. 2026-10-03 note\n"}}, self) / "do-a-thing"), [])

    def test_dates_as_pointers_or_history_do_not_warn(self):
        body = ("\n## Steps\n1. See [[raw/2026-10-03-x]] and `raw/2026-10-03-y.md`.\n"
                "```\nstart 2026-10-04T09:50\n```\n## History\n- 2026-10-03 — v1.1 fix.\n")
        self.assertEqual(self.warnings(body), [])

    def problems(self, files, slug="do-a-thing"):
        return C.check_skill(make({slug: files}, self) / slug)

    def test_good_skill_passes(self):
        self.assertEqual(self.problems({"SKILL.md": GOOD, "reference.md": "short\n"}), [])

    def test_name_rules(self):
        p = self.problems({"SKILL.md": GOOD.replace("name: do-a-thing", "name: Do_A_Thing")})
        self.assertTrue(any("name" in x for x in p))
        p = self.problems({"SKILL.md": GOOD.replace("name: do-a-thing", "name: claude-helper")}, slug="claude-helper")
        self.assertTrue(any("reserved" in x for x in p))
        p = self.problems({"SKILL.md": GOOD.replace("name: do-a-thing", "name: other")})
        self.assertTrue(any("folder" in x for x in p))

    def test_description_rules(self):
        p = self.problems({"SKILL.md": GOOD.replace(" Use when the owner asks to do the thing.", "")})
        self.assertTrue(any("when" in x for x in p))
        p = self.problems({"SKILL.md": GOOD.replace("to a file", "to <file>")})
        self.assertTrue(any("tag" in x for x in p))
        p = self.problems({"SKILL.md": GOOD.replace("Do a thing to a file", "x" * 1100)})
        self.assertTrue(any("1024" in x for x in p))

    def test_version_required(self):
        p = self.problems({"SKILL.md": GOOD.replace('  version: "1.0"\n', "")})
        self.assertTrue(any("version" in x for x in p))

    def test_body_line_limit(self):
        p = self.problems({"SKILL.md": GOOD + "line\n" * 500})
        self.assertTrue(any("500" in x for x in p))

    def test_reference_files_linked_and_toc(self):
        p = self.problems({"SKILL.md": GOOD, "reference.md": "short\n", "orphan.md": "x\n"})
        self.assertTrue(any("orphan.md" in x and "linked" in x for x in p))
        long_no_toc = "# Ref\n" + "line\n" * 120
        p = self.problems({"SKILL.md": GOOD, "reference.md": long_no_toc})
        self.assertTrue(any("Contents" in x for x in p))
        long_toc = "# Ref\n\n## Contents\n- a\n\n" + "line\n" * 120
        self.assertEqual(self.problems({"SKILL.md": GOOD, "reference.md": long_toc}), [])

    def test_angle_bracket_link_with_spaces_counts(self):
        skill = GOOD.replace("[reference.md](reference.md)", "[the list](<long list.md>)")
        self.assertEqual(self.problems({"SKILL.md": skill, "long list.md": "short\n"}), [])
        skill = GOOD.replace("[reference.md](reference.md)", '[the list](<long list.md> "title")')
        self.assertEqual(self.problems({"SKILL.md": skill, "long list.md": "short\n"}), [])

    def test_nested_reference_flagged(self):
        p = self.problems({"SKILL.md": GOOD, "reference.md": "See [more](more.md)\n", "more.md": "x\n"})
        self.assertTrue(any("one level" in x for x in p))

    def test_backlink_to_skill_md_allowed(self):
        self.assertEqual(self.problems({"SKILL.md": GOOD, "reference.md": "Back to [SKILL.md](SKILL.md)\n"}), [])

    def test_alias_stub_skipped(self):
        stub = "---\nname: old-thing\ndescription: Legacy alias.\nmetadata:\n  alias_of: do-a-thing\n---\nAlias.\n"
        self.assertEqual(self.problems({"SKILL.md": stub}, slug="old-thing"), [])

    def test_main_exit_codes(self):
        good = make({"do-a-thing": {"SKILL.md": GOOD, "reference.md": "x\n"}}, self)
        bad = make({"do-a-thing": {"SKILL.md": GOOD.replace(" Use when the owner asks to do the thing.", "")}}, self)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(C.main(["--root", str(good)]), 0)
            self.assertEqual(C.main(["--root", str(bad)]), 1)
        self.assertIn("FAIL do-a-thing", out.getvalue())

    def test_block_scalar_description(self):
        for style in (">-", ">", "|", "|-"):
            skill = GOOD.replace(
                "description: Do a thing to a file and record it. Use when the owner asks to do the thing.",
                "description: " + style + "\n  Do a thing to a file and record it.\n  Use when the owner asks to do the thing.")
            self.assertEqual(self.problems({"SKILL.md": skill}), [], style)
            long = GOOD.replace(
                "description: Do a thing to a file and record it. Use when the owner asks to do the thing.",
                "description: " + style + "\n" + ("  " + "x" * 80 + "\n") * 14 + "  Use when asked.")
            self.assertTrue(any("1024" in x for x in self.problems({"SKILL.md": long})), style)

    def test_plain_multiline_description(self):
        skill = GOOD.replace(
            "description: Do a thing to a file and record it. Use when the owner asks to do the thing.",
            "description: Do a thing to a file and record it.\n  Use when the owner asks to do the thing.")
        self.assertEqual(self.problems({"SKILL.md": skill}), [])

    def test_use_must_start_a_sentence(self):
        loose = GOOD.replace(" Use when the owner asks to do the thing.", " Makes use of a file.")
        self.assertTrue(any("when" in x for x in self.problems({"SKILL.md": loose})))
        for clause in (" Use monthly, or when asked.", " Use ad-hoc, after a change lands.", " Explicit invocation only."):
            ok = GOOD.replace(" Use when the owner asks to do the thing.", clause)
            self.assertEqual(self.problems({"SKILL.md": ok}), [], clause)


    # ---- second-review fixes ----
    DESC = "description: Do a thing to a file and record it. Use when the owner asks to do the thing."

    def with_desc(self, new):
        return GOOD.replace(self.DESC, new)

    def test_non_utf8_reference_is_a_fail_not_a_crash(self):
        root = make({"do-a-thing": {"SKILL.md": GOOD}}, self)
        (root / "do-a-thing" / "reference.md").write_bytes(b"caf\xe9\n")
        p = C.check_skill(root / "do-a-thing")
        self.assertTrue(any("reference.md" in x and "UTF-8" in x for x in p))
        self.assertEqual(C.warn_skill(root / "do-a-thing"), [])

    def test_literal_block_line_start_counts_as_sentence_start(self):
        skill = self.with_desc("description: |\n  Do a thing to a file\n  Use when the owner asks.")
        self.assertEqual(self.problems({"SKILL.md": skill}), [])

    def test_abbreviation_period_is_not_a_sentence_start(self):
        for clause in (" Pick a tool, e.g. use rg.", " Pick a tool, i.e. use rg.", " Files, notes, etc. use it."):
            p = self.problems({"SKILL.md": GOOD.replace(" Use when the owner asks to do the thing.", clause)})
            self.assertTrue(any("when" in x for x in p), clause)

    def test_explicit_invocation_only_at_sentence_start(self):
        p = self.problems({"SKILL.md": GOOD.replace(" Use when the owner asks to do the thing.", " Needs explicit invocation.")})
        self.assertTrue(any("when" in x for x in p))

    def test_version_must_sit_under_metadata(self):
        top = GOOD.replace('  version: "1.0"\n', "").replace("metadata:", 'version: "1.0"\nmetadata:')
        self.assertTrue(any("version" in x for x in self.problems({"SKILL.md": top})))
        nested = GOOD.replace('  version: "1.0"\n', '  extra:\n    version: "1.0"\n')
        self.assertTrue(any("version" in x for x in self.problems({"SKILL.md": nested})))

    def test_block_header_with_indent_digit_or_comment(self):
        for header in (">2-", "> # folded", "|2", ">-2"):
            skill = self.with_desc("description: " + header + "\n  Do a thing.\n  Use when asked.")
            self.assertEqual(self.problems({"SKILL.md": skill}), [], header)

    def test_anchor_and_wikilink_references(self):
        anchored = GOOD.replace("[reference.md](reference.md)", "[the list](reference.md#list)")
        self.assertEqual(self.problems({"SKILL.md": anchored, "reference.md": "x\n"}), [])
        wiki = GOOD.replace("[reference.md](reference.md)", "[[reference]]")
        self.assertEqual(self.problems({"SKILL.md": wiki, "reference.md": "x\n"}), [])
        p = self.problems({"SKILL.md": GOOD, "reference.md": "See [more](more.md#part)\n", "more.md": "x\n"})
        self.assertTrue(any("one level" in x for x in p))
        p = self.problems({"SKILL.md": GOOD, "reference.md": "See [[more]]\n", "more.md": "x\n"})
        self.assertTrue(any("one level" in x for x in p))

    def test_bare_filename_mention_is_not_a_link(self):
        bare = GOOD.replace("See [reference.md](reference.md) for the long list.", "See reference.md for the long list.")
        p = self.problems({"SKILL.md": bare, "reference.md": "x\n"})
        self.assertTrue(any("reference.md" in x and "linked" in x for x in p))

    def test_links_out_of_the_skill_folder_are_fine(self):
        self.assertEqual(self.problems({"SKILL.md": GOOD, "reference.md": "See [[skills]] and [x](../../../index.md)\n"}), [])

if __name__ == "__main__":
    unittest.main()
