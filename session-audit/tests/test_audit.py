import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import audit  # noqa: E402

SECRET = "PRIVATE-NOTE-7f3a"  # must never appear in any report


def ts(minutes: float) -> str:
    return f"2026-12-01T10:{int(minutes):02d}:{int(minutes % 1 * 60):02d}Z" if minutes < 60 else \
        f"2026-12-01T{10 + int(minutes // 60):02d}:{int(minutes % 60):02d}:00Z"


class Log:
    """Builds a synthetic Claude Code transcript."""

    def __init__(self, session="s1", cwd="C:/work/demo"):
        self.lines, self.session, self.cwd, self.n = [], session, cwd, 0

    def add(self, **ev):
        ev.setdefault("sessionId", self.session)
        ev.setdefault("cwd", self.cwd)
        self.lines.append(json.dumps(ev))
        return self

    def user_text(self, text, minute=0):
        return self.add(type="user", timestamp=ts(minute), message={"role": "user", "content": text})

    def request(self, minute, read=0, w1h=0, w5m=0, inp=2, out=100, model="claude-opus-5-5", tools=(), speed="standard"):
        self.n += 1
        usage = {"input_tokens": inp, "cache_read_input_tokens": read, "cache_creation_input_tokens": w1h + w5m,
                 "cache_creation": {"ephemeral_1h_input_tokens": w1h, "ephemeral_5m_input_tokens": w5m},
                 "output_tokens": out, "speed": speed}
        content = [{"type": "text", "text": SECRET}] + [
            {"type": "tool_use", "id": f"tu{self.n}-{i}", "name": name, "input": inp_}
            for i, (name, inp_) in enumerate(tools)]
        # Claude Code writes one record per content block, each repeating the usage.
        for block in content:
            self.add(type="assistant", timestamp=ts(minute), requestId=f"req{self.n}",
                     message={"id": f"msg{self.n}", "model": model, "usage": usage, "content": [block]})
        return self

    def result(self, minute, tool_index, chars, error=False):
        return self.add(type="user", timestamp=ts(minute), message={"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": f"tu{self.n}-{tool_index}", "is_error": error,
             "content": SECRET + "x" * max(0, chars - len(SECRET))}]})

    def compact(self, minute, pre=200_000, post=30_000):
        return self.add(type="system", subtype="compact_boundary", timestamp=ts(minute),
                        content=SECRET, compactMetadata={"preTokens": pre, "postTokens": post})

    def write(self, root: Path, name=None, sub=None):
        folder = root / "C--work-demo"
        if sub:
            folder = folder / sub / "subagents"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{name or self.session}.jsonl"
        path.write_text("\n".join(self.lines) + "\n", encoding="utf-8")
        return path


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def report(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = audit.main(["--root", str(self.root), "--json", *args])
        self.assertEqual(rc, 0)
        return json.loads(out.getvalue())

    def markdown(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            audit.main(["--root", str(self.root), *args])
        return out.getvalue()


class CostTests(Base):
    def test_dedupe_and_published_prices(self):
        Log().user_text(SECRET).request(0, w1h=50_000, out=1_000, tools=[("Read", {"file_path": "a.py"})]) \
            .result(0.5, 0, 400).request(1, read=50_000, w1h=1_000, out=500).write(self.root)
        r = self.report()["ALL"]
        self.assertEqual(r["requests"], 2)  # four records, two requests
        expected = (50_000 * 8 + 1_000 * 20 + 2 * 4 + 50_000 * 0.2 + 1_000 * 8 + 500 * 20 + 2 * 4) / 1e6
        self.assertAlmostEqual(r["cost_usd"], round(expected, 2))
        self.assertEqual(r["startup_tokens_median"], 50_002)

    def test_fast_mode_and_haiku_long_context(self):
        fast = audit.Request(None, "claude-opus-5-5", 0, 0, 0, 0, 1_000_000, speed="fast")
        self.assertAlmostEqual(fast.cost, 40.0)
        short = audit.Request(None, "claude-haiku-5-5", 50_000, 0, 0, 0, 0)
        long = audit.Request(None, "claude-haiku-5-5", 150_000, 0, 0, 0, 0)
        self.assertAlmostEqual(short.cost, 0.005)
        self.assertAlmostEqual(long.cost, 0.075)

    def test_unknown_model_flagged(self):
        Log().request(0, w1h=20_000, model="claude-future-9").write(self.root)
        self.assertEqual(self.report()["ALL"]["unpriced_models"], ["claude-future-9"])


class RebuildTests(Base):
    def test_causes(self):
        log = Log()
        log.request(0, w1h=60_000)
        log.request(1, read=60_000, w1h=500)            # normal growth
        log.request(70, w1h=61_000)                      # idle 69 minutes > 1h TTL
        log.compact(71).request(72, w1h=30_000)          # after compaction
        log.request(73, w1h=31_000, model="claude-sonnet-5-5")  # model switch
        log.request(74, w1h=32_000, model="claude-sonnet-5-5")  # no cause found
        log.write(self.root)
        r = self.report()["ALL"]
        self.assertEqual(r["rebuilds"], {"idle past cache TTL": 1, "compaction": 1, "model switch": 1, "unexplained": 1})
        self.assertEqual(r["compactions"], 1)
        self.assertGreater(r["rebuild_share_of_cost"]["idle past cache TTL"], 0)

    def test_five_minute_ttl_when_no_hour_writes(self):
        Log().request(0, w5m=40_000).request(7, w5m=40_500).write(self.root)
        self.assertEqual(self.report()["ALL"]["rebuilds"], {"idle past cache TTL": 1})


class ContextTests(Base):
    def test_repeated_reads_reset_by_edit_and_compaction(self):
        log = Log()
        read = ("Read", {"file_path": "C:\\Work\\A.py"})
        log.request(0, w1h=20_000, tools=[read]).result(0, 0, 4_000)
        log.request(1, read=20_000, tools=[read]).result(1, 0, 4_000)           # repeat 1
        log.request(2, read=20_000, tools=[("Edit", {"file_path": "c:/work/a.py"})]).result(2, 0, 50)
        log.request(3, read=20_000, tools=[read]).result(3, 0, 4_000)           # after edit: fine
        log.compact(4).request(5, w1h=10_000, tools=[read]).result(5, 0, 4_000)  # after compaction: fine
        log.request(6, read=10_000, tools=[read]).result(6, 0, 4_000)           # repeat 2
        log.request(7, read=10_000)
        log.write(self.root)
        r = self.report("--show-paths")["ALL"]
        self.assertEqual(r["repeated_reads"], 2)
        self.assertEqual(r["most_reread_paths"], {"c:/work/a.py": 2})

    def test_tool_output_carry_until_compaction(self):
        log = Log()
        log.request(0, w1h=10_000, tools=[("Bash", {"command": "x"})]).result(0, 0, 40_000)
        for m in range(1, 5):
            log.request(m, read=20_000, w1h=100)
        log.compact(5).request(6, w1h=10_000)
        log.write(self.root)
        th = audit.parse_thread(next(self.root.rglob("*.jsonl")), "main")
        _, per_1k, by_tool = audit.carry_costs(th)
        # 10,000 tokens: written once on request 2 (1h rate $8/M), read on requests 3-5 ($0.20/M), then dropped.
        self.assertAlmostEqual(by_tool["Bash"], 10_000 * (8 + 3 * 0.2) / 1e6)
        self.assertAlmostEqual(per_1k, 1_000 * (8 + 5 * 0.2) / 1e6)  # written once, read by 5 later requests
        r = self.report()["ALL"]
        self.assertEqual(r["big_outputs_by_tool"], {"Bash": 1})
        self.assertGreater(r["tool_output_carry_share"]["Bash"], 0)

    def test_prompt_buckets_and_caps(self):
        Log().request(0, w1h=40_000).request(1, read=160_000, w1h=100).write(self.root)
        r = self.report()["ALL"]
        self.assertGreater(r["cost_by_prompt_size"]["<50k"], 0)
        self.assertGreater(r["cost_by_prompt_size"]["100-200k"], 0)
        self.assertGreater(r["read_cost_above"]["100k"], r["read_cost_above"]["150k"])

    def test_startup_parts(self):
        log = Log()
        tools = [{"name": "Read", "description": "r" * 380}, {"name": "mcp__browser__click", "description": "b" * 560},
                 {"name": "mcp__0a1b2c3d-1111-2222-3333-444455556666__x", "description": "c" * 60}]
        log.add(type="api-request-shape", timestamp=ts(0), shape={"tools": tools, "system": [{"type": "text", "text": "s" * 1000}]})
        claude_md = "Contents of C:/w/CLAUDE.md (project instructions)\n" + SECRET + "\n"
        skills = "The following skills are available for use with the Skill tool:\n- a: " + "k" * 400 + "\n"
        log.add(type="api-request-blob", message={"role": "user", "content": [{"type": "text", "text": SECRET + "\n" + claude_md + skills}]})
        log.request(0, w1h=3_000).request(1, read=3_000, w1h=100)
        # Later requests' shapes and blobs are not startup context.
        log.add(type="api-request-blob", message={"role": "user", "content": "x" * 5_000})
        log.write(self.root)
        th = audit.parse_thread(next(self.root.rglob("*.jsonl")), "main")
        parts = th.startup_parts
        self.assertEqual(parts["system prompt"], 1000)
        self.assertEqual(parts["CLAUDE.md chain"], len(claude_md))
        self.assertEqual(parts["skill listing"], len(skills))
        self.assertEqual(parts["other messages"], len(SECRET) + 1)
        self.assertIn("MCP tools: browser", parts)
        self.assertIn("MCP tools: account connector", parts)
        r = self.report()["ALL"]
        self.assertEqual(r["startup_parts_sessions"], 1)
        total = sum(parts.values())
        self.assertEqual(r["startup_parts_tokens_mean"]["system prompt"], round(1000 * 3_002 / total))
        self.assertNotIn(SECRET, json.dumps(r) + self.markdown())

    def test_startup_changes_and_denied_tools(self):
        def session(name, day, tools, minute=0):
            log = Log(session=name)
            stamp = f"2026-12-{day:02d}T10:00:00Z"
            log.add(type="api-request-shape", timestamp=stamp,
                    shape={"tools": [{"name": n, "description": "d" * 2_900} for n in tools], "system": []})
            log.add(type="assistant", timestamp=stamp, requestId=f"r-{name}", message={
                "id": f"m-{name}", "model": "claude-opus-5-5", "content": [],
                "usage": {"input_tokens": 0, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 1_000 * len(tools),
                          "cache_creation": {"ephemeral_1h_input_tokens": 1_000 * len(tools)}, "output_tokens": 1}})
            log.write(self.root)
        session("a", 1, ["Read", "Big"])
        session("b", 3, ["Read", "Big", "mcp__new__x", "SuggestSkills"])
        session("c", 5, ["Read", "mcp__new__x", "SuggestSkills", "mcp__gone__y"])
        settings = self.root / "settings.json"
        settings.write_text(json.dumps({"permissions": {"deny": ["SuggestSkills", "mcp__gone", "Read(./x)", "Big"]}}))
        sc = self.report("--settings", str(settings))["ALL"]["startup_changes"]
        self.assertEqual(sc["window"], ["2026-12-01", "2026-12-05"])
        self.assertEqual({c["part"]: (c["first"], c["last"]) for c in sc["changes"]},
                         {"tool: Big": ("2026-12-01", "2026-12-03"), "MCP tools: new": ("2026-12-03", "2026-12-05"),
                          "tool: SuggestSkills": ("2026-12-03", "2026-12-05"), "MCP tools: gone": ("2026-12-05", "2026-12-05")})
        # Judged on the newest logged tool list: Big is no longer sent, a Read(...) rule is not a tool rule.
        self.assertEqual(sc["denied_but_sent"], ["SuggestSkills", "mcp__gone__y"])
        self.assertIn("Denied in settings but still sent", self.markdown("--settings", str(settings)))
        missing = self.report("--settings", str(self.root / "none.json"))["ALL"]["startup_changes"]
        self.assertEqual(missing["denied_but_sent"], [])

    def test_shell_output_by_program(self):
        cases = {"cd /x && cat a.txt": "cat", "FOO=1 python -I s.py": "python", "C:/P/Python314/python.exe x": "python",
                 "git -C repo status": "git status", "git -C": "git", "git status --short": "git status", "gh run view 5": "gh run",
                 "for f in *; do wc -l $f; done": "wc", "set -e; sed -n 1,5p f": "sed", "": "?",
                 "& \"C:\\Tools\\rg.exe\" foo": "rg"}
        for command, program in cases.items():
            self.assertEqual(audit.shell_program(command), program, command)
        Log().request(0, w1h=10_000, tools=[("Bash", {"command": "cat " + SECRET}), ("PowerShell", {"command": "git log -5"})]) \
            .result(0, 0, 4_000).result(0, 1, 800).write(self.root)
        r = self.report()["ALL"]
        self.assertEqual(r["shell_output_tokens_by_program"], {"cat": 1_000, "git log": 200})
        self.assertNotIn(SECRET, json.dumps(r) + self.markdown())

    def test_errors_counted(self):
        Log().request(0, w1h=10_000, tools=[("Bash", {"command": "x"})]).result(0, 0, 100, error=True) \
            .request(1, read=10_000).write(self.root)
        self.assertEqual(self.report()["ALL"]["tool_errors"], {"Bash": "1/1"})


class WhatIfTests(Base):
    def test_window_simulation(self):
        log = Log()
        log.request(0, w1h=60_000)
        for m in range(1, 30):
            log.request(m, read=60_000 + (m - 1) * 10_000, w1h=10_000)  # grows to 350k
        for m in range(30, 230):
            log.request(m / 4, read=350_000, w1h=100)                   # then stays there
        log.compact(59).request(59.5, w1h=80_000)                       # real compaction to 80k
        log.write(self.root)
        th = audit.parse_thread(next(self.root.rglob("*.jsonl")), "main")
        same = audit.what_if([th], 400_000)
        self.assertEqual(same["compactions"], 0)
        self.assertEqual(same["change"], 0)
        lower = audit.what_if([th], 200_000)
        self.assertGreater(lower["compactions"], 0)
        self.assertLess(lower["change"], 0)  # a long plateau: reads avoided outweigh a few compactions
        self.assertEqual(lower["post_compaction_prompt"], 80_002)  # plus 2 uncached input tokens
        tiny = audit.what_if([th], 115_000)  # trigger 82k, just above the 80k reset: compacts constantly
        self.assertGreater(tiny["change"], lower["change"])
        r = self.report("--what-if", "200k,400000")["ALL"]
        self.assertEqual([w["window"] for w in r["what_if"]], [200_000, 400_000])
        self.assertEqual(audit.main(["--root", str(self.root), "--what-if", "big"]), 2)

    def test_until_window(self):
        Log().request(0, w1h=20_000).request(90, read=20_000, w1h=100).write(self.root)  # 10:00 and 11:30
        self.assertEqual(self.report("--until", "2026-12-01"), {})
        th = audit.parse_thread(next(self.root.rglob("*.jsonl")), "main", since=audit.datetime(2026, 12, 1, 11, tzinfo=audit.timezone.utc).timestamp())
        self.assertEqual(len(th.requests), 1)
        self.assertFalse(th.started)
        self.assertEqual(audit.carry_costs(th)[0], 0.0)  # startup context not attributed mid-session


class ScopeTests(Base):
    def test_subagent_joins_parent_project_and_filters(self):
        Log(session="p1", cwd="C:/work/alpha").request(0, w1h=10_000).write(self.root, name="p1")
        Log(session="p1", cwd="C:/elsewhere/beta").request(0, w1h=5_000, model="claude-haiku-5-5") \
            .write(self.root, name="agent-x", sub="p1")
        rep = self.report()
        self.assertEqual(rep["alpha"]["subagent_threads"], 1)
        self.assertNotIn("beta", rep)
        self.assertEqual(set(self.report("--project", "zzz")), set())
        self.assertEqual(self.report("--since", "2027-01-01"), {})

    def test_never_prints_content_and_redacts(self):
        Log(cwd="C:/work/secret-project").user_text(SECRET).request(0, w1h=20_000, tools=[("Read", {"file_path": "C:/s/notes.md"})]) \
            .result(0, 0, 3_000).compact(1).request(2, w1h=10_000, tools=[("Read", {"file_path": "C:/s/notes.md"})]) \
            .result(2, 0, 3_000).request(3, read=10_000, tools=[("Read", {"file_path": "C:/s/notes.md"})]).result(3, 0, 3_000) \
            .write(self.root)
        for out in (self.markdown("--show-paths"), json.dumps(self.report("--show-paths"))):
            self.assertNotIn(SECRET, out)
        red = json.dumps(self.report("--redact", "--show-paths")) + self.markdown("--redact", "--show-paths")
        self.assertNotIn("secret-project", red)
        self.assertNotIn("notes.md", red)

    def test_bad_arguments(self):
        self.assertEqual(audit.main(["--root", str(self.root / "missing")]), 2)
        self.assertEqual(audit.main(["--root", str(self.root), "--since", "12/01/2026"]), 2)


if __name__ == "__main__":
    unittest.main()
