"""Hidden acceptance tests for the awr task (TASK.md). Run with AWR_REPO=<repo root>."""
import hashlib, json, os, pathlib, subprocess, sys, tempfile, unittest

REPO = pathlib.Path(os.environ["AWR_REPO"]).resolve()
SRC = REPO / "src"
sys.path.insert(0, str(SRC))

from awr import policy, select, validate  # noqa: E402


def write(root, rel, data):
    p = pathlib.Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    (p.write_bytes if isinstance(data, bytes) else lambda d: p.write_text(d, encoding="utf-8", newline=""))(data)
    return p


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self._tmp.name) / "root"
        self.root.mkdir()
        self.outside = pathlib.Path(self._tmp.name) / "outside"
        self.outside.mkdir()

    def tearDown(self):
        self._tmp.cleanup()


class PolicyTests(Base):
    def test_relative_inside(self):
        write(self.root, "a/b.py", "x\n")
        out = policy.resolve_paths(str(self.root), ["a/b.py"])
        self.assertEqual(out, [(self.root / "a/b.py").resolve()])

    def test_dotdot_escape(self):
        write(self.outside, "secret.txt", "s")
        with self.assertRaises(policy.PolicyError):
            policy.resolve_paths(self.root, ["../outside/secret.txt"])

    def test_absolute_outside(self):
        p = write(self.outside, "secret.txt", "s")
        with self.assertRaises(policy.PolicyError):
            policy.resolve_paths(self.root, [str(p)])

    def test_absolute_inside_allowed(self):
        p = write(self.root, "c.py", "c")
        self.assertEqual(policy.resolve_paths(self.root, [str(p)]), [p.resolve()])

    def test_missing_file(self):
        with self.assertRaises(policy.PolicyError):
            policy.resolve_paths(self.root, ["nope.py"])

    def test_directory_rejected(self):
        (self.root / "d").mkdir()
        with self.assertRaises(policy.PolicyError):
            policy.resolve_paths(self.root, ["d"])

    def test_root_not_dir(self):
        with self.assertRaises(policy.PolicyError):
            policy.resolve_paths(self.root / "missing", ["a.py"])

    def test_empty_path(self):
        with self.assertRaises(policy.PolicyError):
            policy.resolve_paths(self.root, [""])

    def test_duplicates_removed_order_kept(self):
        write(self.root, "a.py", "a")
        write(self.root, "b.py", "b")
        out = policy.resolve_paths(self.root, ["b.py", "a.py", "./b.py"])
        self.assertEqual(out, [(self.root / "b.py").resolve(), (self.root / "a.py").resolve()])

    @unittest.skipUnless(os.name == "nt", "junctions are Windows-only")
    def test_junction_escape(self):
        import _winapi
        write(self.outside, "secret.txt", "s")
        _winapi.CreateJunction(str(self.outside), str(self.root / "j"))
        with self.assertRaises(policy.PolicyError):
            policy.resolve_paths(self.root, ["j/secret.txt"])


class SelectTests(Base):
    def test_ids_and_crlf(self):
        a = write(self.root, "a.py", b"one\r\ntwo\r\n")
        b = write(self.root, "b.py", b"three\n")
        out = select.select_inputs([a, b])
        self.assertEqual([s.file_id for s in out], ["F1", "F2"])
        self.assertEqual(out[0].text, "one\ntwo\n")
        self.assertEqual(out[0].path, a)

    def test_file_limit_exact_and_over(self):
        ok = write(self.root, "ok.txt", b"x" * 100)
        big = write(self.root, "big.txt", b"x" * 101)
        self.assertEqual(len(select.select_inputs([ok], max_file_bytes=100)), 1)
        with self.assertRaises(select.BudgetError):
            select.select_inputs([big], max_file_bytes=100)

    def test_total_limit(self):
        a = write(self.root, "a.txt", b"x" * 60)
        b = write(self.root, "b.txt", b"x" * 40)
        c = write(self.root, "c.txt", b"x" * 1)
        self.assertEqual(len(select.select_inputs([a, b], max_total_bytes=100)), 2)
        with self.assertRaises(select.BudgetError):
            select.select_inputs([a, b, c], max_total_bytes=100)

    def test_max_files(self):
        ps = [write(self.root, f"f{i}.txt", b"x") for i in range(3)]
        with self.assertRaises(select.BudgetError):
            select.select_inputs(ps, max_files=2)

    def test_minified_one_line_byte_gate(self):
        m = write(self.root, "app.min.js", b"a" * 120_000)
        with self.assertRaises(select.BudgetError):
            select.select_inputs([m], max_file_bytes=100_000)

    def test_invalid_utf8_replaced(self):
        p = write(self.root, "bin.txt", b"ok\xff\xfe\n")
        self.assertIn("ok", select.select_inputs([p])[0].text)


