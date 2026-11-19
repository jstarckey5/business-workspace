"""Handoff "security only for client rooms", group C (items 7, 8, 9; D-E): context shopping works in EVERY tab, and covers the
open work, not only client rooms.
 - item 8: the `free` index holds the brain, the notes, the CRM cards and the outreach cards when those folders exist (a missing
   piece is skipped, never an error) and NEVER a room, the sealed repo's registry or its rates;
 - item 7: the prompt hook of a PLAIN tab (no launcher record) takes its universe from the working folder: the open (`free`)
   index everywhere outside the sealed repo, nothing inside it; the launcher's own hook is unchanged;
 - item 9: the everyday recipes validate, route and flag what is missing.
Synthetic data only."""
import json
import os
import unittest

from tests import support, ctxfix, recfix
from bwlib import ctxcards, ctxfence, ctxhook, ctxindex, ctxshop, hooks, sessions

EVERYDAY = ("research-a-competitor", "plan-the-week", "price-a-project", "write-marketing-content",
            "research-a-topic-on-the-web")


def free_index(w):
    return ctxshop.load_index_file(w.root / ".derived" / "ctx-free.json", expect_class="free", under=w.root)


class FreeIndexCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = ctxfix.World(self.tmp)

    def refresh(self):
        path = ctxindex.refresh(self.w.root, "free", self.w.root)
        return json.loads(path.read_text()), path.read_text()


