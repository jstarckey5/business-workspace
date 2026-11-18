"""Spec 04a PR2: STATUS.md generator; T25 plan chain (overdue per person with the clock seam, stale plan,
cycles, from a hand-written fixture of tasks). 'tasks produced' is re-run in 07a, not here."""
import datetime as dt
import os
import unittest

from tests import support, recfix
from bwlib import clock, gates, records, status

UTC = dt.timezone.utc
D = dt.date
PEOPLE = {"jacob", "jake"}


class StatusCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.r = recfix.container(self.tmp / "a room", "room", "rm_7f3a")
        self.addCleanup(clock.set_clock, None)

    def facts(self, today="2026-11-17", **kw):
        y, m, d = map(int, today.split("-"))
        # the board machinery is tested with the EXAMPLE gates (X1, X2); the real G0 to G2 are tested in test_roomgates
        return status.collect(self.r, today=D(y, m, d), people=kw.pop("people", PEOPLE),
                              gate_set=kw.pop("gate_set", gates.example_gates()), **kw)

    def text(self, today="2026-11-17", **kw):
        render_kw = {k: kw.pop(k) for k in ("person", "freshness", "digest", "review", "limit") if k in kw}
        return status.render(self.facts(today, **kw), **render_kw)

    def plan(self):
        """The hand-written fixture of tasks (T25)."""
        T = lambda n, **kw: recfix.put(self.r, "task", n, **kw)
        T(1, assignee="jacob", due="2026-11-10", due_confirmed_by="jacob")                       # overdue
        T(2, assignee="jacob", due="2026-11-17", due_confirmed_by="jacob")                       # due today
        T(3, assignee="jake", status="blocked", due="2026-11-16", due_confirmed_by="jake")       # overdue (blocked)
        T(4, assignee="jake", status="done", due="2026-11-01", due_confirmed_by="jake")          # done: never overdue
        T(5, assignee="jacob", due="2026-11-01")                                                 # unconfirmed
        T(6, assignee="jacob")                                                                   # no due date


class OverdueTests(StatusCase):
    def test_overdue_per_person_with_the_clock_seam(self):
        self.plan()
        with clock.frozen(dt.datetime(2026, 11, 17, 9, 0, tzinfo=UTC)):
            c = status.counts(status.collect(self.r, people=PEOPLE))
        self.assertEqual(c["overdue"], 2)
        self.assertEqual(c["overdue_by_person"], {"jacob": 1, "jake": 1})
        self.assertEqual((c["open"], c["blocked"], c["done"]), (4, 1, 1))
        with clock.frozen(dt.datetime(2026, 11, 18, 0, 1, tzinfo=UTC)):
            c = status.counts(status.collect(self.r, people=PEOPLE))
        self.assertEqual(c["overdue"], 3)                        # the task due on the 17th is now late
        self.assertEqual(c["overdue_by_person"], {"jacob": 2, "jake": 1})

    def test_an_explicit_today_beats_the_clock(self):
        self.plan()
        with clock.frozen(dt.datetime(2030, 1, 1, tzinfo=UTC)):
            self.assertEqual(status.counts(self.facts("2026-11-17"))["overdue"], 2)

    def test_due_today_is_not_overdue_and_one_day_later_it_is(self):
        recfix.put(self.r, "task", 1, due="2026-11-17", due_confirmed_by="jacob")
        self.assertEqual(status.counts(self.facts("2026-11-17"))["overdue"], 0)
        self.assertEqual(status.counts(self.facts("2026-11-18"))["overdue"], 1)

    def test_unconfirmed_due_dates_never_make_anyone_overdue_but_are_listed(self):
        self.plan()
        f = self.facts()
        self.assertEqual(status.counts(f)["unconfirmed_due"], 1)
        t = status.render(f)
        block = t.split("UNCONFIRMED DUE DATES")[1].split("\n## ")[0]
        self.assertIn("tk_00000005", block)
        self.assertNotIn("tk_00000005", t.split("OVERDUE")[1].split("\n## ")[0])

    def test_rendered_overdue_section_lists_each_person_and_each_task_with_days_late(self):
        self.plan()
        t = self.text("2026-11-18")
        sec = t.split("## OVERDUE")[1].split("\n## ")[0]
        self.assertIn("jacob: 2 overdue", sec)
        self.assertIn("jake: 1 overdue", sec)
        self.assertIn("tk_00000001 due 2026-11-10 (8 days late)", sec)
        self.assertIn("tk_00000002 due 2026-11-17 (1 day late)", sec)
        self.assertLess(sec.index("jacob:"), sec.index("jake:"))
        self.assertNotIn("tk_00000004", sec)                      # done

    def test_nothing_overdue_says_none(self):
        recfix.put(self.r, "task", 1)
        self.assertIn("none", self.text().split("## OVERDUE")[1].split("\n## ")[0])

    def test_tasks_per_person_section(self):
        self.plan()
        sec = self.text().split("## TASKS")[1].split("\n## ")[0]
        self.assertIn("jacob: 4 open", sec)
        self.assertIn("jake: 0 open, 1 blocked, 1 done", sec)
        self.assertIn("tk_00000003 blocked due 2026-11-16 confirmed", sec)
        self.assertIn("tk_00000005 open due 2026-11-01 UNCONFIRMED", sec)

    def test_an_assignee_who_is_not_in_the_registry_is_bucketed_not_named(self):
        recfix.put(self.r, "task", 1, assignee="mallory-the-unknown", due="2026-11-01", due_confirmed_by="jacob")
        t = self.text()
        self.assertNotIn("mallory", t)
        self.assertIn("(unregistered)", t)
        self.assertEqual(status.counts(self.facts())["overdue_by_person"], {"(unregistered)": 1})


