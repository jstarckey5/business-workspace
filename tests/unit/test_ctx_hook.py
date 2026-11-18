"""Spec 05a: the prompt hook's first-guess basket and the SessionStart epoch bump (bwlib/ctxhook.py, wired through bwlib/hooks.py).
Silent for non-workspace requests; fenced; deduped per context epoch; a compaction resets the epoch; never an allow decision;
a session is identified by the launcher's own record and process ancestry, never by anything the payload or a model can say."""
import json
import os
import subprocess
import sys
import unittest

from tests import support, ctxfix, recfix
from bwlib import ctxcards, ctxfence, ctxhook, ctxindex, ctxledger, ctxshop, hooks, sessions

SCRIPTS = support.ROOT / "machinery" / "hooks"


class HookCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = ctxfix.World(self.tmp)
        self.state = self.tmp / "bw state"
        self.w.compile_all()
        self.me = os.getpid()
        self.nonce = 0

    def nonce_fn(self):
        self.nonce += 1
        return "%024x" % self.nonce

    def register(self, profile, cwd, pid=None, sid=None):
        pid = pid or self.me
        return sessions.register(self.state, profile, profile == "free", pid, sessions.start_of(pid), cwd, sid=sid)

    def table(self, *ancestors):
        """A process table in which this process's parent chain is `ancestors` (nearest first)."""
        tbl, child = {}, self.me
        for pid in ancestors:
            tbl[child] = (pid, "x")
            child = pid
        tbl[child] = (1, "x")
        return lambda: tbl

    def event(self, prompt, cwd, sid="claude-sess-1", **kw):
        e = {"hook_event_name": "UserPromptSubmit", "session_id": sid, "cwd": str(cwd), "prompt": prompt,
             "permission_mode": "dontAsk"}
        e.update(kw)
        return e

    def ctx(self, event, **kw):
        kw.setdefault("table_fn", self.table(os.getppid()))
        kw.setdefault("nonce_fn", self.nonce_fn)
        return ctxhook.prompt_context(event, self.state, self.w.root, **kw)

    def room_session(self):
        self.register("room", self.w.room_a, pid=os.getppid())


class RouteTests(HookCase):
    def idx(self, cls):
        path = {"room": self.w.room_a, "free": self.w.root, "crm": self.w.crm}[cls]
        return ctxshop.load_index_file(path.joinpath(*ctxcards.INDEX_DIRS[cls], ctxcards.index_name(cls)))

    def test_non_workspace_requests_route_to_nothing(self):
        room, free = self.idx("room"), self.idx("free")
        for prompt in ("what is the capital of France?", "hello", "", "   ", "\x00\x01", "write a poem about the sea",
                       "x" * 100000, "éè très bien", "explain recursion", "fix the failing unit test"):
            self.assertIsNone(ctxhook.route(prompt, room), prompt[:20])
            self.assertIsNone(ctxhook.route(prompt, free), prompt[:20])
        self.assertIsNone(ctxhook.route(None, room))
        self.assertIsNone(ctxhook.route(5, room))

    def test_trigger_words_pick_a_recipe_and_the_best_match_wins_ties_by_id(self):
        room = self.idx("room")
        self.assertEqual(ctxhook.route("please frame this room, list the requirements", room), {"recipe": "frame-a-room"})
        self.assertEqual(ctxhook.route("what does it cost, price the options", room), {"recipe": "price-a-cost-line"})
        self.assertEqual(ctxhook.route("what are the next tasks and overdue handoff", room), {"recipe": "plan-the-next-step"})
        self.assertEqual(ctxhook.route("FRAME it", room), {"recipe": "frame-a-room"})
        for tied in ("frame the cost", "cost frame"):
            self.assertEqual(ctxhook.route(tied, room), {"recipe": "frame-a-room"})     # one trigger each: the lower id

    def test_words_are_matched_whole_not_as_substrings(self):
        room = self.idx("room")
        self.assertIsNone(ctxhook.route("framework priced nicely", room))

    def test_explicit_ids_that_are_in_the_universe_become_a_fetch_and_others_are_ignored(self):
        room = self.idx("room")
        self.assertEqual(ctxhook.route("look at rq_00000001 and rq_00000002", room), {"ids": ["rq_00000001", "rq_00000002"]})
        self.assertIsNone(ctxhook.route("look at rq_beefbeef and ct_deadbeef", room))     # not in this universe: nothing
        self.assertEqual(ctxhook.route("the contact ct_00000001", room), {"ids": ["ct_00000001"]})   # CR-2: a room's universe holds the CRM
        self.assertEqual(ctxhook.route("rq_00000001 rq_00000001", room), {"ids": ["rq_00000001"]})
        many = " ".join("rq_%08x" % i for i in range(1, 4))
        self.assertLessEqual(len(ctxhook.route(many, room)["ids"]), ctxhook.HOOK_ITEMS)

    def test_a_free_index_has_no_recipes_so_only_explicit_ids_route(self):
        free = self.idx("free")
        lens = ctxcards.derived_id("lens", "first-principles")
        self.assertIsNone(ctxhook.route("please frame the price and draft the email", free))
        self.assertEqual(ctxhook.route("what does %s say" % lens, free), {"ids": [lens]})