class FreeIndexHoldsTheOpenWork(FreeIndexCase):
    def test_free_holds_the_brain_the_notes_the_crm_and_the_outreach_cards(self):
        idx, _text = self.refresh()
        types = {c["atomic"] for c in idx["cards"]}
        self.assertTrue({"lens", "memory-note", "map"} <= types, types)                       # the brain and the notes
        self.assertTrue({"contact", "organisation", "consent", "interaction", "next-action"} <= types, types)   # the CRM
        self.assertIn("claim", types)                                                          # outreach
        self.assertEqual((idx["class"], idx["universe"]), ("free", "workspace"))
        for c in idx["cards"]:
            self.assertIsNone(ctxcards.card_problem(c))
            self.assertIs(c["sealed"], False)

    def test_free_never_holds_a_room_the_registry_or_the_rates(self):
        reg = self.w.sealed / "registry"
        reg.mkdir()
        (reg / "clients.yaml").write_text("name: zx-registry-canary\n")
        (self.w.sealed / "rates.yaml").write_text("rate: zx-rates-canary\n")
        recfix.put(self.w.room_a, "requirement", 9, statement="zx-room-canary")
        idx, text = self.refresh()
        self.assertFalse([c for c in idx["cards"] if c["sealed"]])
        self.assertFalse([c for c in idx["cards"] if c["scope"] in (ctxfix.ROOM_A, ctxfix.ROOM_B)])
        self.assertFalse([c for c in idx["cards"] if c["piece"] == "pc_clients"])
        self.assertFalse([c for c in idx["cards"] if c["atomic"] in ("requirement", "task", "handoff", "finding", "frame")])
        for canary in ("zx-registry-canary", "zx-rates-canary", "zx-room-canary", self.w.canary["a"], self.w.canary["b"]):
            self.assertNotIn(canary, text)
        self.assertNotIn(ctxfix.ROOM_A, text)
        self.assertNotIn(ctxfix.ROOM_B, text)

    def test_free_is_byte_identical_with_and_without_a_planted_room(self):
        a = ctxfix.World(os.path.join(self.tmp, "a"), room_b=False)
        b = ctxfix.World(os.path.join(self.tmp, "b"), room_b=True)
        for w, other in ((a, b), (b, a)):
            w.canary, w.directive = other.canary, other.directive
        recfix.put(b.room_a, "requirement", 9, statement="planted")
        # same fixed names: compare only the shape that must not depend on rooms
        ia = json.loads(ctxindex.refresh(a.root, "free", a.root).read_text())
        ib = json.loads(ctxindex.refresh(b.root, "free", b.root).read_text())
        self.assertEqual([c["id"] for c in ia["cards"] if c["atomic"] in ("lens", "memory-note", "map")],
                         [c["id"] for c in ib["cards"] if c["atomic"] in ("lens", "memory-note", "map")])
        self.assertEqual(ia["recipes"], ib["recipes"])
        self.assertEqual(sorted(c["atomic"] for c in ia["cards"]), sorted(c["atomic"] for c in ib["cards"]))

    def test_a_missing_open_piece_is_skipped_without_error(self):
        import shutil
        shutil.rmtree(self.w.outreach)
        idx, _ = self.refresh()
        types = {c["atomic"] for c in idx["cards"]}
        self.assertNotIn("claim", types)
        self.assertIn("contact", types)
        shutil.rmtree(self.w.crm)
        idx, _ = self.refresh()
        self.assertEqual({c["piece"] for c in idx["cards"]}, {ctxcards.OPEN_PIECE})            # the brain alone

    def test_an_open_piece_folder_that_is_not_set_up_is_skipped_too(self):
        (self.w.crm / ".bw-container.json").unlink()
        idx, _ = self.refresh()
        self.assertNotIn("contact", {c["atomic"] for c in idx["cards"]})
        (self.w.outreach / ".bw-container.json").write_text("{not json")
        idx, _ = self.refresh()
        self.assertNotIn("claim", {c["atomic"] for c in idx["cards"]})
        self.assertIn("lens", {c["atomic"] for c in idx["cards"]})

    def test_a_symlinked_open_piece_is_skipped(self):
        import shutil
        moved = self.w.tmp / "elsewhere"
        shutil.move(str(self.w.crm), str(moved))
        self.w.crm.symlink_to(moved)
        idx, _ = self.refresh()
        self.assertNotIn("contact", {c["atomic"] for c in idx["cards"]})

    def test_the_sealed_piece_is_never_read_even_if_it_is_a_valid_open_looking_container(self):
        """A registry row with `seal: true` is never an open piece, whatever the folder holds."""
        recfix.container(self.w.sealed, "crm")
        idx, _ = self.refresh()
        self.assertFalse([c for c in idx["cards"] if c["piece"] == "pc_clients"])

    def test_build_takes_the_open_folders_and_refuses_one_of_the_wrong_kind(self):
        idx = ctxindex.build(self.w.root, "free", crm=self.w.crm, outreach=self.w.outreach)
        self.assertIn("contact", {c["atomic"] for c in idx["cards"]})
        self.assertEqual(ctxindex.serialize(ctxindex.build(self.w.root, "free")),
                         ctxindex.serialize(ctxindex.build(self.w.root, "free", crm=None, outreach=None)))
        with self.assertRaises(ctxindex.CompileError):
            ctxindex.build(self.w.root, "free", crm=self.w.outreach)
        with self.assertRaises(ctxindex.CompileError):
            ctxindex.build(self.w.root, "free", outreach=self.w.room_a)

    def test_the_index_is_deterministic_and_loads_through_the_strict_loader(self):
        a = self.refresh()[1]
        b = self.refresh()[1]
        self.assertEqual(a, b)
        free_index(self.w)

    def test_a_card_of_the_crm_is_deliverable_through_the_free_universe(self):
        """The reader resolves a CRM or outreach card's file under the open piece (the free class has bases now)."""
        self.refresh()
        r = self.w.ctx(["plan", "--need", "type=contact", "--need", "type=claim"], cwd=self.w.root)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(self.w.canary["contact"], r.stdout)
        self.assertIn(self.w.canary["claim"], r.stdout)
        self.assertNotIn(self.w.canary["a"], r.stdout)

    def test_a_room_index_is_unchanged_by_the_new_recipes_and_has_no_open_recipes(self):
        ctxindex.refresh(self.w.root, "room", self.w.room_a)
        idx = json.loads((self.w.room_a / ".derived" / "ctx-room.json").read_text())
        self.assertEqual({r["piece"] for r in idx["recipes"]}, {"pc_clients"})
        self.assertFalse(set(EVERYDAY) & {r["id"] for r in idx["recipes"]})