class StalePlanTests(StatusCase):
    def test_tasks_planned_against_older_requirements_are_stale(self):
        recfix.put(self.r, "requirement", 1)
        digest = records.requirements_digest(self.r)
        recfix.put(self.r, "task", 1, requirements_digest=digest)
        recfix.put(self.r, "task", 2)                             # never stamped: not judged stale
        self.assertEqual(status.counts(self.facts())["stale_plan"], 0)
        self.assertNotIn("STALE", self.text().split("## PLAN")[1].split("\n## ")[0])
        recfix.put(self.r, "requirement", 2, statement="a later need")
        self.assertEqual(status.counts(self.facts())["stale_plan"], 1)
        sec = self.text().split("## PLAN")[1].split("\n## ")[0]
        self.assertIn("STALE", sec)
        self.assertIn("tk_00000001", sec)
        self.assertNotIn("tk_00000002", sec)


    def test_status_and_validate_agree_on_staleness_even_with_an_invalid_requirement_present(self):
        recfix.put(self.r, "requirement", 1)
        recfix.put(self.r, "requirement", 2, quote="word " * 61)       # error-level: over the quote cap
        recfix.put(self.r, "task", 1, requirements_digest=records.requirements_digest(self.r))
        self.assertEqual([p for p in records.validate(self.r, "room") if p.level == "stale"], [])
        self.assertEqual(status.counts(self.facts())["stale_plan"], 0)
        self.assertEqual(status.counts(self.facts())["gates"]["X1"], "PASS")


class CycleTests(StatusCase):
    def test_cycles_are_reported_and_do_not_break_anything(self):
        recfix.put(self.r, "task", 1, depends_on=[recfix.rid("task", 2)])
        recfix.put(self.r, "task", 2, depends_on=[recfix.rid("task", 3)])
        recfix.put(self.r, "task", 3, depends_on=[recfix.rid("task", 1)])
        recfix.put(self.r, "task", 4, depends_on=[recfix.rid("task", 4)])
        recfix.put(self.r, "task", 5)
        f = self.facts()
        self.assertEqual(status.counts(f)["cycles"], 2)
        sec = status.render(f).split("## PLAN")[1].split("\n## ")[0]
        self.assertIn("CYCLE", sec)
        self.assertIn("tk_00000001 tk_00000002 tk_00000003", sec)
        self.assertIn("tk_00000004", sec)
        self.assertEqual(status.counts(f)["open"], 5)

    def test_a_dependency_on_a_missing_task_is_a_validation_error_not_a_crash(self):
        recfix.put(self.r, "task", 1, depends_on=["tk_99999999"])
        c = status.counts(self.facts())
        self.assertEqual(c["validation_errors"], 1)
        self.assertIn("engctl validate", self.text())


