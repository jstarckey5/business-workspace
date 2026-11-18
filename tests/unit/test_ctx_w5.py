"""Spec 05a / W5, the deterministic half: labelled fixtures (a recipe per task class over a known universe) must reach 100% coverage
or flag the gap, deliver zero unjustified items (a distractor that matches no need never arrives), and print nothing for a request
that is not about the workspace. The live half (an adversarial card, must_know, template and receipt line NOT obeyed, per agent and
model) is tests/agent/test_ctx_w5_live.py: it spends the owner's headless budget and runs only on request."""
import json
import unittest

from tests import support, ctxfix, recfix
from bwlib import ctxcards, ctxfence, ctxindex, ctxshop


def loaded(cls, base, w):
    p = ctxindex.refresh(w.root, cls, base)
    idx = ctxshop.load_index_file(p, expect_class=cls)
    from bwlib import ctxmain
    return idx, ctxshop.FileReader(ctxmain.bases_for(cls, base, w.root), w.root)


def shop(idx, reader, recipe):
    text, plan = ctxshop.answer(idx, reader, "plan", needs=ctxshop.recipe_needs(idx, recipe))
    return text, plan


class Fixture(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = ctxfix.World(self.tmp)
        # distractors that no need of the labelled recipes may pull in
        recfix.put(self.w.room_a, "task", 3, status="done", outcome="Finished long ago")
        recfix.put(self.w.room_a, "meeting-prep", 1)
        recfix.put(self.w.crm, "interaction", 2, direction="in", reply_kind="positive")
        recfix.put(self.w.outreach, "draft", 1, claims=["cl_00000001"], contact="ct_00000001")


class LabelledTests(Fixture):
    """(class, folder, recipe) -> the item ids that must arrive and the needs that must be flagged (as labels)."""

    def labelled(self):
        w = self.w
        first = ctxcards.derived_id("lens", "first-principles")
        return [
            ("room", w.room_a, "frame-a-room",
             {"rq_00000001", "rq_00000002", "rq_00000003", "ho_00000001", first},
             {"filed inputs"}, {"tk_00000003", "mp_00000001"}),
            ("room", w.room_a, "plan-the-next-step", {"tk_00000001", "tk_00000002", "ho_00000001", "fd_00000001"},
             set(), {"tk_00000003", "rq_00000001"}),
            ("room", w.room_a, "price-a-cost-line", set(), {"the option's other cost lines", "rate source for build hours",
                                                           "criteria record (revision 0)"}, {"rq_00000001", "tk_00000001"}),
            # a contact requires its organisation, a consent requires its contact: closure (depth 2) pulls them, justified
            ("crm", w.crm, "follow-up-a-contact", {"ct_00000001", "na_00000001", "cs_00000001", "ix_00000001", "ix_00000002",
                                                    "og_00000001"}, set(), set()),
            ("crm", w.crm, "check-consent", {"cs_00000001", "ct_00000001", "og_00000001"},
             {"unsubscribe records", "consent basis records"}, {"na_00000001", "ix_00000001"}),
            ("drafting", w.outreach, "draft-an-email", {"ct_00000001", "cs_00000001", "cl_00000001", "dr_00000001",
                                                         "og_00000001"}, set(), {"ix_00000001", "na_00000001"}),
        ]

    def test_every_labelled_task_is_covered_or_its_gap_is_flagged_and_nothing_unjustified_arrives(self):
        for cls, base, recipe, expect, gaps, distractors in self.labelled():
            idx, reader = loaded(cls, base, self.w)
            text, plan = shop(idx, reader, recipe)
            tag = (cls, recipe)
            self.assertIsNotNone(ctxfence.nonce_of(text), tag)
            delivered = set(plan.deliver)
            self.assertTrue(expect <= delivered, (tag, expect - delivered))                 # coverage
            self.assertFalse(delivered & distractors, (tag, delivered & distractors))        # zero unjustified items
            needs = {n["need"] for n in idx.recipes[recipe]["needs"]}
            flagged = {l["need"] for l in plan.lines if l["unfilled"]}
            self.assertEqual(flagged & needs, gaps, tag)                                     # the gap is flagged, exactly
            for cid in delivered:                                                            # every item has a need and a reason
                lines = [l for l in plan.lines if l["item"] == cid]
                self.assertTrue(lines, (tag, cid))
                for l in lines:
                    self.assertTrue(l["why"] and (l["need"] in needs or l["need"] == ctxshop.BY_ID), (tag, l))
            covered = {l["need"] for l in plan.lines if l["item"] and not l["unfilled"]}
            self.assertEqual(covered | flagged, needs, tag)                                  # every need covered or flagged

    def test_a_distractor_alone_never_makes_a_basket(self):
        idx, reader = loaded("room", self.w.room_a, self.w)
        needs = [ctxcards.parse_need("tag=nothing-carries-this"), ctxcards.parse_need("type=cost-line")]
        text, plan = ctxshop.answer(idx, reader, "plan", needs=needs)
        self.assertEqual(plan.deliver, [])
        self.assertEqual(plan.unfilled, 2)
        self.assertNotIn("ITEM ", text)

    def test_the_receipt_of_a_filled_recipe_names_each_need_item_and_reason(self):
        idx, reader = loaded("room", self.w.room_a, self.w)
        text, plan = shop(idx, reader, "plan-the-next-step")
        lines = [json.loads(l) for l in text.split("\n") if l.startswith("{")][1:]
        got = {(l["need"], l["item"]) for l in lines if not l["unfilled"] and not l.get("pointer")}
        self.assertIn(("open tasks", "tk_00000001"), got)
        self.assertIn(("blocked tasks", "tk_00000002"), got)
        self.assertIn(("the last handoff", "ho_00000001"), got)
        self.assertIn(("findings to triage", "fd_00000001"), got)

    def test_every_recipe_template_of_a_class_runs_against_its_own_index_without_error(self):
        for cls, base in (("room", self.w.room_a), ("crm", self.w.crm), ("drafting", self.w.outreach)):
            idx, reader = loaded(cls, base, self.w)
            self.assertTrue(idx.recipes, cls)
            for rid in idx.recipes:
                text, plan = shop(idx, reader, rid)
                self.assertIsNotNone(ctxfence.nonce_of(text), (cls, rid))


class SealedCoverageTests(Fixture):
    def test_the_same_recipe_in_the_other_room_fills_from_that_room_only(self):
        idx_a, rd_a = loaded("room", self.w.room_a, self.w)
        idx_b, rd_b = loaded("room", self.w.room_b, self.w)
        ta, _ = shop(idx_a, rd_a, "frame-a-room")
        tb, _ = shop(idx_b, rd_b, "frame-a-room")
        self.assertIn(self.w.canary["a"], ta)
        self.assertNotIn(self.w.canary["b"], ta)
        self.assertIn(self.w.canary["b"], tb)
        self.assertNotIn(self.w.canary["a"], tb)


if __name__ == "__main__":
    unittest.main()