class FreeRecipes(FreeIndexCase):
    def test_free_holds_the_everyday_and_the_open_piece_recipes_and_no_room_recipe(self):
        idx, _ = self.refresh()
        ids = {r["id"] for r in idx["recipes"]}
        self.assertTrue(set(EVERYDAY) <= ids, ids)
        self.assertTrue({"draft-an-email", "follow-up-a-contact", "check-consent"} <= ids, ids)
        self.assertFalse(ids & {"frame-a-room", "plan-the-next-step", "price-a-cost-line"}, ids)

    def test_the_other_classes_keep_exactly_the_recipes_they_had(self):
        crm = ctxindex.recipes_for(self.w.root, "crm")
        self.assertEqual({r["piece"] for r in crm}, {"pc_business"})
        drafting = ctxindex.recipes_for(self.w.root, "drafting")
        self.assertEqual({r["piece"] for r in drafting}, {"pc_outreach"})


class RecipeTemplateTests(unittest.TestCase):
    def recipes(self):
        d = support.ROOT / "machinery" / "templates" / "recipes"
        return {p.stem: json.loads(p.read_text()) for p in sorted(d.glob("*.yaml"))}

    def test_there_are_six_old_recipes_and_five_everyday_ones(self):
        r = self.recipes()
        self.assertEqual(len(r), 11)
        self.assertTrue(set(EVERYDAY) <= set(r))

    def test_each_everyday_recipe_validates_and_states_what_to_flag_when_it_is_missing(self):
        for rid in EVERYDAY:
            rec = self.recipes()[rid]
            self.assertIsNone(ctxcards.recipe_problem(rec), rid)
            self.assertEqual(rec["id"], rid)
            self.assertEqual(rec["piece"], ctxcards.OPEN_PIECE, rid)
            self.assertGreaterEqual(len(rec["triggers"]), 3, rid)
            self.assertGreaterEqual(len(rec["needs"]), 3, rid)
            self.assertTrue(any(n["required"] for n in rec["needs"]), rid)
            for n in rec["needs"]:                    # a need names a type or a tag; its label says what to flag when missing
                self.assertTrue(n["type"] or n["tags"], rid)
                self.assertIn("flag", n["need"].lower(), "%s: %s" % (rid, n["need"]))

    def test_the_recipe_files_match_the_vendored_schema_shape(self):
        import schemacheck
        schema = json.loads((support.ROOT / "machinery" / "schemas" / "ctx-recipe.schema.json").read_text())
        for rid in EVERYDAY:
            self.assertEqual(schemacheck.validate(self.recipes()[rid], schema), [], rid)

    def test_trigger_words_are_distinct_enough_not_to_swallow_everyday_prompts(self):
        words = set()
        for rid in EVERYDAY:
            words |= set(self.recipes()[rid]["triggers"])
        for common in ("the", "and", "fix", "test", "code", "file", "explain", "hello", "poem", "recursion", "failing", "unit",
                       "plan", "next", "draft", "email", "contact", "cost", "rate", "price", "estimate", "schedule", "online"):
            self.assertNotIn(common, words, common)


class RoutingCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = ctxfix.World(self.tmp)
        ctxindex.refresh(self.w.root, "free", self.w.root)
        self.idx = free_index(self.w)

    def test_each_everyday_recipe_matches_its_own_prompts(self):
        cases = {
            "research-a-competitor": ("research a competitor for me", "who are our competitors", "competitive landscape please"),
            "plan-the-week": ("plan the week", "what are my priorities this week", "weekly agenda"),
            "price-a-project": ("pricing for this project", "what should the quote be", "write the proposal"),
            "write-marketing-content": ("write marketing copy for the launch", "write a newsletter", "campaign headline ideas"),
            "research-a-topic-on-the-web": ("research this topic on the web", "search the web for sources",
                                            "find sources about heat pumps"),
        }
        for rid, prompts in cases.items():
            for p in prompts:
                self.assertEqual(ctxhook.route(p, self.idx), {"recipe": rid}, "%s <- %s" % (rid, p))

    def test_everyday_non_workspace_prompts_still_route_to_nothing(self):
        for p in ("what is the capital of France?", "hello", "explain recursion", "fix the failing unit test",
                  "write a poem about the sea", "refactor this function", "why does the build fail"):
            self.assertIsNone(ctxhook.route(p, self.idx), p)

    def test_a_basket_for_each_recipe_flags_every_need_the_store_cannot_fill(self):
        """What to flag when missing: the receipt shows each unfilled need by its label."""
        for rid in EVERYDAY:
            need = ctxshop.recipe_needs(self.idx, rid)
            plan = ctxshop.plan(self.idx, need, ctxshop.Budget(items=6, tokens=1500))
            labels = {l["need"] for l in plan.lines if l["unfilled"]}
            for n in need:
                filled = any(c for c in self.idx.cards.values() if (n["type"] is None or c["atomic"] == n["type"])
                             and all(t in c["tags"] for t in n["tags"]))
                if not filled:
                    self.assertIn(n["need"], labels, "%s: %s" % (rid, n["need"]))


# ------------------------------------------------------------------------------------------------ the plain-tab hook

class PlainHookCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = ctxfix.World(self.tmp)
        self.state = self.tmp / "bw state"
        self.nonce = 0
        self.me = os.getpid()

    def nonce_fn(self):
        self.nonce += 1
        return "%024x" % self.nonce

    def table(self, *ancestors):
        tbl, child = {}, self.me
        for pid in ancestors:
            tbl[child] = (pid, "x")
            child = pid
        tbl[child] = (1, "x")
        return lambda: tbl

    def event(self, prompt, cwd, sid="plain-sess-1", **kw):
        e = {"hook_event_name": "UserPromptSubmit", "session_id": sid, "cwd": str(cwd), "prompt": prompt,
             "permission_mode": "default"}
        e.update(kw)
        return e

    def plain(self, prompt, cwd=None, **kw):
        ev = self.event(prompt, cwd if cwd is not None else self.w.root, **kw.pop("event", {}))
        kw.setdefault("table_fn", self.table(os.getppid()))
        kw.setdefault("nonce_fn", self.nonce_fn)
        return ctxhook.plain_context(ev, self.state, self.w.root, **kw)

    def register(self, profile, cwd, pid=None):
        pid = pid or os.getppid()
        return sessions.register(self.state, profile, profile == "free", pid, sessions.start_of(pid), cwd)