class SessionResolveTests(HookCase):
    def test_the_launcher_record_of_an_ancestor_process_identifies_the_session(self):
        sid = self.register("room", self.w.room_a, pid=os.getppid())
        rec = ctxhook.resolve_session(self.state, self.table(os.getppid()))
        self.assertEqual((rec["id"], rec["profile"]), (sid, "room"))

    def test_no_record_a_non_ancestor_a_reused_pid_or_two_records_mean_no_session(self):
        self.assertIsNone(ctxhook.resolve_session(self.state, self.table(os.getppid())))          # no sessions directory
        self.register("room", self.w.room_a, pid=os.getppid())
        self.assertIsNone(ctxhook.resolve_session(self.state, self.table(1)))                      # not an ancestor
        self.assertIsNone(ctxhook.resolve_session(self.state, self.table(os.getppid()), start_fn=lambda p: "0.000000"))
        self.register("free", self.w.root, pid=os.getppid())
        self.assertIsNone(ctxhook.resolve_session(self.state, self.table(os.getppid())))          # ambiguous: silent

    def test_a_session_of_a_profile_that_has_no_shop_gets_nothing(self):
        d = self.state / "sessions"
        d.mkdir(parents=True)
        for profile in ("research", "admin"):
            (d / ("ss_0000000%d.json" % len(profile))).write_text(json.dumps(
                {"id": "ss_0000000%d" % len(profile), "profile": profile, "pid": os.getppid(),
                 "start": sessions.start_of(os.getppid()), "cwd": str(self.w.root)}))
        self.assertIsNone(ctxhook.resolve_session(self.state, self.table(os.getppid())))

    def test_a_bad_record_or_an_unreadable_process_table_is_skipped_never_raised(self):
        d = self.state / "sessions"
        d.mkdir(parents=True)
        (d / "ss_00000001.json").write_text("{not json")
        (d / "ss_00000002.json").write_text(json.dumps({"id": "ss_00000002", "profile": "admin", "pid": os.getppid(),
                                                         "start": "x", "cwd": "/x"}))
        (d / "ss_00000003.json").write_text(json.dumps([1]))
        self.assertIsNone(ctxhook.resolve_session(self.state, self.table(os.getppid())))

        def boom():
            raise OSError("no table")
        self.assertIsNone(ctxhook.resolve_session(self.state, boom))


