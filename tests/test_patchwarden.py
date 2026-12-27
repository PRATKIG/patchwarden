import contextlib
import io
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from patchwarden import EditError, apply, parse, prepare
from patchwarden.cli import main

EXAMPLES = Path(__file__).parent.parent / "examples"


def block(path, search, replace):
    return f"{path}\n<<<<<<< SEARCH\n{search}=======\n{replace}>>>>>>> REPLACE\n"


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name, "project").resolve()
        self.root.mkdir()
        self.write("a.py", "def f():\n    x = 1\n    return x\n\n\ndef g():\n    y = 1\n    return y\n")

    def write(self, name, text):
        self.root.joinpath(name).write_bytes(text.encode())

    def read(self, name):
        return self.root.joinpath(name).read_bytes().decode()

    def refuse(self, message, reply, **options):
        with self.assertRaisesRegex(EditError, message):
            prepare(reply, self.root, **options)


class Parsing(unittest.TestCase):
    def test_path_styles(self):
        for line in ("a/b.py", "`a/b.py`", "**a/b.py**", "### a/b.py", "a/b.py:", "a/b.py\n```python"):
            self.assertEqual(parse(block(line, "x\n", "y\n"))[0].path, "a/b.py")

    def test_cut_off_or_empty_replies(self):
        for reply, message in (("hello", "no SEARCH"), ("a.py\n<<<<<<< SEARCH\nx\n=======\ny", "cut off"),
                               ("<<<<<<< SEARCH\nx\n=======\n>>>>>>> REPLACE", "file path"),
                               ("a\n<<<<<<< SEARCH\nx\n<<<<<<< SEARCH", "before the one")):
            with self.assertRaisesRegex(EditError, message):
                parse(reply)


class Preparing(Case):
    def test_several_edits_build_on_each_other(self):
        plan = prepare(block("a.py", "    x = 1\n", "    x = 2\n") + block("a.py", "    x = 2\n", "    x = 3\n")
                       + block("new/b.py", "", "z = 1\n"), self.root)
        self.assertIn("x = 1", self.read("a.py"))
        self.assertTrue(apply(plan).kept)
        self.assertIn("x = 3", self.read("a.py"))
        self.assertEqual(self.read("new/b.py"), "z = 1\n")

    def test_text_that_is_not_unique_is_refused(self):
        self.write("b.txt", "same\nother\nsame\n")
        self.refuse(r"appears 2 times \(lines 1, 3\)", block("b.txt", "same\n", "x\n"))

    def test_wrong_indentation_is_corrected(self):
        plan = prepare(block("a.py", "x = 1\nreturn x\n", "if True:\n    x = 5\nreturn x\n"), self.root)
        apply(plan)
        self.assertIn("    if True:\n        x = 5\n    return x\n", self.read("a.py"))
        self.assertIn("indentation", plan.notes[0])

    def test_missing_text_shows_the_closest_lines(self):
        self.refuse("closest lines start at line 2:\n    x = 1", block("a.py", "    x = 10\n", "    x = 2\n"))

    def test_one_bad_edit_stops_all_and_every_problem_is_listed(self):
        reply = block("a.py", "    x = 1\n", "    x = 2\n") + block("no.py", "a\n", "b\n") + block("a.py", "zzz\n", "b\n")
        with self.assertRaises(EditError) as caught:
            prepare(reply, self.root)
        self.assertIn("no.py does not exist", str(caught.exception))
        self.assertIn("a.py: the SEARCH text", str(caught.exception))

    def test_nothing_outside_the_project(self):
        os.symlink(self.root.parent, self.root / "link")
        for path in ("../evil.py", "/etc/evil", "link/evil.py", "a/../../evil.py", "."):
            self.refuse("outside the project", block(path, "", "x\n"))
        for path in (".env", "sub/.env.local", ".git/hooks/pre-commit", "x/../.git/config", "certs/site.pem"):
            self.refuse("is protected", block(path, "", "x\n"))
        self.refuse("is protected", block("a.py", "    x = 1\n", ""), protected=("*.py",))

    def test_broken_syntax_is_refused(self):
        self.refuse(r"a.py would no longer be valid. line 2", block("a.py", "    x = 1\n", "    x = (\n"))
        self.write("c.json", '{"a": 1}\n')
        self.refuse("c.json would", block("c.json", '{"a": 1}\n', '{"a": 1,}\n'))
        self.write("old.py", "print 'python 2'\nx = 1\n")
        prepare(block("old.py", "x = 1\n", "x = 2\n"), self.root)

    def test_windows_line_endings_stay(self):
        self.write("w.txt", "one\r\ntwo\r\n")
        apply(prepare(block("w.txt", "two\n", "2\n3\n"), self.root))
        self.assertEqual(self.read("w.txt"), "one\r\n2\r\n3\r\n")


class Applying(Case):
    def test_failed_tests_restore_everything(self):
        (self.root / "a.py").chmod(0o755)
        before = self.read("a.py")
        reply = block("a.py", "    x = 1\n", "    x = 2\n") + block("new/deep/b.py", "", "z = 1\n")
        for command, text in ((f"{sys.executable} -c 'print(42); raise SystemExit(1)'", "42"), ("sleep 30", "stopped")):
            outcome = apply(prepare(reply, self.root), command, timeout=5 if "42" in command else 0.2)
            self.assertFalse(outcome.kept)
            self.assertIn(text, outcome.output)
            self.assertEqual((self.read("a.py"), os.listdir(self.root)), (before, ["a.py"]))
        self.assertTrue(apply(prepare(reply, self.root), "true").kept)
        self.assertEqual((self.root / "a.py").stat().st_mode & 0o777, 0o755)

    def test_a_file_that_changed_meanwhile_is_left_alone(self):
        plan = prepare(block("a.py", "    x = 1\n", "    x = 2\n"), self.root)
        plan.before[self.root / "a.py"] = b"older"
        kept = self.read("a.py")
        self.assertFalse(apply(plan).kept)
        self.assertEqual(self.read("a.py"), kept)


class CommandLine(Case):
    def test_examples(self):
        project = self.root / "p"
        shutil.copytree(EXAMPLES / "project", project)

        def cli(name, *args):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                code = main([str(EXAMPLES / name), "--root", str(project), "--test", f"{sys.executable} check.py", *args])
            return code, out.getvalue()

        self.assertEqual(cli("good.md", "--dry-run")[0], 0)
        self.assertNotIn("FR", (project / "cart.py").read_text())
        code, text = cli("bad.md")
        self.assertEqual(code, 1)
        self.assertIn("should give 15", text)
        self.assertNotIn("100", (project / "cart.py").read_text())
        self.assertEqual(cli("good.md")[0], 0)
        self.assertIn("FR", (project / "cart.py").read_text())
        self.assertEqual(cli("good.md")[0], 2)


if __name__ == "__main__":
    unittest.main()
