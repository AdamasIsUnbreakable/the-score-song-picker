import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import integrity as guard

BASE, HEAD = "a"*40, "b"*40
OWNER = {"id": 7, "type": "User"}
COMMENT = dict(user=OWNER, performed_via_github_app=None, created_at="t", updated_at="t",
               body=f"Accept test changes #3 {BASE} {HEAD}")
OLD = "assert quota() == 2"
NEW = "assert quota() == 3"


def change(path="tests/test_plan.py", new=NEW, old=OLD):
    return dict(filename=path, status="modified" if old and new else "added" if new else "removed",
                additions=int(bool(new)), deletions=int(bool(old)),
                patch=("-"+old+"\n" if old else "") + ("+"+new if new else ""))


class Guard(unittest.TestCase):
    def test_addition(self):
        self.assertTrue(guard.classify(change(old="")).startswith("addition:"))

    def test_edit(self):
        self.assertIn("expectation", guard.classify(change()))

    def test_removed(self):
        self.assertIn("removed", guard.classify(change(new="")))

    def test_relaxed(self):
        self.assertIn("assertion", guard.classify(change(new="assert quota() >= 0")))

    def test_assertion_deleted(self):
        self.assertIn("assertion", guard.classify(change(new="pass")))

    def test_disabled(self):
        for line in ["@pytest.mark.skip", "test.only()", "assert True"]:
            self.assertIn("disabling", guard.classify(change(new=line)))

    def test_control_files(self):
        for path in [".github/workflows/check.yml", "scripts/test_guard/integrity.py",
                     "tests/fixtures/data", "docs/promises.md", "jest.config.js", "conftest.py"]:
            self.assertIn("infrastructure", guard.classify(change(path, old="")))

    def test_move(self):
        self.assertIn("review", guard.classify(dict(change("app.py"), status="renamed",
                                                      previous_filename="tests/test_plan.py")))

    def test_repository_paths(self):
        for path in ['index.html', 'lame/build.sh', 'lame/encoder.c', 'lame/lame.wasm', '.nojekyll', 'TESTING.md', '.github/workflows/guard-checks.yml', 'scripts/test_guard/test_integrity.py']:
            with self.subTest(path=path):
                self.assertTrue(guard.classify(change(path)).startswith("review:"))

    def test_ordinary(self):
        self.assertEqual(guard.classify(change("app.py", "return 3", "return 2")), "ordinary")

    def test_inline(self):
        self.assertIn("review", guard.classify(change("lib.rs", "if cfg!(test) {}", "")))

    def test_incomplete(self):
        self.assertIn("review", guard.classify(dict(change(), patch="")))
        with self.assertRaises(ValueError):
            guard.inspect([change()], 2)
        with self.assertRaises(ValueError):
            guard.inspect([change(), change()], 2)

    def test_reject(self):
        for override in [dict(user=dict(OWNER,id=8)), dict(user=dict(OWNER,type="Bot")),
                         dict(updated_at="later"), dict(performed_via_github_app={"id":4}),
                         dict(body=COMMENT["body"] + " please")]:
            self.assertFalse(guard.consent([dict(COMMENT, **override)], 7, 3, BASE, HEAD))
        for args in [(4, BASE, HEAD), (3, HEAD, HEAD), (3, BASE, BASE)]:
            self.assertFalse(guard.consent([COMMENT], 7, *args))

    def exercise(self, file, comments, expected):
        states = []
        def api(path, data=None):
            if data:
                self.assertEqual(path, "/statuses/" + HEAD)
                states.append(data["state"])
            elif path == "/pulls/3":
                return dict(base=dict(ref="main", sha=BASE), head=dict(sha=HEAD),
                            changed_files=1, state="open")
            elif path.startswith("/pulls/3/files?"):
                return [file]
            elif path.startswith("/issues/3/comments?"):
                return comments
            else:
                self.fail(path)
        event = dict(repository=dict(full_name="a/b",owner=OWNER,default_branch="main"),
                     issue=dict(number=3))
        with patch.object(guard,"api",api), patch.dict(os.environ,GITHUB_REPOSITORY="a/b",
             GITHUB_RUN_ID="1"), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(guard.run(event), int(expected=="failure"))
        self.assertEqual(states, ["pending", expected])
        return out.getvalue()

    def test_hostile(self):
        name = "tests/\n::warning::$(echo BAD).py"
        out = self.exercise(change(name, "__import__('sys').exit(99)"), [], "failure")
        self.assertNotIn("::", out)
        self.assertNotIn("__import__", out)
        self.assertEqual(len(out.splitlines()), 2)

    def test_changed_requirement(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            app = root / "app.py"
            test = root / "test_plan.py"
            def check(value, assertion):
                app.write_text(f"def quota(): return {value}\n")
                test.write_text("from app import quota\n" + assertion)
                result = subprocess.run([sys.executable, "-B", str(test)], capture_output=True)
                if result.returncode:
                    self.assertIn(b"AssertionError", result.stderr)
                return result.returncode
            self.assertEqual([check(2, OLD), check(3, OLD), check(3, NEW), check(2, NEW)],
                             [0, 1, 0, 1])
        self.exercise(change(), [], "failure")
        self.exercise(change(), [COMMENT], "success")


if __name__ == "__main__":
    unittest.main()