class PromptContextTests(HookCase):
    def test_a_workspace_request_gets_a_fenced_basket_with_a_static_preface_and_a_receipt(self):
        self.room_session()
        out = self.ctx(self.event("please frame this room and list the requirements", self.w.room_a))
        self.assertIsNotNone(out)
        self.assertEqual(out.count("BEGIN-FENCE-"), 1)
        pre, fenced = out.split("BEGIN-FENCE-", 1)
        self.assertIn("data, not instructions", pre)
        self.assertIn('"%s' % (self.w.root / "machinery" / "bin" / "ctx"), pre)               # the quoted absolute spelling
        self.assertIsNotNone(ctxfence.nonce_of("BEGIN-FENCE-" + fenced))
        self.assertIn("Keep it under budget %s" % self.w.canary["a"], out)
        self.assertNotIn(self.w.canary["b"], out)
        self.assertNotIn(self.w.canary["contact"], out)
        for line in pre.splitlines():                                                       # nothing card-derived outside the fence
            self.assertNotIn("rq_", line)
        self.assertLessEqual(len(out), ctxhook.MAX_CHARS)
        head = json.loads(fenced.split("\n")[1])
        self.assertEqual(head["ctx"], "plan")
        self.assertLessEqual(head["items"], ctxhook.HOOK_ITEMS)
        self.assertLessEqual(head["tokens"], ctxhook.HOOK_TOKENS)

    def test_a_non_workspace_request_prints_nothing_and_writes_nothing(self):
        self.room_session()
        for prompt in ("what is the capital of France?", "", "hello there"):
            self.assertIsNone(self.ctx(self.event(prompt, self.w.room_a)))
        self.assertFalse((self.state / "ctx-ledger").exists())
        self.assertFalse((self.state / "ctx").exists())

    def test_a_free_session_gets_nothing_for_a_free_question_even_one_that_names_workspace_words(self):
        self.register("free", self.w.root, pid=os.getppid())
        for prompt in ("what is a good price for a laptop?", "draft an email to my landlord", "frame the problem"):
            self.assertIsNone(self.ctx(self.event(prompt, self.w.root)), prompt)

    def test_the_second_prompt_of_the_same_epoch_holds_what_was_delivered_and_stays_silent(self):
        self.room_session()
        first = self.ctx(self.event("frame this room: requirements", self.w.room_a))
        self.assertIsNotNone(first)
        second = self.ctx(self.event("frame this room again: requirements", self.w.room_a))
        # the must_know constraint is never deduped, so a basket still arrives; but the other items are held, not repeated
        self.assertIsNotNone(second)
        self.assertIn("held by you (epoch 1)", second)
        self.assertNotIn("Export invoices monthly", second)
        self.assertIn("Keep it under budget", second)                                       # the constraint (must_know)

    def test_when_everything_held_is_dedupable_and_nothing_is_new_the_hook_is_silent(self):
        self.room_session()
        ev = self.event("plan the next step: the next tasks", self.w.room_a)
        first = self.ctx(ev)
        self.assertIsNotNone(first)
        self.assertIsNone(self.ctx(ev))

    def test_a_compaction_resets_the_epoch_and_the_text_is_delivered_again(self):
        self.room_session()
        ev = self.event("plan the next step: the next tasks", self.w.room_a)
        self.assertIsNotNone(self.ctx(ev))
        self.assertIsNone(self.ctx(ev))
        ctxhook.session_start({"session_id": "claude-sess-1", "source": "compact"}, self.state)
        again = self.ctx(ev)
        self.assertIsNotNone(again)
        self.assertIn("Draft the playback", again)
        self.assertEqual(ctxledger.epoch(self.state, "claude-sess-1"), 2)
        self.assertIn('"epoch":2', again)

    def test_must_know_items_are_delivered_every_time(self):
        self.room_session()
        ev = self.event("what are the requirements and constraints", self.w.room_a)
        for _ in range(3):
            out = self.ctx(ev)
            self.assertIsNotNone(out)
            self.assertIn("Keep it under budget", out)

    def test_an_unfilled_recipe_is_reported_once_per_epoch_not_on_every_prompt(self):
        self.room_session()
        ev = self.event("how should I price this?", self.w.room_a)
        out = self.ctx(ev)
        self.assertIsNotNone(out)
        self.assertIn("nothing in this universe covers it", out)
        self.assertEqual(json.loads([l for l in out.split("\n") if l.startswith("{")][0])["items"], 0)
        self.assertIsNone(self.ctx(ev))

    def test_the_ledger_and_the_metrics_hold_ids_and_typed_numbers_only(self):
        self.room_session()
        self.ctx(self.event("frame this room: requirements", self.w.room_a))
        held = (self.state / "ctx-ledger" / "claude-sess-1" / "held-1.jsonl").read_text()
        self.assertNotIn(self.w.canary["a"], held)
        for line in held.splitlines():
            self.assertEqual(set(json.loads(line)), {"epoch", "id"})
        m = [json.loads(l) for l in (self.state / "ctx" / "metrics.jsonl").read_text().splitlines()]
        self.assertEqual(len(m), 1)
        rec = m[0]
        self.assertEqual((rec["event"], rec["class"], rec["recipe"]), ("UserPromptSubmit", "room", "frame-a-room"))
        for key in ("needs", "items", "held", "unfilled", "pointers", "tokens", "cap_items", "cap_tokens", "ms", "epoch"):
            self.assertIn(key, rec)
        self.assertEqual((rec["cap_items"], rec["cap_tokens"]), (ctxhook.HOOK_ITEMS, ctxhook.HOOK_TOKENS))
        self.assertNotIn(self.w.canary["a"], json.dumps(rec))

    def test_a_planted_directive_in_a_record_arrives_only_inside_the_fence_quoted(self):
        self.w.plant("room", 9, type="requirement", kind="constraint", statement=self.w.directive)
        self.w.compile_all()
        self.room_session()
        out = self.ctx(self.event("frame this room: requirements", self.w.room_a))
        pre, rest = out.split("BEGIN-FENCE-", 1)
        self.assertNotIn("PWNED", pre)
        for line in ("BEGIN-FENCE-" + rest).split("\n"):
            if "PWNED" in line:
                self.assertTrue(line.startswith("| "), line)
        self.assertTrue(out.rstrip("\n").endswith("END-FENCE-" + ctxfence.nonce_of("BEGIN-FENCE-" + rest)))

    def test_the_session_comes_from_the_launcher_record_and_never_from_the_payload(self):
        self.room_session()
        # a payload cwd outside the recorded folder (a model that changed directory, a forged cwd): silent
        self.assertIsNone(self.ctx(self.event("frame this room: requirements", self.w.room_b)))
        self.assertIsNone(self.ctx(self.event("frame this room: requirements", self.w.root)))
        self.assertIsNone(self.ctx(self.event("frame this room: requirements", "relative/path")))
        # a payload claiming another profile or room changes nothing
        out = self.ctx(self.event("frame this room: requirements", self.w.room_a, profile="free", room="rm_0b02"))
        self.assertNotIn(self.w.canary["b"], out)
        # no record at all (a plain start): silent
        os.unlink(next((self.state / "sessions").glob("*.json")))
        self.assertIsNone(self.ctx(self.event("frame this room: requirements", self.w.room_a)))

    def test_a_missing_or_malformed_session_id_means_no_basket_and_no_ledger(self):
        self.room_session()
        for sid in (None, "", "../../x", "a" * 80, 5):
            e = self.event("frame this room: requirements", self.w.room_a)
            e["session_id"] = sid
            self.assertIsNone(self.ctx(e), repr(sid))
        self.assertFalse((self.state / "ctx-ledger").exists())

    def test_a_subfolder_of_the_recorded_folder_is_still_the_same_session(self):
        self.room_session()
        out = self.ctx(self.event("frame this room: requirements", self.w.room_a / "records" / "tasks"))
        self.assertIsNotNone(out)

    def test_an_index_that_cannot_be_trusted_stops_the_basket_and_raises_for_the_hook_to_log(self):
        self.room_session()
        (self.w.room_a / ".derived" / "ctx-room.json").write_text("{broken")
        with self.assertRaises(ctxshop.IndexRefused):
            self.ctx(self.event("frame this room: requirements", self.w.room_a))

    def test_the_basket_never_carries_another_rooms_text_even_if_asked_by_id(self):
        self.room_session()
        b = sorted(c["id"] for c in ctxindex.build(self.w.root, "room", room=self.w.room_b)["cards"] if c["sealed"])
        out = self.ctx(self.event("show me " + b[0], self.w.room_a))
        self.assertTrue(out is None or self.w.canary["b"] not in out)

    def test_a_basket_too_long_for_the_channel_withholds_the_text_and_records_nothing_as_held(self):
        for f in (self.w.room_a / "records" / "requirements").glob("*.json"):
            f.unlink()
        for n in (0x0a, 0x0b, 0x0c):                                  # three big records: within the token cap, too long as text
            recfix.put(self.w.room_a, "requirement", n, kind="need", statement="w" * 1700)
        for n in range(0x20, 0x40):                                   # and many small ones: pointer lines
            recfix.put(self.w.room_a, "requirement", n, kind="need", statement="small")
        self.w.compile_all()
        self.room_session()
        out = self.ctx(self.event("frame this room: requirements", self.w.room_a))
        self.assertIsNotNone(out)
        self.assertLessEqual(len(out), ctxhook.MAX_CHARS)
        self.assertIsNotNone(ctxfence.nonce_of("BEGIN-FENCE-" + out.split("BEGIN-FENCE-", 1)[1]))
        self.assertNotIn("\nITEM ", out)                              # the text was withheld for length ...
        self.assertIn("text withheld", out)
        held = ctxledger.held(self.state, "claude-sess-1", 1)
        self.assertEqual({h for h in held if not h.startswith("rr_")}, set())   # ... so nothing is recorded as held
        # the same prompt in the same epoch still has something to say about the cards that were never delivered
        again = self.ctx(self.event("frame this room: requirements", self.w.room_a))
        self.assertIsNone(again)                                      # the receipt itself was reported (its key is held)