class PlainTabGetsShopping(PlainHookCase):
    def test_a_plain_tab_at_the_root_gets_a_fenced_basket_with_no_launcher_record_and_no_compiled_index(self):
        self.assertFalse(self.state.exists())                                     # nothing registered, nothing compiled
        self.assertFalse((self.w.root / ".derived").exists())
        out = self.plain("please plan the week and my priorities")
        self.assertIsNotNone(out)
        self.assertEqual(out.count("BEGIN-FENCE-"), 1)
        pre, fenced = out.split("BEGIN-FENCE-", 1)
        self.assertIn("data, not instructions", pre)
        self.assertIsNotNone(ctxfence.nonce_of("BEGIN-FENCE-" + fenced))
        self.assertIn("Next action", out)                                          # the CRM's next-action card is in the basket
        self.assertTrue((self.w.root / ".derived" / "ctx-free.json").is_file())    # the hook built the open index

    def test_an_explicit_id_of_a_crm_or_outreach_card_is_fetched_in_a_plain_tab(self):
        out = self.plain("what is in ct_00000001 and cl_00000001?")
        self.assertIsNotNone(out)
        self.assertIn(self.w.canary["contact"], out)
        self.assertIn(self.w.canary["claim"], out)

    def test_every_non_client_folder_gets_shopping(self):
        (self.w.root / "docs").mkdir()
        (self.w.root / "brain" / "lenses").mkdir(exist_ok=True)
        for cwd in (self.w.root, self.w.crm, self.w.outreach, self.w.root / "docs", self.w.root / "brain" / "lenses",
                    self.w.crm / "contacts"):
            os.makedirs(cwd, exist_ok=True)
            out = self.plain("what should the quote for this project be", cwd)
            self.assertIsNotNone(out, str(cwd))
            self.assertIn("BEGIN-FENCE-", out)

    def test_a_non_workspace_request_prints_nothing_and_does_not_even_build_the_index(self):
        for prompt in ("what is the capital of France?", "fix the failing unit test", "", "hi", "explain recursion"):
            self.assertIsNone(self.plain(prompt), prompt)
        self.assertFalse((self.w.root / ".derived").exists())

    def test_a_stale_index_is_refreshed_so_a_new_record_is_found(self):
        self.assertIsNotNone(self.plain("plan the week"))
        recfix.put(self.w.crm, "contact", 7, name="Newly added zx-new-contact")
        out = self.plain("look at %s" % recfix.rid("contact", 7))
        self.assertIsNotNone(out)
        self.assertIn("zx-new-contact", out)

    def test_the_basket_is_capped_like_every_other_hook_basket(self):
        out = self.plain("plan the week")
        self.assertLessEqual(len(out), ctxhook.MAX_CHARS)

    def test_the_hook_writes_nothing_into_the_state_directory(self):
        self.plain("plan the week")
        self.assertFalse(self.state.exists())

    def test_it_never_prints_a_decision_and_adds_no_warning_of_its_own(self):
        code, text = hooks.run_plain(json.dumps(self.event("plan the week", self.w.root)), state_dir=self.state,
                                     context_fn=lambda ev, st: self.plain("plan the week"))
        self.assertEqual(code, 0)
        data = json.loads(text)
        self.assertEqual(set(data), {"hookSpecificOutput"})
        self.assertEqual(set(data["hookSpecificOutput"]), {"hookEventName", "additionalContext"})
        self.assertNotIn("systemMessage", data)


class PlainTabNeverGetsRoomContent(PlainHookCase):
    def setUp(self):
        super().setUp()
        ctxfix.World.compile_all(self.w)            # every class compiled, as `eng open` would: the room index is on disk

    def test_inside_a_room_or_the_sealed_repo_a_plain_tab_gets_nothing(self):
        (self.w.room_a / "inputs").mkdir(exist_ok=True)
        for cwd in (self.w.room_a, self.w.room_a / "inputs", self.w.room_b, self.w.sealed):
            for prompt in ("frame the requirements", "plan the week", "what is in ct_00000001", "price the cost"):
                self.assertIsNone(self.plain(prompt, cwd), "%s %s" % (cwd, prompt))

    def test_the_root_basket_never_holds_a_room_card_or_text(self):
        for prompt in ("plan the week", "look at rq_00000001 and tk_00000001", "frame the requirements and price it",
                       "what is in ct_00000001"):
            out = self.plain(prompt) or ""
            for canary in (self.w.canary["a"], self.w.canary["b"]):
                self.assertNotIn(canary, out, prompt)
            self.assertNotIn("rq_00000001", out.replace("ct_00000001", ""))

    def test_a_planted_room_does_not_change_the_root_answer(self):
        plain_w = ctxfix.World(os.path.join(self.tmp, "p"), room_b=False,
                               canary=self.w.canary, directive=self.w.directive)
        a = ctxfence.normalise(self.plain("plan the week") or "").replace(str(self.w.root), "ROOT")
        ev = self.event("plan the week", plain_w.root)
        b = ctxfence.normalise(ctxhook.plain_context(ev, self.state, plain_w.root, table_fn=self.table(os.getppid()),
                                                     nonce_fn=lambda: "%024x" % 1) or "").replace(str(plain_w.root), "ROOT")
        self.assertTrue(a)
        self.assertEqual(a, b)

    def test_a_symlink_into_a_room_does_not_launder_the_universe(self):
        link = self.w.root / "docs-link"
        link.symlink_to(self.w.room_a)
        self.assertIsNone(self.plain("plan the week", link))
        self.assertIsNone(self.plain("plan the week", link / "records"))

    def test_when_the_registry_cannot_be_read_the_hook_stays_silent_rather_than_guess(self):
        (self.w.root / "registry" / "pieces.yaml").write_text("{not json")
        self.assertIsNone(self.plain("plan the week"))

    def test_a_marker_in_a_non_registered_folder_is_still_a_room(self):
        stray = self.w.root / "elsewhere" / "rm_0c03"
        recfix.container(stray, "room", "rm_0c03")
        self.assertIsNone(self.plain("plan the week", stray))
        self.assertIsNone(self.plain("plan the week", stray / "x"))