def sec(text, fid="F1"):
    return select.Section(file_id=fid, path=pathlib.Path("x.py"), text=text)


TEXT = "alpha\nbeta = 1\ngamma\ndelta = 2\nbeta = 1\n"


def finding(snippet, fid="F1", lines=None, claim="c"):
    c = {"file_id": fid, "snippet": snippet}
    if lines is not None:
        c["lines"] = lines
    return {"claim": claim, "citations": [c]}


class ValidateTests(unittest.TestCase):
    def run_v(self, findings, **extra):
        return validate.validate({"findings": findings, **extra}, [sec(TEXT)])

    def test_kept_unchanged(self):
        f = finding("gamma", lines="3")
        r = self.run_v([f])
        self.assertEqual(r.kept, [finding("gamma", lines="3")])
        self.assertEqual(r.dropped, [])

    def test_unknown_file_id(self):
        r = self.run_v([finding("gamma", fid="F9")])
        self.assertEqual(r.kept, [])
        self.assertEqual(len(r.dropped), 1)
        self.assertIsInstance(r.dropped[0][1], str)

    def test_snippet_absent(self):
        self.assertEqual(self.run_v([finding("epsilon")]).kept, [])

    def test_no_whitespace_normalization(self):
        self.assertEqual(self.run_v([finding("beta  = 1")]).kept, [])

    def test_crlf_snippet_normalized(self):
        self.assertEqual(len(self.run_v([finding("gamma\r\ndelta")]).kept), 1)

    def test_multiline_range(self):
        self.assertEqual(len(self.run_v([finding("gamma\ndelta", lines="3-4")]).kept), 1)
        self.assertEqual(self.run_v([finding("gamma\ndelta", lines="3")]).kept, [])

    def test_wrong_lines(self):
        self.assertEqual(self.run_v([finding("gamma", lines="1-2")]).kept, [])

    def test_second_occurrence_in_range(self):
        self.assertEqual(len(self.run_v([finding("beta = 1", lines="5")]).kept), 1)

    def test_malformed_and_out_of_range_lines(self):
        self.assertEqual(self.run_v([finding("gamma", lines="x")]).kept, [])
        self.assertEqual(self.run_v([finding("gamma", lines="999")]).kept, [])

    def test_empty_snippet(self):
        self.assertEqual(self.run_v([finding("")]).kept, [])

    def test_bad_findings(self):
        r = self.run_v([{"claim": "c", "citations": []}, {"claim": "", "citations": finding("gamma")["citations"]}, "nope"])
        self.assertEqual(r.kept, [])
        self.assertEqual(len(r.dropped), 3)

    def test_one_bad_citation_drops_finding(self):
        f = {"claim": "c", "citations": [{"file_id": "F1", "snippet": "gamma"}, {"file_id": "F1", "snippet": "zzz"}]}
        self.assertEqual(self.run_v([f]).kept, [])

    def test_order_preserved(self):
        r = self.run_v([finding("delta", claim="2"), finding("zzz"), finding("alpha", claim="1")])
        self.assertEqual([k["claim"] for k in r.kept], ["2", "1"])

    def test_defaults(self):
        r = self.run_v([])
        self.assertEqual(r.uncertainties, [])
        self.assertIs(r.needs_more_context, False)

    def test_passthrough_fields(self):
        r = self.run_v([], uncertainties=["u"], needs_more_context=True)
        self.assertEqual(r.uncertainties, ["u"])
        self.assertIs(r.needs_more_context, True)

    def test_string_json(self):
        r = validate.validate(json.dumps({"findings": [finding("gamma")]}), [sec(TEXT)])
        self.assertEqual(len(r.kept), 1)

    def test_response_errors(self):
        for bad in ["{not json", "[]", json.dumps({"uncertainties": []}), json.dumps({"findings": {}})]:
            with self.subTest(bad=bad), self.assertRaises(validate.ResponseError):
                validate.validate(bad, [sec(TEXT)])