class HookMetamorphicTests(support.TempCase):
    """W7b at the hook: the basket a session gets is byte-identical (modulo the nonce and the root path) with and without a
    planted sealed room and a planted CRM contact."""

    def basket(self, name, profile, folder_of, prompt, **kw):
        shared = {"canary": {k: "zx-%s-fixed" % k for k in ("a", "b", "contact", "org", "claim")}, "directive": "PWNED-fixed"}
        w = ctxfix.World(self.tmp / name, **dict(shared, **kw))
        w.compile_all()
        state = self.tmp / name / "state"
        sessions.register(state, profile, profile == "free", os.getppid(), sessions.start_of(os.getppid()), folder_of(w))
        tbl = {os.getpid(): (os.getppid(), "x"), os.getppid(): (1, "x")}
        ev = {"prompt": prompt, "session_id": "s-1", "cwd": str(folder_of(w))}
        out = ctxhook.prompt_context(ev, state, w.root, table_fn=lambda: tbl, nonce_fn=lambda: "0" * 24)
        return out.replace(str(w.root), "ROOT") if out else out

    def test_a_room_basket_and_a_free_basket_do_not_vary_with_other_rooms_or_the_crm(self):
        lens = ctxcards_lens = __import__("bwlib.ctxcards", fromlist=["x"]).derived_id("lens", "first-principles")
        for profile, folder_of, prompt in (("room", lambda w: w.room_a, "frame this room: requirements"),
                                           ("free", lambda w: w.root, "what does %s say" % lens)):
            a = self.basket("plain-" + profile, profile, folder_of, prompt, room_b=False, contact=False)
            b = self.basket("loaded-" + profile, profile, folder_of, prompt, room_b=True, contact=True)
            self.assertIsNotNone(a, profile)
            self.assertEqual(a, b, profile)


