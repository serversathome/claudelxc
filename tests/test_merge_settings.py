"""Tests for guest/merge-settings.py, run against the real templates."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "guest", "merge-settings.py")
MANAGED = os.path.join(ROOT, "templates", "settings.json")
RETIRED = os.path.join(ROOT, "templates", "settings.retired.json")


def load(path):
    with open(path) as f:
        return json.load(f)


class MergeSettings(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.target = os.path.join(self.dir.name, "settings.json")

    def merge(self, content=None):
        if content is not None:
            with open(self.target, "w") as f:
                f.write(content if isinstance(content, str) else json.dumps(content))
        proc = subprocess.run([sys.executable, SCRIPT, MANAGED, self.target, RETIRED],
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return load(self.target)

    def test_missing_file_becomes_the_template(self):
        self.assertEqual(self.merge(), load(MANAGED))

    def test_empty_file_becomes_the_template(self):
        self.assertEqual(self.merge(""), load(MANAGED))
        self.assertFalse(os.path.exists(self.target + ".corrupt"))

    def test_corrupt_file_is_kept_aside(self):
        self.assertEqual(self.merge("{broken"), load(MANAGED))
        with open(self.target + ".corrupt") as f:
            self.assertEqual(f.read(), "{broken")

    def test_user_additions_survive_and_managed_keys_win(self):
        out = self.merge({
            "statusLine": {"type": "command", "command": "x"},
            "env": {"MINE": "1", "DISABLE_AUTOUPDATER": "0"},
            "enabledPlugins": {"mine@somewhere": True, "code-review@claude-plugins-official": False},
            "permissions": {"defaultMode": "default", "deny": ["Read(mine)"], "allow": ["Bash(ls *)"]},
        })
        self.assertEqual(out["statusLine"]["command"], "x")
        self.assertEqual(out["env"]["MINE"], "1")
        self.assertEqual(out["env"]["DISABLE_AUTOUPDATER"], "1")
        self.assertTrue(out["enabledPlugins"]["mine@somewhere"])
        self.assertTrue(out["enabledPlugins"]["code-review@claude-plugins-official"])
        self.assertEqual(out["permissions"]["defaultMode"], "auto")
        self.assertEqual(out["permissions"]["allow"], ["Bash(ls *)"])
        self.assertEqual(out["permissions"]["deny"][0], "Read(mine)")
        for rule in load(MANAGED)["permissions"]["deny"]:
            self.assertIn(rule, out["permissions"]["deny"])

    def test_retired_entries_are_removed(self):
        retired = load(RETIRED)
        out = self.merge({
            "env": {k: "1" for k in retired["env"]},
            "permissions": {"deny": list(retired["permissions"]["deny"])},
        })
        for key in retired["env"]:
            self.assertNotIn(key, out["env"])
        for rule in retired["permissions"]["deny"]:
            self.assertNotIn(rule, out["permissions"]["deny"])

    def test_nothing_is_both_managed_and_retired(self):
        managed, retired = load(MANAGED), load(RETIRED)
        self.assertFalse(set(managed["env"]) & set(retired["env"]))
        self.assertFalse(set(managed["permissions"]["deny"]) & set(retired["permissions"]["deny"]))

    def test_merge_is_idempotent(self):
        first = self.merge({"env": {"MINE": "1"}})
        self.assertEqual(self.merge(), first)

    def test_managed_plugins_match_converge(self):
        """The plugins converge installs are exactly the ones the template enables."""
        import re
        with open(os.path.join(ROOT, "guest", "converge.sh")) as f:
            text = f.read()
        installed = set()
        for names, market in re.findall(r"for p in ([^;]+); do\n\s*install_plugin \"\$p\" ([\w-]+)", text):
            installed |= {"%s@%s" % (n, market) for n in names.replace("\\", " ").split()}
        self.assertEqual(installed, set(load(MANAGED)["enabledPlugins"]))


if __name__ == "__main__":
    unittest.main()