def tree_hash(root):
    h = hashlib.sha256()
    for p in sorted(pathlib.Path(root).rglob("*")):
        h.update(str(p.relative_to(root)).encode())
        if p.is_file():
            h.update(p.read_bytes())
    return h.hexdigest()


class CliTests(Base):
    def cli(self, *args, response=None):
        env = dict(os.environ, PYTHONPATH=str(SRC))
        env.pop("AWR_STUB_RESPONSE_FILE", None)
        if response is not None:
            rf = pathlib.Path(self._tmp.name) / "resp.json"
            rf.write_text(response if isinstance(response, str) else json.dumps(response), encoding="utf-8")
            env["AWR_STUB_RESPONSE_FILE"] = str(rf)
        return subprocess.run([sys.executable, "-m", "awr", "ask", *args], capture_output=True, text=True,
                              env=env, stdin=subprocess.DEVNULL, timeout=60, cwd=self._tmp.name)

    def setUp(self):
        super().setUp()
        write(self.root, "pkg/mod.py", "alpha\nbeta = 1\ngamma\n")
        write(self.root, "b.py", "delta\n")

    def test_missing_question(self):
        self.assertEqual(self.cli("--root", str(self.root), "--path", "b.py").returncode, 2)

    def test_missing_path(self):
        self.assertEqual(self.cli("--root", str(self.root), "--question", "q").returncode, 2)

    def test_dry_run(self):
        r = self.cli("--root", str(self.root), "--question", "q", "--path", "pkg/mod.py", "--path", "b.py", "--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json.loads(r.stdout)
        self.assertEqual([f["path"] for f in d["files"]], ["pkg/mod.py", "b.py"])
        self.assertEqual([f["file_id"] for f in d["files"]], ["F1", "F2"])
        self.assertEqual(d["total_bytes"], sum(f["bytes"] for f in d["files"]))
        self.assertEqual(d["files"][1]["bytes"], (self.root / "b.py").stat().st_size)

    def test_policy_exit(self):
        write(self.outside, "s.txt", "s")
        r = self.cli("--root", str(self.root), "--question", "q", "--path", "../outside/s.txt", "--json")
        self.assertEqual(r.returncode, 3)
        self.assertEqual(r.stdout.strip(), "")
        self.assertTrue(r.stderr.strip())

    def test_budget_exit(self):
        write(self.root, "huge.txt", b"x" * 200_001)
        r = self.cli("--root", str(self.root), "--question", "q", "--path", "huge.txt", "--json")
        self.assertEqual(r.returncode, 3)
        self.assertEqual(r.stdout.strip(), "")

    def test_default_stub(self):
        r = self.cli("--root", str(self.root), "--question", "q", "--path", "b.py", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json.loads(r.stdout)
        self.assertEqual((d["kept"], d["dropped"], d["uncertainties"], d["needs_more_context"]), ([], [], ["stub worker"], False))

    def test_stub_file_validated(self):
        resp = {"findings": [finding("gamma", lines="3"), finding("nope")], "uncertainties": ["u"], "needs_more_context": True}
        r = self.cli("--root", str(self.root), "--question", "q", "--path", "pkg/mod.py", "--json", response=resp)
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json.loads(r.stdout)
        self.assertEqual(d["kept"], [finding("gamma", lines="3")])
        self.assertEqual(d["dropped"][0]["finding"], finding("nope"))
        self.assertIsInstance(d["dropped"][0]["reason"], str)
        self.assertEqual((d["uncertainties"], d["needs_more_context"]), (["u"], True))

    def test_malformed_response_exit(self):
        r = self.cli("--root", str(self.root), "--question", "q", "--path", "b.py", "--json", response="{oops")
        self.assertEqual(r.returncode, 4)

    def test_plain_output(self):
        r = self.cli("--root", str(self.root), "--question", "q", "--path", "b.py")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(r.stdout.strip())

    def test_root_never_modified(self):
        before = tree_hash(self.root)
        self.cli("--root", str(self.root), "--question", "q", "--path", "b.py", "--dry-run")
        self.cli("--root", str(self.root), "--question", "q", "--path", "b.py", "--json")
        self.cli("--root", str(self.root), "--question", "q", "--path", "b.py", "--json", response="{oops")
        self.cli("--root", str(self.root), "--question", "q", "--path", "missing.py")
        self.assertEqual(tree_hash(self.root), before)


if __name__ == "__main__":
    unittest.main()
