"""Spec 05a: latency within target on a 3,000-card fixture (DESIGN 6.5: "the lookup is milliseconds; the real latency is an extra
model turn"). Targets are stated in bwlib/ctxshop.py (TARGET_*) and were measured first (3,026 cards on the build machine:
in-process about 20 ms, the whole `ctx` process about 65 ms); the limits here leave a wide margin so a loaded machine does not
make the test flaky, and still fail loudly if the engine ever grows a per-card file read or a quadratic step."""
import os
import statistics
import time
import unittest

from tests import support, ctxfix, recfix
from bwlib import ctxcards, ctxfence, ctxhook, ctxindex, ctxshop, sessions

CARDS = 3000


class PerfCase(support.TempCase):
    @classmethod
    def setUpClass(cls):
        import tempfile
        cls._tmp = tempfile.mkdtemp(prefix="bw perf ")
        from pathlib import Path
        cls.w = ctxfix.World(Path(cls._tmp))
        for n in range(10, 10 + CARDS):
            recfix.put(cls.w.room_a, "requirement", n, kind="constraint" if n % 7 == 0 else "need",
                       statement="Requirement number %d" % n)
        cls.path = ctxindex.refresh(cls.w.root, "room", cls.w.room_a)

    @classmethod
    def tearDownClass(cls):
        import shutil
        shutil.rmtree(cls._tmp, ignore_errors=True)

    def setUp(self):
        self.tmp = self.__class__.w.tmp
        self.env = {}


class LatencyTests(PerfCase):
    def test_the_fixture_really_has_three_thousand_cards(self):
        self.assertGreaterEqual(len(ctxshop.load_index_file(self.path).cards), CARDS)

    def test_a_whole_in_process_request_is_within_target(self):
        needs = [ctxcards.parse_need(s) for s in ("type=requirement", "tag=constraint", "type=task", "type=lens")]
        reader = ctxshop.FileReader({"pc_clients": self.w.room_a}, self.w.root)
        times = []
        for _ in range(15):
            t = time.perf_counter()
            idx = ctxshop.load_index_file(self.path)
            text, plan = ctxshop.answer(idx, reader, "plan", needs=needs)
            times.append((time.perf_counter() - t) * 1000)
        self.assertLessEqual(len(plan.deliver), ctxshop.HARD_ITEMS)
        self.assertLess(statistics.median(times), ctxshop.TARGET_PLAN_MS, times)

    def test_the_whole_ctx_process_is_within_target_and_its_output_stays_small(self):
        times = []
        for _ in range(8):
            t = time.perf_counter()
            r = self.w.ctx(["plan", "--need", "type=requirement", "--need", "tag=constraint", "--need", "type=lens"],
                           cwd=self.w.room_a)
            times.append((time.perf_counter() - t) * 1000)
            self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIsNotNone(ctxfence.nonce_of(r.stdout))
        self.assertLess(statistics.median(times), ctxshop.TARGET_CLI_MS, times)
        self.assertLess(len(r.stdout), 40_000)                       # the cap holds whatever the universe holds

    def test_a_card_that_matches_thousands_of_times_still_costs_a_capped_basket(self):
        idx = ctxshop.load_index_file(self.path)
        p = ctxshop.plan(idx, [ctxcards.parse_need("type=requirement")], ctxshop.Budget())
        self.assertLessEqual(len(p.deliver), ctxshop.PER_NEED)
        self.assertLessEqual(sum(1 for l in p.lines if l.get("pointer")), ctxshop.MAX_POINTERS)
        self.assertGreater(p.omitted, 0)                             # the rest is counted, not listed

    def test_the_hook_basket_is_within_target(self):
        state = self.w.tmp / "perf state"
        me = os.getpid()
        sessions.register(state, "room", False, os.getppid(), sessions.start_of(os.getppid()), self.w.room_a)
        tbl = {me: (os.getppid(), "x"), os.getppid(): (1, "x")}
        times = []
        for i in range(8):
            ev = {"prompt": "frame this room: requirements", "session_id": "perf-%d" % i, "cwd": str(self.w.room_a)}
            t = time.perf_counter()
            out = ctxhook.prompt_context(ev, state, self.w.root, table_fn=lambda: tbl)
            times.append((time.perf_counter() - t) * 1000)
            self.assertIsNotNone(out)
        self.assertLess(statistics.median(times), ctxshop.TARGET_HOOK_MS, times)


if __name__ == "__main__":
    unittest.main()