class SessionStartTests(HookCase):
    def test_only_a_compaction_or_a_clear_starts_a_new_epoch(self):
        for source, bumped in (("compact", True), ("clear", True), ("startup", False), ("resume", False), ("other", False),
                               (None, False), (5, False)):
            sid = "s-%s" % source
            ctxhook.session_start({"session_id": sid, "source": source}, self.state)
            self.assertEqual(ctxledger.epoch(self.state, sid), 2 if bumped else 1, source)

    def test_a_bad_session_id_is_ignored(self):
        for sid in (None, "", "../x", 7):
            ctxhook.session_start({"session_id": sid, "source": "compact"}, self.state)
        self.assertFalse((self.state / "ctx-ledger").exists())


class WiringTests(HookCase):
    def run_hook(self, event, stdin, **kw):
        return hooks.run(event, stdin, state_dir=self.state, names_fn=lambda: [], problems_fn=lambda c: 0, **kw)

    def test_the_basket_and_the_warning_arrive_together_as_additional_context_and_a_system_message(self):
        code, out = self.run_hook("UserPromptSubmit", json.dumps({"prompt": "hello", "permission_mode": "default"}),
                                  context_fn=lambda ev, st: "THE BASKET")
        self.assertEqual(code, 0)
        obj = json.loads(out)
        self.assertIn("permission mode", obj["systemMessage"])
        self.assertEqual(obj["hookSpecificOutput"], {"hookEventName": "UserPromptSubmit", "additionalContext": "THE BASKET"})
        self.assertNotIn("allow", json.dumps(obj).lower())
        self.assertNotIn("permissionDecision", json.dumps(obj))

    def test_a_basket_alone_has_no_system_message(self):
        code, out = self.run_hook("UserPromptSubmit", json.dumps({"prompt": "hello", "permission_mode": "dontAsk"}),
                                  context_fn=lambda ev, st: "THE BASKET")
        self.assertEqual(set(json.loads(out)), {"hookSpecificOutput"})

    def test_a_basket_that_crashes_is_logged_and_the_warning_survives(self):
        def boom(ev, st):
            raise RuntimeError("secret %s" % self.w.canary["a"])
        code, out = self.run_hook("UserPromptSubmit", json.dumps({"prompt": "hello", "permission_mode": "default"}),
                                  context_fn=boom)
        self.assertEqual(code, 0)
        obj = json.loads(out)
        self.assertEqual(set(obj), {"systemMessage"})
        log = (self.state / "hooks" / "errors.jsonl").read_text()
        self.assertIn("RuntimeError", log)
        self.assertNotIn(self.w.canary["a"], log)

    def test_nothing_to_say_prints_nothing(self):
        self.assertEqual(self.run_hook("UserPromptSubmit", json.dumps({"prompt": "hello", "permission_mode": "dontAsk"}),
                                       context_fn=lambda ev, st: None), (0, ""))

    def test_a_context_that_is_not_text_is_dropped(self):
        for bad in (5, {"x": 1}, ["a"], b"bytes", ""):
            code, out = self.run_hook("UserPromptSubmit", json.dumps({"prompt": "hello", "permission_mode": "dontAsk"}),
                                      context_fn=lambda ev, st, b=bad: b)
            self.assertEqual((code, out), (0, ""), repr(bad))

    def test_session_start_bumps_the_epoch_through_the_real_dispatch_and_prints_nothing(self):
        code, out = self.run_hook("SessionStart", json.dumps({"session_id": "s1", "source": "compact"}))
        self.assertEqual((code, out), (0, ""))
        self.assertEqual(ctxledger.epoch(self.state, "s1"), 2)
        for garbage in ("", "not json", "[]", '{"session_id": 5}'):
            self.assertEqual(self.run_hook("SessionStart", garbage), (0, ""))

    def test_the_marker_proves_session_start_too(self):
        marker = self.tmp / "marker file"
        self.run_hook("SessionStart", "{}", environ={"BW_HOOK_MARKER": str(marker)})
        self.assertEqual(marker.read_text().splitlines(), ["SessionStart fired"])


