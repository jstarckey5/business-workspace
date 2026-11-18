"""Spec 07b, cold review major 4: what a person approves for sending is exactly what the renderer produces, now. A room session may
write `deliverables/**`, so `eng approve --pack options-pack` re-renders outside the session and compares bytes, refuses any extra
file, and re-checks staleness and price age on the day of sending. The check registry is keyed by pack kind so the package of 07c can
register its own."""
import datetime
import io
import json
import unittest

from tests import support, recfix, roomfix, optfix, approvefix as fx
from bwlib import approvals, approve, clock, optionspack, packchecks


class PackCheckCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = roomfix.ClientWorld(self.tmp)
        self.room = self.w.new_room()
        self.pack = optfix.good_pack(self.room, self.w.sealed)
        self._clock = clock.set_clock(datetime.date(2026, 11, 20))
        self.addCleanup(clock.set_clock, self._clock)
        self.assertEqual(optionspack.render_room(self.room, "2026-11-20").held_back, [])
        self.dir = self.room / "deliverables" / "options-pack"

    def check(self):
        return packchecks.check(self.room, "options-pack")


class CheckTests(PackCheckCase):
    def test_the_pack_the_renderer_just_wrote_passes(self):
        self.assertEqual(self.check(), [])

    def test_an_extra_file_a_subfolder_or_a_missing_file_is_refused(self):
        (self.dir / "extra.md").write_text("added by a session")
        self.assertTrue(any("exactly the two files" in p for p in self.check()), self.check())
        (self.dir / "extra.md").unlink()
        (self.dir / "sub").mkdir()
        self.assertTrue(self.check())
        (self.dir / "sub").rmdir()
        (self.dir / "options-pack.html").unlink()
        self.assertTrue(self.check())

    def test_one_edited_byte_in_either_file_is_refused(self):
        for name in optionspack.NAMES:
            p = self.dir / name
            orig = p.read_text()
            p.write_text(orig.replace("700", "600", 1))
            self.assertTrue(any("differs from what the records produce" in x for x in self.check()), name)
            p.write_text(orig)
            self.assertEqual(self.check(), [], name)

    def test_a_record_changed_after_the_render_makes_the_pack_differ(self):
        n = int(self.pack.cost_ids["status-quo"]["reserve"].split("_")[1], 16)
        x = self.pack.rec("cost-line", n)
        x.update(likely=777, bad_day=999)
        self.pack.write("cost-line", n, x)
        self.pack.restamp_costs()
        self.assertTrue(self.check())

    def test_a_late_input_since_the_render_is_refused_with_the_gates_reason(self):
        roomfix.put_input(self.room, 2, "A late note.\n", source="typed")
        got = self.check()
        self.assertTrue(any("held back" in p and "STALE" in p for p in got), got)

    def test_price_age_is_rechecked_on_the_day_of_sending(self):
        n = int(self.pack.cost_ids["status-quo"]["licences"].split("_")[1], 16)
        x = self.pack.rec("cost-line", n)
        x.pop("reference_class")
        x.update(kind="claim", claim=self.pack.claim, as_of="2026-11-15")
        self.pack.write("cost-line", n, x)
        self.pack.restamp_costs()
        optionspack.render_room(self.room, "2026-11-20")
        self.assertEqual(self.check(), [])
        clock.set_clock(datetime.date(2026, 12, 31))              # the day of sending: the price is now older than 30 days
        got = self.check()
        self.assertTrue(any("stale price" in p for p in got), got)

    def test_the_prepared_date_is_the_renders_not_the_senders(self):
        clock.set_clock(datetime.date(2026, 11, 25))
        self.assertEqual(self.check(), [])

    def test_a_pack_with_no_date_line_or_a_garbled_one_is_refused(self):
        p = self.dir / "options-pack.md"
        p.write_text(p.read_text().replace("Prepared on 2026-11-20.", "Prepared whenever."))
        self.assertTrue(self.check())

    def test_a_folder_of_another_kind_is_not_this_checks_business(self):
        self.assertEqual(packchecks.check(self.room, "playback-1"), [])

    def test_a_check_that_crashes_is_a_refusal_not_a_pass(self):
        (self.dir / "options-pack.md").write_bytes(b"\xff\xfe\x00")
        self.assertTrue(self.check())

    def test_the_registry_is_keyed_by_pack_kind_and_open_to_later_kinds(self):
        self.assertIn("options-pack", packchecks.kinds())
        packchecks.EXTRA["package"] = lambda root, slug: ["not ready"]
        self.addCleanup(packchecks.EXTRA.pop, "package", None)
        self.assertEqual(packchecks.check(self.room, "package"), ["not ready"])
        self.assertIn("package", packchecks.kinds())

    def test_approvals_asks_the_registry_without_anything_being_imported_first(self):
        self.assertIn(packchecks.check, approvals.pack_checks())


class ApprovePackTests(PackCheckCase):
    def deps(self, answers):
        self.out, self.err = io.StringIO(), io.StringIO()
        self.tty = fx.FakeTty(list(answers))
        return approve.Deps(root=self.w.root, sentinel=lambda: (True, 0, "PROCEED"),
                            table=lambda: {4242: (4000, "Python"), 4000: (3000, "zsh"), 3000: (1, "Terminal")}, pid=4242,
                            open_tty=lambda: self.tty, fetch=None, out=self.out, err=self.err, env=self.w.env,
                            idents=lambda pids: {})

    def approve(self, answers=()):
        return approve.run(["--to", str(self.room), "--pack", "options-pack"], self.deps(answers))

    def test_a_clean_pack_is_approved_and_bound_to_its_digest(self):
        digest = approvals.pack_digest(self.room, "options-pack")
        rc = self.approve([digest.split(":")[1][:8]])
        self.assertEqual(rc, 0, self.err.getvalue())

    def test_a_pack_with_an_extra_file_or_an_edited_byte_is_refused_before_the_terminal_is_touched(self):
        (self.dir / "extra.md").write_text("added by a session")
        rc = self.approve()
        self.assertEqual(rc, approve.EXIT_FAIL)
        self.assertIn("send-time check failed", self.err.getvalue())
        self.assertEqual(self.tty.shown if hasattr(self.tty, "shown") else [], [])
        (self.dir / "extra.md").unlink()
        p = self.dir / "options-pack.md"
        p.write_text(p.read_text().replace("700", "600", 1))
        self.assertEqual(self.approve(), approve.EXIT_FAIL)
        self.assertEqual(self.w_approvals(), [])

    def w_approvals(self):
        d = self.room / "records" / "approvals"
        return sorted(d.glob("ap_*.json")) if d.is_dir() else []


if __name__ == "__main__":
    unittest.main()
