import importlib.util
import os
import shutil
import subprocess
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("plan_release", HERE / "plan-release.py")
plan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plan)

PATCH = "## Release\nv: PATCH\nDescription:\nFix."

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
        self.assertTrue(notes.rstrip().endswith("and `:latest`."))

    def test_line_notes_leave_latest(self):
        notes = plan.release_notes(plan.parse_description(PATCH), "v0.11.2", latest=False)
        self.assertIn("`psncedcmvds/*:v0.11.2`. A release of an older line", notes)
        self.assertFalse(notes.rstrip().endswith("and `:latest`."))


class ReleaseLine(unittest.TestCase):
    def test_line_branches(self):
        self.assertEqual(plan.release_line("release/0.11.x"), "0.11")
        self.assertEqual(plan.release_line("release/1.0.x"), "1.0")
        for branch in ("develop", "release/0.11", "release/0.11.2", "release/0.11.x-hotfix",
                       "DEM-1_release/0.11.x", "", None):
            with self.subTest(branch):
                self.assertIsNone(plan.release_line(branch))

    def test_line_takes_patch_only(self):
        plan.check_line_bump(plan.parse_description(PATCH), "0.11")
        plan.check_line_bump(plan.parse_description(MINOR), None)
        with self.assertRaises(plan.ReleaseError):
            plan.check_line_bump(plan.parse_description(MINOR), "0.11")


class Plan(unittest.TestCase):
    def run_plan(self, branch, description, version):
        out = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, out)
        env = {"CI_COMMIT_SHA": "abc123", "CI_COMMIT_BRANCH": branch}
        with mock.patch.dict(os.environ, env), \
                mock.patch.object(plan, "existing_release_tag", return_value=None), \
                mock.patch.object(plan, "merged_mr_for", return_value={"iid": 7, "description": description}) as mr, \
                mock.patch.object(plan, "next_version", return_value=version) as next_version:
            plan.cmd_plan(Namespace(out=out))
        return Path(out), mr, next_version

    def test_develop_moves_latest(self):
        out, mr, next_version = self.run_plan("develop", MINOR, "v0.14.0")
        mr.assert_called_once_with("abc123", "develop")
        next_version.assert_called_once_with("MINOR", None)
        child = (out / "child.yml").read_text()
        self.assertIn('RELEASE_VERSION: "v0.14.0"', child)
        self.assertIn('RELEASE_LATEST: "true"', child)

    def test_line_releases_without_latest(self):
        out, mr, next_version = self.run_plan("release/0.11.x", PATCH, "v0.11.4")
        mr.assert_called_once_with("abc123", "release/0.11.x")
        next_version.assert_called_once_with("PATCH", "0.11")
        child = (out / "child.yml").read_text()
        self.assertIn('RELEASE_VERSION: "v0.11.4"', child)
        self.assertIn('RELEASE_LATEST: "false"', child)
        self.assertNotIn("@", child)
        self.assertNotIn("and `:latest`", (out / "release_notes.md").read_text())

    def test_line_rejects_minor(self):
        with self.assertRaises(plan.ReleaseError):
            self.run_plan("release/0.11.x", MINOR, "v0.12.0")


@unittest.skipUnless(shutil.which("git") and shutil.which("bash"), "needs git and bash")
class NextVersion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo = tempfile.mkdtemp()
        git = ["git", "-C", cls.repo, "-c", "user.name=test", "-c", "user.email=test@example.invalid"]
        subprocess.run(git + ["init", "-q"], check=True)
        subprocess.run(git + ["commit", "-q", "--allow-empty", "-m", "init"], check=True)
        for tag in ("v0.10.0-dcp", "v0.11.0", "v0.11.3", "v0.12.0", "v0.13.0", "v0.14.0-rc.1"):
            subprocess.run(git + ["tag", tag], check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.repo)

    def next_version(self, *args):
        result = subprocess.run(["bash", str(HERE / "next-version.sh"), *args],
                                cwd=self.repo, capture_output=True, text=True)
        return result.returncode, result.stdout.strip()

    def test_newest_release(self):
        self.assertEqual(self.next_version("patch"), (0, "v0.13.1"))
        self.assertEqual(self.next_version("minor"), (0, "v0.14.0"))

    def test_line_counts_from_its_own_newest_tag(self):
        self.assertEqual(self.next_version("patch", "--line", "0.11"), (0, "v0.11.4"))
        self.assertEqual(self.next_version("patch", "--line", "0.12"), (0, "v0.12.1"))

    def test_line_errors(self):
        self.assertEqual(self.next_version("patch", "--line", "0.1")[0], 1)
        self.assertEqual(self.next_version("patch", "--line", "0.15")[0], 1)
        self.assertEqual(self.next_version("minor", "--line", "0.11")[0], 2)
        self.assertEqual(self.next_version("patch", "--line", "0.11", "--from", "v0.11.0")[0], 2)
        self.assertEqual(self.next_version("patch", "--line", "x.y")[0], 2)


if __name__ == "__main__":
    unittest.main()