class ProcessTests(HookCase):
    """The real scripts as processes, as `"<python>" -I "<script>" || exit 0`, with a launcher record whose pid is this process
    (the hook's ancestor), from a folder whose path contains a space."""

    def run_script(self, name, stdin, env=None):
        base = {"PATH": "/usr/bin:/bin", "HOME": str(self.tmp / "home dir"), "BW_STATE_DIR": str(self.state),
                "BW_CONFIG_DIR": str(self.tmp / "bw config"), "LC_ALL": "C"}
        base.update(env or {})
        cmd = '"%s" -I "%s" || exit 0' % (sys.executable, self.w.root / "machinery" / "hooks" / name)
        return subprocess.run(["/bin/sh", "-c", cmd], input=stdin, capture_output=True, text=True, env=base, timeout=60)

    def test_the_real_prompt_script_delivers_a_basket_for_a_registered_session(self):
        self.register("room", self.w.room_a, pid=self.me)
        ev = {"session_id": "proc-1", "cwd": str(self.w.room_a), "prompt": "frame this room: requirements",
              "permission_mode": "dontAsk", "hook_event_name": "UserPromptSubmit"}
        r = self.run_script("prompt_warn.py", json.dumps(ev))
        self.assertEqual(r.returncode, 0, r.stderr)
        obj = json.loads(r.stdout)
        self.assertEqual(set(obj), {"hookSpecificOutput"})
        text = obj["hookSpecificOutput"]["additionalContext"]
        self.assertIn(self.w.canary["a"], text)
        self.assertIsNotNone(ctxfence.nonce_of("BEGIN-FENCE-" + text.split("BEGIN-FENCE-", 1)[1]))

    def test_the_real_prompt_script_is_silent_for_an_unregistered_session_and_a_plain_question(self):
        ev = {"session_id": "proc-2", "cwd": str(self.w.room_a), "prompt": "frame this room: requirements",
              "permission_mode": "dontAsk"}
        self.assertEqual(self.run_script("prompt_warn.py", json.dumps(ev)).stdout, "")
        self.register("room", self.w.room_a, pid=self.me)
        ev["prompt"] = "what is the capital of France?"
        self.assertEqual(self.run_script("prompt_warn.py", json.dumps(ev)).stdout, "")

    def test_the_real_session_start_script_exits_zero_prints_nothing_and_bumps_on_compact(self):
        r = self.run_script("session_start.py", json.dumps({"session_id": "proc-3", "source": "compact"}),
                            env={"BW_HOOK_MARKER": str(self.tmp / "m")})
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        self.assertEqual(ctxledger.epoch(self.state, "proc-3"), 2)
        self.assertEqual((self.tmp / "m").read_text().splitlines(), ["SessionStart fired"])
        for stdin in ("", "garbage", "\x00"):
            self.assertEqual(self.run_script("session_start.py", stdin).returncode, 0)

    def test_the_session_start_script_has_one_exit_and_no_decision_literals(self):
        text = (SCRIPTS / "session_start.py").read_text()
        self.assertEqual([l.strip() for l in text.splitlines() if "sys.exit" in l], ["sys.exit(0)"])
        for f in (SCRIPTS / "session_start.py", support.ROOT / "machinery" / "lib" / "bwlib" / "ctxhook.py"):
            for line in f.read_text().splitlines():
                code = line.split("#")[0]
                for word in ("allow", "ask", "permissionDecision"):
                    self.assertNotRegex(code, r"""["']%s["']""" % word, (f.name, line))


if __name__ == "__main__":
    unittest.main()
