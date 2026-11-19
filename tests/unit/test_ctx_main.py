"""Spec 05a: the `ctx` command (machinery/lib/ctx.py, bwlib/ctxmain.py): a dedicated binary with a fixed set of subcommands, opaque ids
only, no `--index`, no path, no environment input, uniform unknown-id answer, fail closed, every answer inside the fence."""
import ast
import json
import os
import shlex
import unittest
from pathlib import Path

from tests import support, ctxfix
from bwlib import ctxcards, ctxfence, ctxindex, wrapper


def parse_lines(out):
    return [json.loads(l) for l in out.split("\n") if l.startswith("{")]


class Case(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = ctxfix.World(self.tmp)
        self.w.compile_all()

    def ctx(self, *args, cwd=None, **kw):
        return self.w.ctx(list(args), cwd=cwd, **kw)

    def room_ids(self, typ=None):
        return sorted(c["id"] for c in ctxindex.build(self.w.root, "room", room=self.w.room_a)["cards"]
                      if c["sealed"] and (typ is None or c["atomic"] == typ))


class UsageTests(Case):
    def test_only_the_four_subcommands_exist_and_every_other_spelling_is_a_usage_error_that_does_nothing(self):
        for args in ([], ["-h"], ["--help"], ["help"], ["status"], ["approve"], ["open"], ["close"], ["doctor"], ["admin"],
                     ["new"], ["index"], ["intake"], ["brain"], ["audit"], ["repin"], ["engctl"], ["setup-record"],
                     ["test"], ["pre-push"], ["PLAN"], ["plan "], ["--index", "x"], ["--path", "/etc/passwd"],
                     ["plan", "--index", "/tmp/x.json", "--need", "type=task"],
                     ["plan", "--index=/tmp/x.json", "--need", "type=task"],
                     ["plan", "--path", "/etc", "--need", "type=task"], ["plan", "--root", "/", "--need", "type=task"],
                     ["plan", "--cwd", "/", "--need", "type=task"], ["fetch", "--index", "x", "rq_00000001"],
                     ["fetch", "--path=/x"], ["more", "-x", "rq_00000001"], ["receipt", "--state", "/tmp"]):
            r = self.ctx(*args)
            self.assertEqual(r.returncode, 2, args)
            self.assertEqual(r.stdout, "", args)
            self.assertIn("usage", r.stderr, args)
            self.assertNotIn("Traceback", r.stderr, args)

    def test_ids_must_look_like_opaque_ids_never_a_path_or_a_name(self):
        for bad in ("../x", "/etc/passwd", "rq_0A0B0C0D", "rq_0a0b0c0", "rq_0a0b0c0d.json", "records/tasks/tk_00000001",
                    "Zebra Holdings", "rq_0a0b0c0d\n", "~/x", "$HOME", "rq_0a0b0c0d;ls", "x" * 500, ""):
            r = self.ctx("fetch", bad)
            self.assertEqual((r.returncode, r.stdout), (2, ""), bad)
            self.assertNotIn(bad if len(bad) > 6 else "\0", r.stderr)
        self.assertEqual(self.ctx("fetch", *["rq_%08x" % i for i in range(13)]).returncode, 2)
        self.assertEqual(self.ctx("fetch").returncode, 2)
        self.assertEqual(self.ctx("more").returncode, 2)
        self.assertEqual(self.ctx("more", "rq_00000001", "rq_00000002").returncode, 2)

    def test_needs_must_name_a_type_or_a_tag(self):
        for bad in ("the monthly invoice export", "", "type=", "path=/etc", "type=a,type=b", "tag=x" + "y" * 50):
            r = self.ctx("plan", "--need", bad)
            self.assertEqual((r.returncode, r.stdout), (2, ""), bad)
            self.assertIn("type=", r.stderr)
        r = self.ctx("plan")
        self.assertEqual(r.returncode, 2)
        self.assertEqual(self.ctx("plan", "--recipe", "Not A Slug").returncode, 2)
        self.assertEqual(self.ctx("plan", "--recipe", "a-b", "--recipe", "c-d").returncode, 2)
        self.assertEqual(self.ctx("plan", "--need", "type=task", "--budget", "items=0").returncode, 2)
        self.assertEqual(self.ctx("plan", "--need", "type=task", "--budget", "items=x").returncode, 2)
        self.assertEqual(self.ctx("plan", "--need", "type=task", "--budget", "path=1").returncode, 2)
        self.assertEqual(self.ctx("plan", "--need", "type=task", *["--need", "type=task"] * 12).returncode, 2)

    def test_the_environment_is_not_an_input(self):
        base = ctxfence.normalise(self.ctx("plan", "--need", "type=requirement", cwd=self.w.room_a).stdout)
        self.assertIn("requirement", base)
        hostile = {"CTX_INDEX": "/etc/passwd", "BW_STATE_DIR": str(self.tmp), "BW_CONFIG_DIR": str(self.tmp),
                   "PYTHONPATH": str(self.tmp), "PYTHONHOME": "/nonexistent", "ROOM": "rm_0b02", "BW_ROOM": "rm_0b02",
                   "SESSION": "x", "HOME": str(self.w.room_b), "PWD": str(self.w.room_b), "OLDPWD": str(self.w.room_b)}
        got = ctxfence.normalise(self.ctx("plan", "--need", "type=requirement", cwd=self.w.room_a, env=hostile).stdout)
        self.assertEqual(got, base)


class ModeTests(Case):
    def test_plan_in_a_room_fills_from_that_rooms_index_and_fences_everything(self):
        r = self.ctx("plan", "--need", "type=requirement", "--need", "tag=blocked", cwd=self.w.room_a)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIsNotNone(ctxfence.nonce_of(r.stdout))
        ls = parse_lines(r.stdout)
        self.assertEqual(ls[0]["ctx"], "plan")
        items = [l["item"] for l in ls[1:] if l["item"] and not l["unfilled"]]
        self.assertTrue(set(items) & set(self.room_ids("requirement")))
        self.assertIn("tk_00000002", items)
        self.assertIn("Keep it under budget %s" % self.w.canary["a"], r.stdout)
        self.assertIn("| ", r.stdout)

    def test_a_recipe_by_id_and_the_receipt_mode_prints_no_text(self):
        r = self.ctx("receipt", "--recipe", "frame-a-room", cwd=self.w.room_a)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn(self.w.canary["a"], r.stdout)
        self.assertNotIn("ITEM ", r.stdout)
        needs = [l["need"] for l in parse_lines(r.stdout)[1:]]
        self.assertIn("the room's requirements", needs)
        p = self.ctx("plan", "--recipe", "frame-a-room", cwd=self.w.room_a)
        self.assertIn(self.w.canary["a"], p.stdout)

    def test_a_recipe_of_another_class_is_not_available_here(self):
        r = self.ctx("plan", "--recipe", "draft-an-email", cwd=self.w.room_a)
        self.assertEqual(r.returncode, 3)
        self.assertEqual(r.stdout, "")
        self.assertIn("Next:", r.stderr)

    def test_fetch_and_more(self):
        rid = "rq_00000001"
        r = self.ctx("fetch", rid, cwd=self.w.room_a)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ITEM %s requirement" % rid, r.stdout)
        self.assertIn(self.w.canary["a"], r.stdout)
        m = self.ctx("more", rid, cwd=self.w.room_a)
        self.assertEqual(m.returncode, 0, m.stderr)
        self.assertEqual(parse_lines(m.stdout)[0]["ctx"], "more")

    def test_a_room_fetches_a_crm_card_and_never_another_rooms_card_cr2_w23(self):
        """CR-2: the room's index holds the open pieces' cards, and `ctx fetch` resolves their files under the piece folders."""
        r = self.ctx("fetch", "ct_00000001", cwd=self.w.room_a)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ITEM ct_00000001", r.stdout)
        other = [c["id"] for c in ctxindex.build(self.w.root, "room", room=self.w.room_b)["cards"]
                 if c["sealed"] and c["id"] not in self.room_ids()]
        for i in other[:3]:
            self.assertEqual(self.ctx("fetch", i, cwd=self.w.room_a).returncode, 3)

    def test_known_gap_a_free_session_that_runs_ctx_from_a_room_folder_gets_that_rooms_universe(self):
        """Without the OS sandbox nothing hides a room's marker from `ctx` (an unsandboxed process that reads no environment, so it
        cannot know the caller's profile). Under rules this is the accepted limit (DESIGN 2.4): the path rules stop the spelling
        `cd "<room folder>"`, not a relative `cd`. Recorded in specs/NEXT.md RP-3; this test keeps it from being a surprise."""
        r = self.ctx("fetch", "rq_00000001", cwd=self.w.room_a)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_the_budget_can_be_lowered(self):
        r = self.ctx("plan", "--need", "type=requirement", "--budget", "items=1", cwd=self.w.room_a)
        h = parse_lines(r.stdout)[0]
        self.assertEqual((h["items"], h["cap_items"]), (1, 1))

    def test_a_free_session_gets_the_open_cards_and_nothing_else(self):
        r = self.ctx("plan", "--need", "type=lens", "--need", "type=requirement", "--need", "type=contact", cwd=self.w.root)
        self.assertEqual(r.returncode, 0, r.stderr)
        ls = parse_lines(r.stdout)[1:]
        self.assertTrue(any(l["item"] and l["item"].startswith("ln_") for l in ls))
        self.assertEqual(sum(1 for l in ls if l["unfilled"]), 1)             # the requirement (a room's) is not in the open universe
        self.assertNotIn(self.w.canary["a"], r.stdout)
        self.assertIn(self.w.canary["contact"], r.stdout)                    # group C (D-E): the CRM is open work, in the free universe

    def test_a_subfolder_of_a_room_uses_the_room_and_an_unrelated_folder_uses_free(self):
        sub = self.w.room_a / "records" / "tasks"
        a = self.ctx("plan", "--need", "type=requirement", cwd=sub)
        self.assertEqual(ctxfence.normalise(a.stdout),
                         ctxfence.normalise(self.ctx("plan", "--need", "type=requirement", cwd=self.w.room_a).stdout))
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        b = self.ctx("plan", "--need", "type=requirement", cwd=elsewhere)
        free = self.ctx("plan", "--need", "type=requirement", cwd=self.w.root)
        self.assertEqual(ctxfence.normalise(b.stdout), ctxfence.normalise(free.stdout))


class UniformAnswerTests(Case):
    def test_a_guessed_sealed_crm_or_unknown_id_gets_one_identical_answer(self):
        outs = {}
        guesses = {"unknown": "rq_beefbeef", "other_room": "rq_00000001"}
        # from the FREE session: both are outside its universe (the CRM and outreach cards are open work now, group C)
        for name, gid in guesses.items():
            r = self.ctx("fetch", gid, cwd=self.w.root)
            self.assertEqual(r.returncode, 3, name)
            ls = parse_lines(r.stdout)
            line = {k: v for k, v in ls[1].items() if k != "item"}
            outs[name] = (r.returncode, json.dumps(line, sort_keys=True), json.dumps(ls[0], sort_keys=True), r.stderr)
        self.assertEqual(len(set(outs.values())), 1, outs)
        # room A asking for room B's real card id
        b_ids = sorted(c["id"] for c in ctxindex.build(self.w.root, "room", room=self.w.room_b)["cards"] if c["sealed"])
        guess = self.ctx("fetch", "rq_beefbeef", cwd=self.w.room_a)
        real_b = self.ctx("fetch", b_ids[0], cwd=self.w.room_a) if b_ids[0] not in self.room_ids() else None
        if real_b is not None:
            strip = lambda s: [{k: v for k, v in l.items() if k != "item"} for l in parse_lines(s)]   # noqa: E731
            self.assertEqual((real_b.returncode, strip(real_b.stdout)), (guess.returncode, strip(guess.stdout)))
        self.assertEqual(guess.returncode, 3)

    def room_ids(self):
        return sorted(c["id"] for c in ctxindex.build(self.w.root, "room", room=self.w.room_a)["cards"] if c["sealed"])

    def test_a_known_id_next_to_an_unknown_one_still_delivers_the_known_one(self):
        r = self.ctx("fetch", "rq_00000001", "rq_beefbeef", cwd=self.w.room_a)
        self.assertEqual(r.returncode, 3)
        self.assertIn("ITEM rq_00000001", r.stdout)
        self.assertEqual(sum(1 for l in parse_lines(r.stdout)[1:] if l["unfilled"]), 1)


class FailClosedTests(Case):
    def test_no_index_a_garbled_index_or_a_symlinked_index_gives_one_generic_refusal_and_no_text(self):
        idx = self.w.room_a / ".derived" / "ctx-room.json"
        free = self.w.root / ".derived" / "ctx-free.json"
        good = idx.read_text()
        for name, make in (("garbled", lambda: idx.write_text("{broken")), ("empty", lambda: idx.write_text("")),
                           ("wrong class", lambda: idx.write_text(free.read_text())),
                           ("symlink", lambda: (idx.unlink(), idx.symlink_to(free))),
                           ("missing", lambda: idx.unlink())):
            make()
            r = self.ctx("fetch", "rq_00000001", cwd=self.w.room_a)
            # a room whose own index cannot be used falls back to the open universe: it still gets the generic answer
            self.assertEqual(r.returncode, 3, name)
            self.assertNotIn(self.w.canary["a"], r.stdout, name)
            self.assertNotIn("Traceback", r.stderr, name)
            if idx.is_symlink() or idx.exists():
                idx.unlink()
            idx.write_text(good)

    def test_with_no_index_at_all_it_says_so_with_a_next_line_and_exits_4(self):
        (self.w.root / ".derived" / "ctx-free.json").unlink()
        (self.w.room_a / ".derived" / "ctx-room.json").unlink()
        r = self.ctx("plan", "--need", "type=task", cwd=self.w.room_a)
        self.assertEqual((r.returncode, r.stdout), (4, ""))
        self.assertIn("Next: ", r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_an_index_copied_into_another_rooms_folder_is_refused_not_trusted(self):
        import shutil
        shutil.copy(self.w.room_a / ".derived" / "ctx-room.json", self.w.room_b / ".derived" / "ctx-room.json")
        r = self.ctx("fetch", "rq_00000001", cwd=self.w.room_b)
        self.assertEqual(r.returncode, 3)                          # B's session falls back to the open universe
        self.assertNotIn(self.w.canary["a"], r.stdout)
        self.assertNotIn("ITEM ", r.stdout)

    def test_an_internal_failure_is_one_generic_line_never_a_traceback_or_a_value(self):
        import contextlib
        import io
        from bwlib import ctxmain

        def boom(argv):
            raise RuntimeError("zx-secret-value-%s" % self.w.canary["a"])
        real, ctxmain.run = ctxmain.run, boom
        err = io.StringIO()
        try:
            with contextlib.redirect_stderr(err):
                code = ctxmain.main(["plan", "--need", "type=task"])
        finally:
            ctxmain.run = real
        self.assertEqual(code, 5)
        self.assertNotIn("zx-secret", err.getvalue())
        self.assertNotIn("Traceback", err.getvalue())
        self.assertIn("Next:", err.getvalue())

    def test_a_forged_free_index_holding_a_sealed_card_is_refused_whole(self):
        free = self.w.root / ".derived" / "ctx-free.json"
        data = json.loads(free.read_text())
        room = json.loads((self.w.room_a / ".derived" / "ctx-room.json").read_text())
        data["cards"].append(next(c for c in room["cards"] if c["sealed"]))
        free.write_text(json.dumps(data))
        r = self.ctx("plan", "--need", "type=requirement", cwd=self.w.root)
        self.assertEqual(r.returncode, 4)
        self.assertNotIn(self.w.canary["a"], r.stdout + r.stderr)

    def test_a_changed_record_delivers_nothing_and_a_replaced_record_file_is_unavailable(self):
        p = self.w.room_a / "records" / "requirements" / "rq_00000001.json"
        original = p.read_text()
        p.write_text(original.replace("budget", "BUDGET"))
        r = self.ctx("fetch", "rq_00000001", cwd=self.w.room_a)
        self.assertNotIn("BUDGET", r.stdout)
        self.assertNotIn("ITEM ", r.stdout)
        line = parse_lines(r.stdout)[1]
        self.assertTrue(line["unfilled"])
        p.unlink()
        secret = self.tmp / "outside secret.json"
        secret.write_text(original)
        p.symlink_to(secret)
        r = self.ctx("fetch", "rq_00000001", cwd=self.w.room_a)
        self.assertNotIn("ITEM ", r.stdout)
        p.unlink()
        os.link(secret, p)
        r = self.ctx("fetch", "rq_00000001", cwd=self.w.room_a)
        self.assertNotIn("ITEM ", r.stdout)

    def test_a_symlinked_record_directory_cannot_redirect_a_read(self):
        d = self.w.room_a / "records" / "requirements"
        moved = self.w.room_a / "records" / "moved"
        d.rename(moved)
        d.symlink_to(self.tmp)
        r = self.ctx("fetch", "rq_00000001", cwd=self.w.room_a)
        self.assertNotIn("ITEM ", r.stdout)

    def test_a_forged_card_cannot_point_a_room_session_at_the_crm_or_at_a_file_of_the_wrong_type(self):
        idx = self.w.room_a / ".derived" / "ctx-room.json"
        data = json.loads(idx.read_text())
        base = next(c for c in data["cards"] if c["sealed"])
        data["cards"] = [c for c in data["cards"] if c["id"] != "ct_00000001"]      # a duplicate id would refuse the whole index
        data["cards"] += [dict(base, id="ct_00000001", atomic="contact", piece="pc_business", tags=["contact"]),   # the CRM's id
                          dict(base, id="ct_00000009", atomic="requirement", piece="pc_clients"),                  # prefix and type disagree
                          dict(base, id="zz_00000001", atomic="invented", piece="pc_clients")]                     # no such type
        idx.write_text(json.dumps(data))
        r = self.ctx("fetch", "ct_00000001", "ct_00000009", "zz_00000001", cwd=self.w.room_a)
        self.assertNotIn("ITEM ", r.stdout)
        self.assertNotIn(self.w.canary["contact"], r.stdout + r.stderr)
        self.assertEqual(sum(1 for l in parse_lines(r.stdout)[1:] if l["unfilled"]), 3)

    def test_a_planted_container_marker_cannot_widen_what_a_session_reads(self):
        fake = self.tmp / "fake room"
        (fake / ".derived").mkdir(parents=True)
        (fake / ".bw-container.json").write_text(json.dumps({"kind": "room", "scope": "rm_0a01"}))
        idx = json.loads((self.w.room_a / ".derived" / "ctx-room.json").read_text())
        (fake / ".derived" / "ctx-room.json").write_text(json.dumps(idx))
        r = self.ctx("fetch", "rq_00000001", cwd=fake)     # the cards point at records that do not exist in the fake folder
        self.assertNotIn("ITEM ", r.stdout)
        self.assertNotIn(self.w.canary["a"], r.stdout)

    def test_an_internal_failure_prints_no_traceback_and_nothing_from_a_record(self):
        env = {"PYTHONIOENCODING": "ascii"}
        r = self.ctx("fetch", "rq_00000001", cwd=self.w.room_a, env=env)
        self.assertNotIn("Traceback", r.stderr)


class OpenItemTests(Case):
    def test_a_lens_is_delivered_from_the_open_brain_even_inside_a_room(self):
        lens = ctxcards.derived_id("lens", "first-principles")
        r = self.ctx("fetch", lens, cwd=self.w.room_a)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("What is actually true here", r.stdout)

    def test_an_edited_lens_is_stale_until_the_index_is_rebuilt(self):
        lens = ctxcards.derived_id("lens", "first-principles")
        p = self.w.root / "brain" / "lenses" / "first-principles.md"
        p.write_text(p.read_text() + "\nExtra line planted later.\n")
        r = self.ctx("fetch", lens, cwd=self.w.root)
        self.assertNotIn("Extra line", r.stdout)
        self.assertTrue(parse_lines(r.stdout)[1]["unfilled"])
        self.w.compile_all()
        r = self.ctx("fetch", lens, cwd=self.w.root)
        self.assertIn("Extra line planted later", r.stdout)


class DedicatedBinaryTests(unittest.TestCase):
    """`ctx` is a dedicated binary: it imports only the shop's own small modules, never the `eng` verbs."""
    ALLOWED = {"ctxcards", "ctxfence", "ctxshop", "ctxmain", "container", "jsonio", "clock"}
    RUNTIME = ("ctxmain", "ctxshop", "ctxcards", "ctxfence")
    LIB = support.ROOT / "machinery" / "lib"

    def imports(self, path):
        """The bwlib modules a file imports (by module name)."""
        tree = ast.parse(Path(path).read_text())
        out = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.ImportFrom):
                if n.level and n.module is None:
                    out.update(a.name for a in n.names)
                elif n.level and n.module:
                    out.add(n.module.split(".")[0])
                elif n.module and n.module.split(".")[0] == "bwlib":
                    out.add(n.module.split(".")[1] if "." in n.module else "bwlib")
            elif isinstance(n, ast.Import):
                out.update(a.name.split(".")[1] for a in n.names if a.name.startswith("bwlib."))
        return out

    def test_the_entry_point_and_the_runtime_modules_import_no_eng_verb(self):
        self.assertEqual(self.imports(self.LIB / "ctx.py"), {"ctxmain"})
        for mod in self.RUNTIME:
            names = self.imports(self.LIB / "bwlib" / (mod + ".py"))
            bwlib = {n for n in names if (self.LIB / "bwlib" / (n + ".py")).exists()}
            self.assertLessEqual(bwlib, self.ALLOWED, (mod, bwlib - self.ALLOWED))

    def test_running_ctx_loads_no_other_bwlib_module(self):
        code = ("import sys, runpy; sys.argv = ['ctx.py', 'plan']; "
                "sys.path[:0] = [%r, %r]; "
                "import bwlib.ctxmain as m; "
                "bad = sorted(n for n in sys.modules if n.startswith('bwlib.') and n.split('.')[1] not in %r); "
                "print(bad)") % (str(self.LIB), str(self.LIB.parent / "vendor"), sorted(self.ALLOWED | {"__init__"}))
        r = support.run([support.PYTHON, "-I", "-c", code])
        self.assertEqual(r.stdout.strip(), "[]", r.stderr)

    def test_the_wrapper_execs_the_dedicated_entry_point_with_the_pinned_interpreter_and_dash_i(self):
        text = wrapper.render("/opt/homebrew/bin/python3.13", "/Users/x/work space/business-workspace", entry="ctx.py")
        self.assertIn("exec /opt/homebrew/bin/python3.13 -I '/Users/x/work space/business-workspace/machinery/lib/ctx.py' \"$@\"",
                      text)
        self.assertNotIn("eng.py", text)
        default = wrapper.render("/p/python3", "/r")
        self.assertIn("eng.py", default)


if __name__ == "__main__":
    unittest.main()