class PlainTabVersusLauncher(PlainHookCase):
    def test_a_session_the_launcher_registered_is_left_to_the_launchers_own_hook(self):
        self.register("free", self.w.root)
        self.assertIsNone(self.plain("plan the week"))
        self.assertFalse((self.w.root / ".derived").exists())

    def test_two_matching_records_are_ambiguous_and_silent(self):
        self.register("free", self.w.root)
        self.register("room", self.w.room_a)
        self.assertIsNone(self.plain("plan the week"))

    def test_a_record_whose_process_is_not_an_ancestor_does_not_stop_a_plain_tab(self):
        self.register("room", self.w.room_a, pid=os.getppid())
        out = self.plain("plan the week", table_fn=self.table(1))              # that pid is not this hook's ancestor
        self.assertIsNotNone(out)
        self.assertNotIn(self.w.canary["a"], out)

    def test_the_launchers_hook_is_unchanged_a_plain_start_gets_nothing_from_it(self):
        ctxfix.World.compile_all(self.w)
        ev = self.event("plan the week", self.w.root)
        self.assertIsNone(ctxhook.prompt_context(ev, self.state, self.w.root, table_fn=self.table(os.getppid())))

    def test_the_launchers_room_hook_still_works_in_its_room(self):
        ctxfix.World.compile_all(self.w)
        self.register("room", self.w.room_a)
        ev = self.event("please frame this room and list the requirements", self.w.room_a)
        out = ctxhook.prompt_context(ev, self.state, self.w.root, table_fn=self.table(os.getppid()), nonce_fn=self.nonce_fn)
        self.assertIsNotNone(out)
        self.assertIn(self.w.canary["a"], out)


class PlainTabBadInputs(PlainHookCase):
    def test_bad_payloads_get_nothing(self):
        for ev in ({}, {"prompt": "plan the week"}, {"prompt": "plan the week", "cwd": "relative/dir", "session_id": "s"},
                   {"prompt": 5, "cwd": str(self.w.root), "session_id": "s"},
                   {"prompt": "plan the week", "cwd": str(self.w.root), "session_id": "bad id!"},
                   {"prompt": "plan the week", "cwd": "/nonexistent/place", "session_id": "s"},
                   {"prompt": "plan the week", "cwd": "/private/tmp", "session_id": "s"}):
            self.assertIsNone(ctxhook.plain_context(ev, self.state, self.w.root, table_fn=self.table(os.getppid())), ev)

    def test_a_cwd_outside_the_workspace_gets_nothing(self):
        self.assertIsNone(self.plain("plan the week", self.tmp))

    def test_an_unreadable_process_table_still_serves_nothing_wrong(self):
        def boom():
            raise OSError("no table")
        out = self.plain("plan the week", table_fn=boom)
        self.assertIsNotNone(out)                      # no record could be matched, so it is a plain tab: the open index only

    def test_a_hostile_card_text_stays_inside_the_fence(self):
        out = self.plain("what is in ct_00000001, ix_00000001")
        self.assertIn(self.w.directive, out)
        pre = out.split("BEGIN-FENCE-", 1)[0]
        self.assertNotIn(self.w.directive, pre)


