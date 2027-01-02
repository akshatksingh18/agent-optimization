import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import audit  # noqa: E402

SECRET = "PRIVATE-NOTE-7f3a"  # must never appear in any report


def ts(minutes: float) -> str:
    return f"2026-12-01T10:{int(minutes):02d}:{int(minutes % 1 * 60):02d}Z" if minutes < 60 else \
        f"2026-12-01T{10 + int(minutes // 60):02d}:{int(minutes % 60):02d}:00Z"


class Log:
    """Builds a synthetic Claude Code transcript."""

    made = 0  # keeps request IDs unique across transcripts, as real ones are

    def __init__(self, session="s1", cwd="C:/work/demo"):
        self.lines, self.session, self.cwd, self.n = [], session, cwd, 0
        Log.made += 1
        self.id = Log.made

    def add(self, **ev):
        ev.setdefault("sessionId", self.session)
        ev.setdefault("cwd", self.cwd)
        self.lines.append(json.dumps(ev))
        return self

    def user_text(self, text, minute=0, **extra):
        return self.add(type="user", timestamp=ts(minute), message={"role": "user", "content": text}, **extra)

    def request(self, minute, read=0, w1h=0, w5m=0, inp=2, out=100, model="claude-opus-5-5", tools=(), speed="standard", **extra):
        self.n += 1
        usage = {"input_tokens": inp, "cache_read_input_tokens": read, "cache_creation_input_tokens": w1h + w5m,
                 "cache_creation": {"ephemeral_1h_input_tokens": w1h, "ephemeral_5m_input_tokens": w5m},
                 "output_tokens": out, "speed": speed}
        content = [{"type": "text", "text": SECRET}] + [
            {"type": "tool_use", "id": f"tu{self.n}-{i}", "name": name, "input": inp_}
            for i, (name, inp_) in enumerate(tools)]
        # Claude Code writes one record per content block, each repeating the usage.
        for block in content:
            self.add(type="assistant", timestamp=ts(minute), requestId=f"req{self.id}-{self.n}",
                     message={"id": f"msg{self.n}", "model": model, "usage": usage, "content": [block]}, **extra)
        return self

    def result(self, minute, tool_index, chars, error=False, text=None):
        return self.add(type="user", timestamp=ts(minute), message={"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": f"tu{self.n}-{tool_index}", "is_error": error,
             "content": text if text is not None else SECRET + "x" * max(0, chars - len(SECRET))}]})

    def compact(self, minute, pre=200_000, post=30_000, trigger="manual"):
        return self.add(type="system", subtype="compact_boundary", timestamp=ts(minute),
                        content=SECRET, compactMetadata={"preTokens": pre, "postTokens": post, "trigger": trigger})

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
        self.assertEqual(self.report()["ALL"]["unpriced_models"], {"claude-future-9": audit.DEFAULT_MODEL})

    def test_unlisted_model_uses_its_familys_newest_price(self):
        self.assertEqual(audit.priced_as("claude-sonnet-9"), "claude-sonnet-5-6")
        self.assertEqual(audit.priced_as("claude-haiku-4-5-20251001"), "claude-haiku-4-5")
        self.assertEqual(audit.priced_as("claude-opus-5-6[1m]"), "claude-opus-5-6")
        self.assertAlmostEqual(audit.Request(None, "claude-sonnet-9", 0, 0, 0, 0, 1_000_000).cost, 10.0)

    def test_cost_by_what_started_the_turn(self):
        human, clock = {"turnOrigin": "human"}, {"turnOrigin": "scheduled"}
        log = Log().user_text(SECRET, 0, **human).request(1, w1h=20_000, effort="high")
        log.user_text("wake", 5, **clock).request(6, read=20_000, out=1_000, effort="medium", attributionSkill="loop",
                                                  tools=[("Bash", {"command": "ls"})]).result(6.5, 0, 40)
        log.request(7, read=20_000, out=1_000, effort="medium")          # still the scheduled turn
        log.user_text("report", 8, origin={"kind": "task-notification"}).request(9, read=20_000)
        log.user_text("summary", 10, isCompactSummary=True, **human).write(self.root)
        Log().request(2, w5m=5_000).write(self.root, name="agent-a", sub="s1")
        r = self.report()["ALL"]
        self.assertEqual(r["turns"], {"you": 1, "schedule or loop": 1, "background task finished": 1})
        self.assertEqual(set(r["cost_by_turn_starter"]), set(r["turns"]) | {"subagents"})
        self.assertAlmostEqual(sum(r["cost_by_turn_starter"].values()), 1, places=2)
        self.assertAlmostEqual(r["cost_per_turn"]["schedule or loop"], 0.05)
        self.assertEqual(set(r["cost_by_effort"]), {"high", "medium", "not recorded"})
        self.assertEqual(list(r["cost_by_skill"]), ["loop"])

    def test_turn_started_before_the_window(self):
        Log().user_text("go", 0, turnOrigin="scheduled").request(120, w1h=20_000).write(self.root)
        th = audit.parse_thread(next(self.root.rglob("*.jsonl")), "main", since=audit.day_start("2026-12-01") + 11 * 3600)
        self.assertEqual(th.requests[0].starter, "schedule or loop")
        self.assertEqual(sum(th.turns.values()), 0)

    def test_usage_limits_counted_once_per_window(self):
        log = Log().request(0, w1h=20_000)
        for minute, status, reset in ((1, "rejected", 1_000), (2, "rejected", 1_000), (3, "rejected", 9_000), (4, "allowed", 5)):
            log.add(type="assistant", timestamp=ts(minute), quotaLimits={"status": status, "rateLimitType": "five_hour", "resetsAt": reset})
        log.write(self.root)
        self.assertEqual(self.report()["ALL"]["usage_limits_reached"], {"five_hour": 2})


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

    def test_growth_is_not_a_rebuild(self):
        Log().request(0, w5m=12_000).request(1, read=12_000, w5m=40_000).request(2, w5m=30_000, inp=0).write(self.root)
        th = audit.parse_thread(next(self.root.rglob("*.jsonl")), "main")
        self.assertEqual([x["tokens"] for x in audit.rebuilds(th)], [30_000])  # the second request only grew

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
                 'cd "/x"; T="$(cygpath -m "$TEMP")"; sed -n 1p f': "sed", 'T="$(cygpath -m "$TEMP")/a b.txt"\ncat "$T"': "cat",
                 "MSG='a b' git commit -m x": "git commit", "X=$(ls) grep y f": "grep",
                 'A="say \\"hi there\\"" cat f': "cat", 'R=$(gh run list -q ".[0] | (.id)"); gh run view "$R"': "gh run",
                 "A='x; y'": "?", 'A="' + "$(" * 20_000: "?",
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

    def test_larger_window_takes_out_real_compactions(self):
        log = Log().request(0, w1h=60_000)
        minute, size = 1, 60_000
        for _ in range(3):
            while size < 220_000:
                log.request(minute, read=size, w1h=10_000)
                minute, size = minute + 0.1, size + 10_000
            log.compact(minute, pre=size, trigger="auto").request(minute, w1h=80_000)
            minute, size = minute + 0.1, 80_000
        log.write(self.root)
        th = audit.parse_thread(next(self.root.rglob("*.jsonl")), "main")
        in_use, larger = audit.what_if([th], 250_000), audit.what_if([th], 2_000_000)
        self.assertEqual(in_use["compactions"], 3)               # the window in use reproduces reality
        self.assertAlmostEqual(in_use["change"], 0, delta=0.03)
        self.assertEqual(larger["compactions"], 0)
        self.assertNotAlmostEqual(larger["change"], 0, delta=0.03)

    def test_window_drift(self):
        Log().request(0, w1h=20_000).compact(1, pre=367_000, trigger="auto").request(2, w1h=9_000).write(self.root)
        settings = self.root / "settings.json"
        for body, found in (({"autoCompactWindow": 260_000}, 1), ({"autoCompactWindow": 400_000}, 0), ({}, 0), ([], 0),
                            ({"autoCompactWindow": 260_000, "modelSettings": {"claude-opus-5-5": {"autoCompactWindow": "auto"}}}, 0),
                            ({"modelSettings": {"claude-opus-5-5": {"autoCompactWindow": 260_000}}}, 1)):
            settings.write_text(json.dumps(body), encoding="utf-8")
            self.assertEqual(len(self.report("--settings", str(settings))["ALL"]["window_drift"]), found, body)
        self.assertIn("compacts at about 367,000", self.markdown("--settings", str(settings)))

    def test_idle_compaction(self):
        log = Log().request(0, w1h=200_000).request(120, w1h=201_000)         # back after two hours
        for m in range(121, 140):
            log.request(m, read=201_000)
        log.compact(140).request(140.5, w1h=60_000).write(self.root)
        Log(session="s2").request(0, w1h=150_000).write(self.root)              # never resumed
        rows = self.report("--idle-compact", "100k,180k")["ALL"]["idle_compaction"]["rows"]
        self.assertEqual([(x["resumed"], x["never_resumed"]) for x in rows], [(1, 1), (1, 0)])
        self.assertLess(rows[1]["change"], rows[0]["change"])  # the one never resumed only costs
        self.assertLess(rows[1]["change"], 0)
        self.assertIn("Compacting idle sessions", self.markdown("--idle-compact", "100k"))

    def test_output_cap_and_its_break_even(self):
        log = Log().request(0, w1h=100_000, tools=[("Bash", {"command": "cat a"}), ("Read", {"file_path": "a"})])
        log.result(0.1, 0, 22_000).result(0.2, 1, 22_000).request(1, read=100_000, w1h=5_500, tools=[("Bash", {"command": "ls"})])
        log.result(1.1, 0, 400).request(2, read=105_500, w1h=100).compact(3).request(4, w1h=30_000).write(self.root)
        low, high = self.report("--output-cap", "10k,30k")["ALL"]["output_caps"]
        self.assertEqual((low["calls_cut"], low["calls_cut_share"], high["calls_cut"]), (1, 0.5, 0))
        th = audit.parse_thread(next(self.root.rglob("*.jsonl")), "main")
        saved = 5_000 * (8 + 0.2) / 1e6      # 20,000 characters: one cache write, one read before the compaction
        extra = (105_502 * 0.2 + audit.REREAD_OUTPUT_TOKENS * 20) / 1e6
        self.assertAlmostEqual(low["saving_at_most"], saved / sum(r.cost for r in th.requests), places=3)
        self.assertAlmostEqual(low["break_even"], saved / (saved + extra), places=3)
        self.assertIsNone(high["break_even"])
        self.assertIn("Capping shell output", self.markdown("--output-cap", "10k,30k"))

    def test_model_table(self):
        ls = ("Bash", {"command": "ls"})
        log = Log().request(0, w1h=50_000, out=100, tools=[ls, ls]).result(0.1, 0, 4_000).result(0.1, 1, 2_000)
        log.request(1, read=50_000, w1h=2_000, out=300).request(2, w1h=52_500, model="claude-sonnet-5-6").write(self.root)
        opus, sonnet = sorted(self.report()["ALL"]["models"], key=lambda x: x["model"])
        self.assertEqual((opus["calls_per_request"], opus["tool_output_tokens_per_call"], opus["output_tokens_per_request"],
                          opus["context_growth_per_request"]), (1.0, 750, 200, 2_000))
        self.assertEqual((sonnet["calls_per_request"], sonnet["cost_per_call"], sonnet["context_growth_per_request"]), (0, None, None))

    def branch(self, log, session, keep=None):
        """A session that starts with a copy of `log`'s events under its own session ID."""
        new = Log(session=session)
        new.lines = [line.replace(f'"{log.session}"', f'"{session}"') for line in log.lines[:keep]]
        return new

    def test_copied_history_counts_once(self):
        ls = [("Bash", {"command": "ls"})]
        first = Log(session="parent").user_text("go", 0, turnOrigin="scheduled").request(0, w1h=50_000, tools=ls).result(0.1, 0, 4_000)
        first.compact(1, trigger="auto").request(2, w1h=30_000)
        child = self.branch(first, "child").user_text("more", 3, turnOrigin="scheduled").request(4, read=30_000, w1h=2_000, tools=ls).result(4.1, 0, 400)
        grandchild = self.branch(child, "grandchild").request(6, read=32_000, w1h=1_000)
        first.request(5, read=30_000, w1h=500)
        logs = (first, child, grandchild)
        for i, log in enumerate(logs):                                # whatever order the files are read in
            log.write(self.root, name=f"{2 - i}-{log.session}")
        a = self.report("--sessions", "3")["ALL"]
        self.assertEqual((a["requests"], a["compactions"]), (5, 1))
        rows = {x["session"]: x["requests"] for x in a["costliest_sessions"]}
        self.assertEqual((rows["parent"], sum(rows.values())), (3, 5))  # a copy its source never outgrew has no known owner
        self.assertEqual(sum(x["calls_per_request"] * x["requests"] for x in a["models"]), 2)
        self.assertEqual(a["turns"], {"schedule or loop": 2})
        self.assertGreaterEqual(a["startup_tokens_median"], 50_000)   # a copy's first new request is not a startup

    def test_copy_with_nothing_new(self):
        log = Log(session="parent").request(0, w1h=50_000).request(1, read=50_000, w1h=100)
        log.write(self.root)
        self.branch(log, "copy").write(self.root)
        a = self.report()["ALL"]
        self.assertEqual((a["requests"], a["sessions"]), (2, 1))

    def test_model_table_splits_effort(self):
        Log().request(0, w1h=50_000, out=100, effort="high").request(1, read=50_000, w1h=1_000, out=300, effort="medium") \
            .request(2, read=51_000, w1h=500, out=500, effort="medium").write(self.root)
        rows = {x["effort"]: x for x in self.report()["ALL"]["models"]}
        self.assertEqual({k: (v["requests"], v["output_tokens_per_request"]) for k, v in rows.items()},
                         {"high": (1, 100), "medium": (2, 400)})
        self.assertEqual(rows["medium"]["context_growth_per_request"], 750)
        self.assertIn("| claude-opus-5-5 | medium | 2 |", self.markdown())

    def test_costliest_sessions(self):
        for i, size in enumerate((10_000, 90_000, 40_000)):
            Log(session=f"session-{i}", cwd="C:/work/private-name").user_text("go", 0, turnOrigin="scheduled") \
                .request(0, w1h=size).write(self.root)
        Log(session="session-2").request(0, w5m=80_000).write(self.root, name="agent-a", sub="session-2")
        Log(session="session-2").request(0, w5m=80_000).write(self.root, name="agent-b", sub="session-2")
        rows = self.report("--sessions", "2")["ALL"]["costliest_sessions"]
        self.assertEqual([(x["requests"], x["main_starter"]) for x in rows], [(3, "subagents"), (1, "schedule or loop")])
        self.assertGreater(rows[0]["cost_usd"], rows[1]["cost_usd"])
        self.assertIn("## Costliest sessions", self.markdown("--sessions", "2"))
        red = json.dumps(self.report("--sessions", "3", "--redact")) + self.markdown("--sessions", "3", "--redact")
        self.assertNotIn("private-name", red)
        self.assertNotIn("session-", red.replace("session-audit", ""))

    def test_saved_baseline(self):
        Log(cwd="C:/work/private-name").user_text(SECRET).request(0, w1h=20_000, tools=[("Bash", {"command": "ls"})]) \
            .result(0, 0, 400).request(1, read=20_000, w1h=200, attributionSkill="private-skill").write(self.root)
        with tempfile.TemporaryDirectory() as other:
            path = Path(other) / "base.json"
            self.report("--save", str(path), "--until", "2027-01-01")
            text = path.read_text(encoding="utf-8")
            for private in ("private-name", "private-skill", "Bash", SECRET, "s1"):
                self.assertNotIn(private, text)
            result = self.report("--compare", str(path))["ALL"]["compare"]
            self.assertEqual(result["window"], "the start to 2027-01-01 (saved)")
            self.assertEqual({x["change"] for x in result["rows"]} - {None}, {0})
            path.write_text('{"figures": {}}', encoding="utf-8")
            self.assertEqual(audit.main(["--root", str(self.root), "--compare", str(path)]), 2)
            self.assertEqual(audit.main(["--root", str(self.root), "--compare", str(path) + ".missing.json"]), 2)

    def test_periods_and_comparison(self):
        for day, session in ((1, "a"), (2, "b"), (9, "c")):
            log = Log(session=session)
            log.user_text("go", 0, turnOrigin="scheduled").request(0, w1h=10_000 * day)
            log.lines = [x.replace("2026-12-01T", f"2026-12-{day:02d}T") for x in log.lines]
            log.write(self.root)
        rows = self.report("--by", "day")["ALL"]["periods"]["rows"]
        self.assertEqual([x["period"] for x in rows], ["2026-12-01", "2026-12-02", "2026-12-09"])
        self.assertEqual({x["scheduled_share"] for x in rows}, {1.0})
        weeks = self.report("--by", "week")["ALL"]["periods"]["rows"]
        self.assertEqual([(x["period"], x["sessions"]) for x in weeks], [("2026-11-30", 2), ("2026-12-07", 1)])
        args = ("--since", "2026-12-08", "--compare", "2026-12-01:2026-12-03")
        by_name = {x["figure"]: x for x in self.report(*args)["ALL"]["compare"]["rows"]}
        self.assertEqual((by_name["Requests"]["before"], by_name["Requests"]["now"]), (2, 1))
        self.assertAlmostEqual(by_name["Requests"]["change"], -0.5)
        self.assertIn("| Requests | 2 | 1 | -50.0% |", self.markdown(*args))
        self.assertEqual(audit.main(["--root", str(self.root), "--compare", "2026-12-03:2026-12-01"]), 2)
        self.assertEqual(audit.main(["--root", str(self.root), "--compare", "2026-12-03"]), 2)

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

    def test_old_files_skipped_and_parallel_read_matches(self):
        for i in range(4):
            Log(session=f"s{i}").request(i, w1h=10_000 * (i + 1)).write(self.root)
        old = Log(session="old").request(5, w1h=10_000).write(self.root)
        since = audit.day_start("2026-12-01")
        for path in self.root.rglob("*.jsonl"):
            os.utime(path, (since + 86_400,) * 2)
        os.utime(old, (since - 60,) * 2)
        one = audit.load_threads(self.root, since, None, workers=1)
        with unittest.mock.patch.object(audit, "PARALLEL_MIN_BYTES", 0):
            many = audit.load_threads(self.root, since, None, workers=2)
        self.assertEqual([t.session for t in one], ["s0", "s1", "s2", "s3"])
        self.assertEqual(one, many)

    def lists(self, log, minute=0):
        """The lists Claude Code adds to every context: connector tool names, instructions and skills."""
        for att in ({"type": "deferred_tools_delta", "addedLines": ["mcp__used__look", "mcp__idle__" + "a" * 2_889]},
                    {"type": "mcp_instructions_delta", "addedNames": ["id:le"], "addedBlocks": ["x"]},
                    {"type": "mcp_instructions_delta", "addedNames": ["0a1b2c3d-1111"],
                     "addedBlocks": ['This connector is named "Music".' + SECRET + "y" * 3_955]},
                    {"type": "skill_listing", "content": f"- pack:short: {SECRET} " + "d" * 400 + "\n- never: " + "e" * 391 + "\n- typed: f\n"}):
            log.add(type="attachment", timestamp=ts(minute), attachment=att)
        return log

    def test_loaded_items_never_used(self):
        log = self.lists(Log())
        log.user_text("<command-name>/typed</command-name>", 0, turnOrigin="human")
        log.request(1, w1h=50_000, tools=[("mcp__used__look", {}), ("Skill", {"skill": "short"})])
        log.request(2, read=50_000, w1h=1_000).compact(3)
        self.lists(log, 3).request(4, w1h=60_000).write(self.root)
        report = self.report()
        rows = {x["item"]: x for x in report["ALL"]["loaded_items"]}
        self.assertEqual(rows["idle"]["tokens_mean"], 1_000)  # 2,900 characters of names, listed twice but counted once
        self.assertEqual({k: rows[k]["calls"] for k in ("used", "idle", "Music", "skill: pack:short", "skill: never", "skill: typed")},
                         {"used": 1, "idle": 0, "Music": 0, "skill: pack:short": 1, "skill: never": 0, "skill: typed": 1})
        # Written at the start and again after the compaction, read by the one request between.
        inp, _, read = audit.PRICES["claude-opus-5-5"]
        price = (2 * inp + read + 2 * inp) / 1e6
        self.assertAlmostEqual(rows["idle"]["share_of_cost"], 1_000 * price / report["ALL"]["cost_usd"], places=2)
        text = audit.markdown(report)
        self.assertRegex(text, r"never called in the period .*idle 1,000")
        self.assertIn("never used in the period: 1, together 100 tokens", text)
        self.assertNotIn(SECRET, text + json.dumps(report))
        self.assertNotIn("Music", json.dumps(audit.redact(report)))

    def test_items_no_longer_loaded_are_not_reported(self):
        self.lists(Log(session="old")).request(0, w1h=50_000).write(self.root)
        for i in range(audit.NEWEST_SESSIONS):
            log = Log(session=f"new{i}")
            log.add(type="attachment", timestamp=ts(10), attachment={"type": "deferred_tools_delta", "addedLines": ["mcp__used__look"]})
            log.request(10 + i, w1h=50_000).write(self.root)
        report = self.report()
        self.assertFalse({x["item"]: x for x in report["ALL"]["loaded_items"]}["idle"]["still_loaded"])
        self.assertNotIn("never called", audit.markdown(report))

    def test_items_loaded_on_demand_are_not_reported(self):
        for i in range(audit.NEWEST_SESSIONS):
            log = Log(session=f"s{i}")
            tools = [{"name": "Always", "d": "x" * 3_000}]
            log.add(type="api-request-shape", timestamp=ts(i), shape={"tools": tools}).request(i, w1h=50_000)
            tools.append({"name": "OnDemand", "d": "x" * 3_000})
            log.add(type="api-request-shape", timestamp=ts(i), shape={"tools": tools}).request(i, read=50_000).write(self.root)
        text = audit.markdown(self.report())
        self.assertRegex(text, r"never called in the period .*tool: Always")
        self.assertNotIn("OnDemand", text.split("never called")[1].splitlines()[0])

    def test_quiet_scheduled_turns(self):
        log = Log()
        for i, tool in enumerate([("Bash", {"command": "git status; ls 2>/dev/null; echo a => b"}), ("Bash", {"command": "git commit -m x"}),
                                  ("Edit", {"file_path": "a.py"}), ("Read", {"file_path": "a.py"})]):
            log.user_text("go", i, turnOrigin="scheduled").request(i, w1h=10_000, tools=[tool])
        log.user_text("go", 5, turnOrigin="human").request(5, w1h=10_000).write(self.root)
        quiet = self.report()["ALL"]["quiet_scheduled_turns"]
        # Only the commit and the edit act; "2>/dev/null" and "=>" are not redirects into a file.
        self.assertEqual((quiet["turns"], quiet["quiet"]), (4, 2))
        self.assertAlmostEqual(quiet["quiet_share_of_cost"], 0.4, places=2)

    def test_acting_commands(self):
        for command in ("git -C repo commit -m x", "sed -i s/a/b/ f", "gh pr create", "echo a > b.txt", "cat > $T/x <<'E'", "Set-Content a b",
                        "python - <<'E'\nopen(p).write(s)\nE", "rm -rf x"):
            self.assertTrue(audit.acts("Bash", {"command": command}), command)
        for command in ("git log --oneline", "ls 2>/dev/null", "python x.py 2>&1 | tail -3", "grep -n commit a.md", "gh run list", "cat a >/dev/null"):
            self.assertFalse(audit.acts("Bash", {"command": command}), command)

    def test_read_again_after_compaction(self):
        sh, line, other = [("Bash", {"command": "cat a"})], "a" * 4_000, "b" * 40
        log = Log().request(0, w1h=50_000, tools=sh).result(0, 0, 0, text=f"{line}\n}}")
        log.request(1, read=50_000, tools=sh).result(1, 0, 0, text=line)  # same context: not counted
        log.request(2, read=50_000, w1h=100)
        log.compact(3).request(4, w1h=30_000, tools=sh)
        log.result(4, 0, 0, text=f"src/a.py:12:{line}\n{other}\n}}")  # one line again, with grep's prefix
        log.request(5, read=30_000, tools=sh).result(5, 0, 0, text=line)  # already back in context
        log.request(6, read=30_000)
        log.write(self.root)
        r = self.report()["ALL"]["reread_after_compaction"]
        self.assertEqual(r["tokens"], (12 + 4_000) // 4)
        self.assertAlmostEqual(r["share_of_output"], 4_012 / (4_001 + 4_000 + 4_053 + 4_000), places=3)
        self.assertGreater(r["share_of_cost"], 0)

    def test_after_compaction(self):
        Log().request(0, w1h=50_000).compact(1).request(2, read=20_000, w1h=30_000).write(self.root)
        after = self.report()["ALL"]["after_compaction"]
        self.assertEqual((after["count"], after["prompt_median"], after["written_median"]), (1, 50_002, 30_000))
        self.assertAlmostEqual(after["write_share_of_cost"], 30 / 80, places=1)

    def test_skills_added_back_after_compaction(self):
        kept = {"type": "invoked_skills", "skills": [{"name": "big-guide", "path": SECRET, "content": "x" * 40_000}]}
        log = Log().request(0, w1h=50_000).compact(1).add(type="attachment", timestamp=ts(1), attachment=kept)
        log.request(2, w1h=60_000).request(3, read=60_000).request(4, read=60_000)
        log.compact(5).request(6, w1h=50_000).write(self.root)  # not added back the second time
        report = self.report()
        a = report["ALL"]
        row = a["kept_skills"]["skills"][0]
        self.assertEqual((row["skill"], row["times"], row["tokens_mean"]), ("big-guide", 1, 10_000))
        # Written once ($8/M) and read by the two later requests ($0.20/M), not by the one after the next compaction.
        self.assertAlmostEqual(row["share_of_cost"], 10_000 * (8 + 2 * 0.2) / 1e6 / a["cost_usd"], places=3)
        self.assertIn("big-guide 1, 10,000", audit.markdown(report))
        self.assertNotIn(SECRET, json.dumps(report))
        self.assertNotIn("big-guide", json.dumps(audit.redact(report)))

    def test_costliest_files(self):
        log = Log().request(0, w1h=50_000, tools=[("Read", {"file_path": "C:\\work\\big.py"}),
                                                 ("Bash", {"command": "sed -n 1,9p src/big.py docs/a.md"}),
                                                 ("Bash", {"command": f"git log {SECRET}.py"})])
        log.result(0, 0, 8_000).result(0, 1, 8_000).result(0, 2, 8_000).request(1, read=50_000, w1h=6_000).write(self.root)
        self.assertNotIn("costliest_files", self.report()["ALL"])
        report = self.report("--files", "1")
        rows = report["ALL"]["costliest_files"]
        self.assertEqual([(x["file"], x["reads"], x["tokens_per_read"]) for x in rows], [("big.py", 2, 1_500), ("all 2 files", 3, 1_333)])
        self.assertIn("| big.py | 2 |", audit.markdown(report))
        self.assertNotIn("big.py", json.dumps(audit.redact(report)))
        self.assertNotIn(SECRET, json.dumps(report))

    def test_output_is_utf8_when_piped(self):
        Log().request(0, w1h=20_000).write(self.root)
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONUTF8", "PYTHONIOENCODING")}
        out = subprocess.run([sys.executable, audit.__file__, "--root", str(self.root), "--compare", "2025-01-01:2025-01-02"],
                             capture_output=True, env=env, timeout=60)
        self.assertEqual(out.returncode, 0)
        out.stdout.decode("utf-8")

    def test_bad_arguments(self):
        self.assertEqual(audit.main(["--root", str(self.root / "missing")]), 2)
        self.assertEqual(audit.main(["--root", str(self.root), "--since", "12/01/2026"]), 2)


if __name__ == "__main__":
    unittest.main()