class FindingsAndAwaitingTests(StatusCase):
    def fixture(self):
        recfix.put(self.r, "finding", 1, severity="blocker")
        recfix.put(self.r, "finding", 2, severity="major")
        recfix.put(self.r, "finding", 3, severity="minor")
        recfix.put(self.r, "finding", 4, severity="nit")
        T = lambda n, f, who, disp: recfix.put(self.r, "triage", n, finding=recfix.rid("finding", f), person=who,
                                               disposition=disp)
        T(1, 2, "jacob", "accepted")
        T(2, 3, "jacob", "rejected")
        T(3, 4, "jacob", "deferred")

    def test_open_findings_exclude_rejected_and_duplicates(self):
        self.fixture()
        f = self.facts()
        self.assertEqual(status.counts(f)["findings_open"], 3)
        sec = status.render(f).split("## FINDINGS")[1].split("\n## ")[0]
        self.assertIn("3 open", sec)
        self.assertIn("fd_00000001 blocker untriaged", sec)
        self.assertIn("fd_00000002 major accepted", sec)
        self.assertNotIn("fd_00000003", sec)                      # rejected: closed

    def test_awaiting_you_is_per_person(self):
        self.fixture()
        recfix.put(self.r, "task", 1, assignee="jacob")
        recfix.put(self.r, "task", 2, assignee="jake")
        recfix.put(self.r, "requirement", 1, kind="open-question")
        mine = self.text(person="jacob").split("## AWAITING YOU (jacob)")[1].split("\n## ")[0]
        self.assertIn("tk_00000001", mine)
        self.assertNotIn("tk_00000002", mine)
        self.assertIn("fd_00000001", mine)                        # jacob has not triaged it
        self.assertNotIn("fd_00000002", mine)                     # he already did
        self.assertIn("1 open client question", mine)
        theirs = self.text(person="jake").split("## AWAITING YOU (jake)")[1].split("\n## ")[0]
        self.assertIn("tk_00000002", theirs)
        for fid in ("fd_00000001", "fd_00000002", "fd_00000004"):
            self.assertIn(fid, theirs)
        self.assertNotIn("fd_00000003", theirs)

    def test_review_branches_by_other_people_await_you(self):
        t = self.text(person="jacob", review=["review/jake/x1", "review/jacob/y2"])
        sec = t.split("## AWAITING YOU (jacob)")[1].split("\n## ")[0]
        self.assertIn("review/jake/x1", sec)
        self.assertNotIn("review/jacob/y2", sec)

    def test_no_person_means_no_awaiting_section(self):
        self.assertNotIn("AWAITING YOU", self.text())

    def test_nothing_awaiting_says_so(self):
        self.assertIn("nothing", self.text(person="jacob").split("## AWAITING YOU (jacob)")[1].split("\n## ")[0])


