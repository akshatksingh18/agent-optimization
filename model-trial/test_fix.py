"""Hidden tests for the `fix` task in spec-fix.json. Run with TRIAL_REPO=<repo root>. The trial arms never see them."""
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path

REPO = Path(os.environ["TRIAL_REPO"]).resolve()
sys.path.insert(0, str(REPO / "session-audit"))
import audit  # noqa: E402


class FixTests(unittest.TestCase):
    def check(self, cases):
        for command, program in cases.items():
            with self.subTest(command=command):
                self.assertEqual(audit.shell_program(command), program)

    def test_ticket_examples(self):
        self.check({'T="$(cygpath -m "$TEMP")"; sed -n 1p notes.txt': "sed",
                    "MSG='first part' git commit -m x": "git commit"})

    def test_quoted_values(self):
        self.check({'A="one two" cat f': "cat", "A='one two'\ngrep x f": "grep", 'A="one two"/c cat f': "cat",
                    'A="it\'s here" wc f': "wc"})

    def test_substitution(self):
        self.check({"N=$(wc -l f) head f": "head", 'T="$(cygpath -m "$TEMP")/a b.txt"\ncat "$T"': "cat",
                    'T="$(cygpath -m "a b" "c d")" && tail f': "tail"})

    def test_separators_inside_values(self):
        self.check({'M="a; b" sed p f': "sed", "M='a && b' sort f": "sort", 'M="a | b"; uniq f': "uniq",
                    'M="$(ls; pwd)"; sed p f': "sed"})

    def test_several_assignments(self):
        self.check({"A='x y' B=\"z w\" C=1 sort f": "sort", "A='x y'; B=$(ls -l)\nC=1; wc f": "wc",
                    "cd /x && A='x y' git status": "git status"})

    def test_only_assignments(self):
        self.check({"A='x y'": "?", "N=$(wc -l f)": "?", 'A="x y"; B=1': "?"})

    def test_other_names_kept(self):
        self.check({"FOO=1 python -I s.py": "python", 'grep "A=b c" f': "grep", "git -C repo status": "git status",
                    "dd if=/dev/zero of=x": "dd", "for f in *; do wc -l $f; done": "wc", "": "?",
                    'cat "a b.txt"; X="c d"': "cat"})

    def test_long_commands_stay_fast(self):
        for command in ('A="' + "x " * 20_000, "A=" + "$(" * 10_000, 'A="' + '$("' * 10_000, "A=" + "'a b'" * 8_000 + " cat f",
                        'cat f "' + "B=c " * 10_000 + '"'):
            start = time.perf_counter()
            audit.shell_program(command)
            self.assertLess(time.perf_counter() - start, 2)

    def test_own_tests_pass(self):
        done = subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "session-audit/tests"],
                              cwd=REPO, capture_output=True, timeout=120)
        self.assertEqual(done.returncode, 0)


if __name__ == "__main__":
    unittest.main()
