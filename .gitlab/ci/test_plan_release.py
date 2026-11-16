import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("plan_release", Path(__file__).with_name("plan-release.py"))
plan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plan)

MINOR = """Some intro.

---
## Release
v: minor
Upgrade notes:
Rename `FOO` to `BAR` in profile.env.
Description:
Adds the thing.

- one
- two
---
"""


class ParseDescription(unittest.TestCase):
    def test_no_section(self):
        self.assertIsNone(plan.parse_description("just text\n## Other\nv: PATCH"))
        self.assertIsNone(plan.parse_description(None))

    def test_commented_template_is_ignored(self):
        self.assertIsNone(plan.parse_description("<!--\n## Release\nv: PATCH\nDescription: x\n-->"))

    def test_minor(self):
        release = plan.parse_description(MINOR)
        self.assertEqual(release.bump, "MINOR")
        self.assertEqual(release.upgrade_notes, "Rename `FOO` to `BAR` in profile.env.")
        self.assertEqual(release.description, "Adds the thing.\n\n- one\n- two")

    def test_patch_needs_no_upgrade_notes(self):
        release = plan.parse_description("## Release\nv: PATCH\nDescription:\nFix.")
        self.assertEqual((release.bump, release.upgrade_notes), ("PATCH", ""))

    def test_section_ends_at_next_heading(self):
        release = plan.parse_description("## Release\nv: PATCH\nDescription:\nFix.\n## Testing\nv: MAJOR")
        self.assertEqual((release.bump, release.description), ("PATCH", "Fix."))

    def test_label_inside_code_fence_is_text(self):
        text = "## Release\nv: PATCH\nDescription:\n```\nv: MAJOR\n```"
        self.assertEqual(plan.parse_description(text).bump, "PATCH")

    def test_errors(self):
        cases = {
            "placeholder": "## Release\nv: PATCH|MINOR|MAJOR\nDescription:\nx",
            "unknown": "## Release\nv: HUGE\nDescription:\nx",
            "missing v": "## Release\nDescription:\nx",
            "empty description": "## Release\nv: PATCH\nDescription:",
            "minor without notes": "## Release\nv: MINOR\nDescription:\nx",
            "major with empty notes": "## Release\nv: MAJOR\nUpgrade notes:\nDescription:\nx",
            "duplicate": "## Release\nv: PATCH\nv: MINOR\nDescription:\nx",
            "stray text": "## Release\nhello\nv: PATCH\nDescription:\nx",
        }
        for name, text in cases.items():
            with self.subTest(name), self.assertRaises(plan.ReleaseError):
                plan.parse_description(text)


class Notes(unittest.TestCase):
    def test_notes_include_upgrade_section(self):
        notes = plan.release_notes(plan.parse_description(MINOR), "v1.2.0")
        self.assertIn("## Upgrade notes", notes)
        self.assertTrue(notes.rstrip().endswith("`:latest`."))


if __name__ == "__main__":
    unittest.main()