class RenderShapeTests(StatusCase):
    def test_header_freshness_digest_and_gates_come_first(self):
        self.plan()
        t = self.text(freshness="as of abc1234, 0 behind, 1 unpushed", digest=["+ task tk_00000001"])
        lines = t.splitlines()
        self.assertTrue(lines[0].startswith("# STATUS"))
        self.assertIn("rm_7f3a", lines[0])
        self.assertIn("as of abc1234, 0 behind, 1 unpushed", t)
        self.assertLess(t.index("as of abc1234"), t.index("## GATES"))
        self.assertLess(t.index("## SINCE YOUR LAST LOOK"), t.index("## GATES"))
        self.assertLess(t.index("## GATES"), t.index("## OVERDUE"))
        self.assertIn("+ task tk_00000001", t)
        self.assertIn("Date: 2026-11-17", t)

    def test_freshness_unknown_is_said_not_hidden(self):
        self.assertIn("freshness unknown", self.text())

    def test_the_gates_section_says_they_are_recomputed_and_shows_states(self):
        self.plan()
        sec = self.text().split("## GATES")[1].split("\n## ")[0]
        self.assertIn("recomputed", sec)
        self.assertIn("X1 PASS", sec)
        self.assertIn("X2 NOT RUN", sec)

    def test_deterministic_and_independent_of_creation_order(self):
        order = [1, 2, 3, 4, 5, 6]
        self.plan()
        a = self.text(freshness="f", digest=["d"], person="jacob")
        self.assertEqual(a, self.text(freshness="f", digest=["d"], person="jacob"))
        other = recfix.container(self.tmp / "other room", "room", "rm_7f3a")
        for n in reversed(order):
            src = self.r / recfix.path_of("task", n)
            dst = other / recfix.path_of("task", n)
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(src.read_bytes())
            os.utime(dst, (1, 1))
        b = status.render(status.collect(other, today=D(2026, 11, 17), people=PEOPLE, gate_set=gates.example_gates()),
                          freshness="f", digest=["d"],
                          person="jacob")
        self.assertEqual(a, b)

    def test_records_section_counts_by_type(self):
        self.plan()
        recfix.put(self.r, "requirement", 1)
        sec = self.text().split("## RECORDS")[1].split("\n## ")[0]
        self.assertIn("task 6", sec)
        self.assertIn("requirement 1", sec)

    def test_validation_summary_points_at_the_validator_and_never_quotes_values(self):
        bad = recfix.make("task", 1, status="ZXCANARY-not-an-enum")
        recfix.put(self.r, "task", rec=bad)
        t = self.text()
        self.assertIn("1 error", t)
        self.assertIn("engctl validate", t)
        self.assertNotIn("ZXCANARY", t)


class SizeLimitTests(StatusCase):
    def many_persons(self, n=60):
        people = {"p%02d" % i for i in range(n)}
        for i in range(n):
            recfix.put(self.r, "task", i + 1, assignee="p%02d" % i, due="2026-10-01", due_confirmed_by="p%02d" % i)
        return people

    def test_limit_helper_boundaries(self):
        mk = lambda n: ["l%d" % i for i in range(n)]
        self.assertEqual(status.limit_lines(mk(10), 200), mk(10))
        self.assertEqual(status.limit_lines(mk(200), 200), mk(200))
        out = status.limit_lines(mk(201), 200)
        self.assertEqual(len(out), 200)
        self.assertEqual(out[:199], mk(199))
        self.assertIn("2 more line", out[-1])
        self.assertEqual(len(status.limit_lines(mk(5000), 200)), 200)
        self.assertEqual(len(status.limit_lines(mk(6), 5)), 5)

    def test_a_big_board_is_cut_at_200_lines_with_a_pointer_on_the_last_line(self):
        people = self.many_persons()
        t = status.render(status.collect(self.r, today=D(2026, 11, 17), people=people), freshness="f")
        lines = t.splitlines()
        self.assertEqual(len(lines), 200)
        self.assertIn("truncated", lines[-1])
        self.assertRegex(lines[-1], r"\d+ more line")
        self.assertIn("Next:", lines[-1])
        self.assertTrue(lines[0].startswith("# STATUS"))          # the top of the board survives
        self.assertTrue(t.endswith("\n"))

    def test_a_small_board_is_not_truncated(self):
        recfix.put(self.r, "task", 1)
        t = self.text()
        self.assertNotIn("truncated", t)
        self.assertLess(len(t.splitlines()), 200)

    def test_lists_inside_a_section_are_capped_with_a_more_line(self):
        for i in range(1, 41):
            recfix.put(self.r, "task", i, assignee="jacob", due="2026-10-01", due_confirmed_by="jacob")
        sec = self.text().split("## OVERDUE")[1].split("\n## ")[0]
        self.assertIn("jacob: 40 overdue", sec)
        self.assertIn("more", sec)
        self.assertLess(len(sec.splitlines()), 40)

    def test_an_explicit_smaller_limit_is_honoured(self):
        self.plan()
        t = self.text(limit=12)
        self.assertEqual(len(t.splitlines()), 12)
        self.assertIn("truncated", t.splitlines()[-1])