class FailOpen(PlainHookCase):
    def test_a_crash_in_the_context_code_logs_and_continues(self):
        def boom(ev, st):
            raise RuntimeError("zx")
        code, text = hooks.run_plain(json.dumps(self.event("plan the week", self.w.root)), state_dir=self.state, context_fn=boom)
        self.assertEqual((code, text), (0, ""))
        log = (self.state / "hooks" / "errors.jsonl").read_text()
        self.assertIn("RuntimeError", log)
        self.assertNotIn("plan the week", log)

    def test_garbage_input_and_empty_input_exit_zero_and_print_nothing(self):
        for text in ("", "   ", "{not json", "[1,2]", "\x00", "null"):
            self.assertEqual(hooks.run_plain(text, state_dir=self.state, context_fn=lambda e, s: None), (0, ""), repr(text))

    def test_a_non_text_basket_is_dropped(self):
        for bad in (5, ["x"], {"a": 1}, "", None):
            self.assertEqual(hooks.run_plain(json.dumps(self.event("plan the week", self.w.root)), state_dir=self.state,
                                             context_fn=lambda e, s, b=bad: b), (0, ""))

    def test_a_broken_index_refresh_falls_back_to_the_stored_index_or_to_nothing(self):
        self.assertIsNotNone(self.plain("plan the week"))                      # builds and stores the index
        original = ctxindex.build

        def boom(*a, **k):
            raise ctxindex.CompileError("zx")
        ctxindex.build = boom
        try:
            self.assertIsNotNone(self.plain("plan the week"))                   # stored index still serves
            (self.w.root / ".derived" / "ctx-free.json").unlink()
            with self.assertRaises(Exception):
                self.plain("plan the week")                                      # nothing stored and no build: raises to the wrapper
        finally:
            ctxindex.build = original

    def test_the_wrapper_script_fails_open_with_a_broken_library(self):
        import subprocess
        import sys
        import shutil
        broken = self.tmp / "broken tree"
        (broken / "machinery" / "hooks").mkdir(parents=True)
        shutil.copy(support.ROOT / "machinery" / "hooks" / "prompt_ctx.py", broken / "machinery" / "hooks" / "prompt_ctx.py")
        r = subprocess.run([sys.executable, "-I", str(broken / "machinery" / "hooks" / "prompt_ctx.py")],
                           input=json.dumps(self.event("plan the week", self.w.root)), capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        r = subprocess.run(["/bin/sh", "-c", '"%s" -I "%s/nothing.py" || exit 0' % (sys.executable, broken)],
                           input="{}", capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)


class PlainHookScript(PlainHookCase):
    def run_script(self, prompt, cwd, extra_env=None):
        import subprocess
        import sys
        env = {"PATH": "/usr/bin:/bin", "HOME": str(self.tmp / "home dir"), "BW_STATE_DIR": str(self.state), "LC_ALL": "C"}
        env.update(extra_env or {})
        return subprocess.run([sys.executable, "-I", str(self.w.root / "machinery" / "hooks" / "prompt_ctx.py")],
                              input=json.dumps(self.event(prompt, cwd)), cwd=str(cwd), env=env, capture_output=True, text=True,
                              timeout=60)

    def test_the_real_script_gives_a_plain_tab_a_basket_and_exits_zero(self):
        r = self.run_script("plan the week and my priorities", self.w.root)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual(out["hookEventName"], "UserPromptSubmit")
        self.assertIn("BEGIN-FENCE-", out["additionalContext"])

    def test_the_real_script_is_silent_for_a_general_question_and_inside_a_room(self):
        self.assertEqual(self.run_script("what is the capital of France?", self.w.root).stdout, "")
        self.assertEqual(self.run_script("plan the week", self.w.room_a).stdout, "")
        self.assertEqual(self.run_script("plan the week", self.w.sealed).stdout, "")

    def test_the_marker_is_written_when_asked(self):
        marker = self.tmp / "marker.txt"
        self.run_script("hello", self.w.root, {"BW_HOOK_MARKER": str(marker)})
        self.assertIn("ContextShop fired", marker.read_text())


if __name__ == "__main__":
    unittest.main()