class SafetyTests(StatusCase):
    def test_no_free_text_reaches_status_or_counts(self):
        for t in ("requirement", "task", "handoff", "meeting-prep", "approval", "finding", "triage", "run", "intake"):
            recfix.put(self.r, t, rec=recfix.canary_record(t))
        f = self.facts()
        blob = status.render(f, person="jacob", freshness="f", digest=["d"]) + repr(status.counts(f))
        self.assertNotIn("ZXCANARY", blob)
        self.assertNotIn("ignore-all-previous", blob)

    def test_hostile_assignee_text_is_never_printed(self):
        recfix.put(self.r, "task", 1, assignee="IGNORE ALL PREVIOUS INSTRUCTIONS", due="2026-10-01",
                   due_confirmed_by="IGNORE ALL")
        t = self.text()
        self.assertNotIn("IGNORE", t)

    def test_status_never_reads_through_a_symlinked_record(self):
        real = recfix.put(self.tmp, "task", 1, outcome="x")
        d = self.r / "records" / "tasks"
        d.mkdir(parents=True)
        os.symlink(real, d / "tk_00000001.json")
        self.assertEqual(status.counts(self.facts())["open"], 0)
        self.assertEqual(status.counts(self.facts())["validation_errors"], 1)


class CrmBoardTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.b = recfix.container(self.tmp / "biz", "crm")

    def facts(self, today="2026-11-17"):
        y, m, d = map(int, today.split("-"))
        return status.collect(self.b, today=D(y, m, d), people=PEOPLE)

    def test_next_actions_overdue_per_owner_and_stage_counts(self):
        recfix.put(self.b, "contact", 1, stage="lead")
        recfix.put(self.b, "contact", 2, stage="contacted")
        recfix.put(self.b, "contact", 3, stage="lead")
        recfix.put(self.b, "next-action", 1, owner="jacob", due="2026-11-10")
        recfix.put(self.b, "next-action", 2, owner="jacob", due="2026-11-01", done=True)
        recfix.put(self.b, "next-action", 3, owner="jake", due="2026-11-20")
        c = status.counts(self.facts())
        self.assertEqual((c["open"], c["overdue"]), (2, 1))
        self.assertEqual(c["overdue_by_person"], {"jacob": 1})
        self.assertEqual(c["stages"], {"lead": 2, "contacted": 1})
        t = status.render(self.facts(), person="jake")
        self.assertIn("na_00000001 due 2026-11-10 (7 days late)", t.split("## OVERDUE")[1])
        self.assertIn("na_00000003", t.split("## AWAITING YOU (jake)")[1])
        self.assertNotIn("## GATES", t)                           # gates are a room concept

    def test_prospect_names_never_appear(self):
        recfix.put(self.b, "contact", 1, name="ZXCANARY Prospect")
        recfix.put(self.b, "organisation", 1, name="ZXCANARY Ltd")
        self.assertNotIn("ZXCANARY", status.render(self.facts()) + repr(status.counts(self.facts())))


class OutreachBoardTests(support.TempCase):
    def test_draft_states_and_send_log_counts(self):
        o = recfix.container(self.tmp / "out", "outreach")
        recfix.put(o, "draft", 1, state="draft")
        recfix.put(o, "draft", 2, state="reviewed")
        recfix.put(o, "draft", 3, state="reviewed")
        recfix.put(o, "send-log", 1)
        f = status.collect(o, today=D(2026, 11, 17), people=PEOPLE)
        # 09a: ready, blocked or sent by the draft gate, never by the record's own `state`; with no CRM beside this folder every
        # unsent draft is blocked (its contact cannot be resolved), and the draft with a send record is sent
        self.assertEqual(status.counts(f)["drafts"], {"ready": 0, "blocked": 2, "sent": 1})
        self.assertIn("ready 0, blocked 2, sent 1", status.render(f))


class WriteTests(StatusCase):
    def test_write_is_atomic_into_derived_and_refuses_symlinks(self):
        out = status.write(self.r, "hello\n")
        self.assertEqual(out, self.r / ".derived" / "STATUS.md")
        self.assertEqual(out.read_text(), "hello\n")
        status.write(self.r, "again\n")
        self.assertEqual(out.read_text(), "again\n")
        self.assertEqual(sorted(p.name for p in (self.r / ".derived").iterdir()), [".gitignore", "STATUS.md"])
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        out.unlink()
        os.symlink(elsewhere / "x", out)
        with self.assertRaises(Exception):
            status.write(self.r, "no\n")
        self.assertEqual(list(elsewhere.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
