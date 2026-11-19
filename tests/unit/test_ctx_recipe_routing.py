"""Handoff "security only for client rooms", group C item 9 (D-E): how the everyday recipes ROUTE, over the real compiled
indexes and the real router (`ctxhook.route`). Collisions between the everyday recipes and with the six older ones, general
questions that must stay silent, and the room index that must never hold an open recipe.
Routing is whole-word only (a trigger is one lowercase word; ties go to the lower recipe id), so a plural or an inflection
matches only when the recipe lists it. Synthetic data only."""
import json
import unittest

from tests import support, ctxfix
from bwlib import ctxcards, ctxhook, ctxindex, ctxshop

EVERYDAY = ("research-a-competitor", "plan-the-week", "price-a-project", "write-marketing-content",
            "research-a-topic-on-the-web")
OLD_OPEN = ("draft-an-email", "follow-up-a-contact", "check-consent")        # old recipes of the CRM and outreach, also in free
OLD_ROOM = ("frame-a-room", "plan-the-next-step", "price-a-cost-line")


class IndexCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = ctxfix.World(self.tmp)
        ctxindex.refresh(self.w.root, "free", self.w.root)
        self.free = ctxshop.load_index_file(self.w.root / ".derived" / "ctx-free.json", expect_class="free", under=self.w.root)

    def room(self):
        ctxindex.refresh(self.w.root, "room", self.w.room_a)
        return ctxshop.load_index_file(self.w.room_a / ".derived" / "ctx-room.json", expect_class="room", under=self.w.room_a)

    def routes(self, prompts, rid, index=None):
        for p in prompts:
            self.assertEqual(ctxhook.route(p, index or self.free), {"recipe": rid}, "%s <- %r" % (rid, p))

    def silent(self, prompts, index=None):
        for p in prompts:
            self.assertIsNone(ctxhook.route(p, index or self.free), p)


class EachEverydayRecipeRoutes(IndexCase):
    def test_research_a_competitor(self):
        self.routes(("research a competitor", "Research a competitor for me.", "who are our COMPETITORS?",
                     "competitive landscape, please", "look at our rivals", "a rival launched a new product",
                     "what is the competitor's launch date", "Competitors: list them"), "research-a-competitor")

    def test_plan_the_week(self):
        self.routes(("plan the week", "PLAN THE WEEK!", "what are my priorities this week", "weekly agenda",
                     "draw up the agenda for monday", "my priorities, ranked"), "plan-the-week")

    def test_price_a_project(self):
        self.routes(("pricing for this project", "what should the quote be", "write the proposal",
                     "I need a quotation for the build", "PRICING?", "send a Proposal outline"), "price-a-project")

    def test_write_marketing_content(self):
        self.routes(("write marketing copy for the launch", "write a newsletter", "campaign headline ideas",
                     "blog about the new feature", "a tagline for the product", "MARKETING plan, please!",
                     "Newsletter: spring edition"), "write-marketing-content")

    def test_research_a_topic_on_the_web(self):
        self.routes(("research a topic on the web", "research this topic on the web", "search the web for sources",
                     "find sources about heat pumps", "Research heat pumps", "literature on sleep and memory",
                     "what does the internet say about tax rules", "RESEARCH: the web, sources?"), "research-a-topic-on-the-web")

    def test_an_empty_or_blank_prompt_routes_to_nothing(self):
        self.silent(("", "   ", "\n\t", "!!!", "...", "123"))


class CollisionsAreResolvedTheWayTheOwnerAsked(IndexCase):
    def test_research_a_competitor_is_not_research_a_topic_on_the_web(self):
        self.routes(("research a competitor", "research our competitors", "research the rival", "Research competitors!"),
                    "research-a-competitor")
        self.routes(("research a topic on the web", "research a topic", "research on the web"),
                    "research-a-topic-on-the-web")

    def test_the_competitor_tie_is_won_by_id_order_not_by_accident_of_hash_order(self):
        """One trigger each ("research" vs "competitor"): the documented tie-break is the lower id, and it must not depend on
        the order words appear in the prompt or on which recipe is listed first in the index."""
        for p in ("research a competitor", "a competitor research", "competitor, research"):
            self.assertEqual(ctxhook.route(p, self.free), {"recipe": "research-a-competitor"}, p)
        reversed_index = ctxshop.Index(cls=self.free.cls, universe=self.free.universe, cards=self.free.cards,
                                       recipes=dict(reversed(list(self.free.recipes.items()))))
        self.assertEqual(ctxhook.route("research a competitor", reversed_index), {"recipe": "research-a-competitor"})

    def test_a_general_price_question_does_not_route_to_price_a_project(self):
        self.silent(("what is the price of a laptop", "price of a laptop", "how much is the estimate", "what is the rate",
                     "how much does it cost", "estimate how long the refactor takes", "cheapest price for a flight",
                     "is the price of gold rising"))

    def test_bare_price_words_never_reach_a_room_recipe_in_the_open_index(self):
        for p in ("what does it cost, price the options", "price the cost line"):
            r = ctxhook.route(p, self.free)
            self.assertFalse(r and r.get("recipe") in OLD_ROOM + ("price-a-project",), (p, r))

    def test_known_gap_the_exact_phrase_price_a_project_has_no_trigger_yet(self):
        """A trigger is ONE word (WORD, the schema pattern), so "price a project" cannot be told from "price of a laptop" by
        words alone: neither "price" nor "project" is a trigger of price-a-project. Pinned on purpose; see specs/NEXT.md
        (phrase triggers). When phrases land, change this test, not the other price tests."""
        self.assertIsNone(ctxhook.route("price a project", self.free))
        self.assertIsNone(ctxhook.route("what is the price of a laptop", self.free))

    def test_marketing_is_not_taken_by_the_older_open_recipes_and_does_not_take_theirs(self):
        self.routes(("write marketing content", "write a blog post about the launch", "campaign ideas for spring",
                     "newsletter topics", "tagline options"), "write-marketing-content")
        self.routes(("draft an email to the contact", "write the outreach message with claims"), "draft-an-email")
        self.routes(("follow-up with the contact about the reply", "add an interaction"), "follow-up-a-contact")
        self.routes(("check consent and unsubscribe", "is there an opt-out for this contact?"), "check-consent")

    def test_marketing_email_ties_go_to_the_draft_recipe_by_id_order(self):
        """"marketing" (write-marketing-content) and "email" (draft-an-email) are one trigger each: the lower id wins, and the
        marketing recipe still wins when the prompt has a second marketing word."""
        self.routes(("write a marketing email",), "draft-an-email")
        self.routes(("write a marketing newsletter email",), "write-marketing-content")

    def test_planning_the_week_is_not_planning_the_next_step_and_the_old_words_are_unchanged(self):
        self.routes(("plan the week", "weekly agenda and priorities"), "plan-the-week")
        self.silent(("what are the next tasks and overdue handoff",))     # plan-the-next-step is a room recipe: not in free
        self.silent(("plan the refactor", "plan the migration", "schedule a meeting"))

    def test_a_prompt_with_several_recipes_words_goes_to_the_one_with_most_matches(self):
        self.routes(("who are the competitors and rivals, research them",), "research-a-competitor")
        self.routes(("research the web, sources and literature",), "research-a-topic-on-the-web")

    def test_whole_words_only(self):
        self.silent(("competitorship", "weekend", "weeklong", "researcher", "blogger", "marketplace", "proposals"))

    def test_the_result_does_not_depend_on_the_order_the_recipes_are_listed_in(self):
        flipped = ctxshop.Index(cls=self.free.cls, universe=self.free.universe, cards=self.free.cards,
                                recipes=dict(reversed(list(self.free.recipes.items()))))
        for p in ("research a competitor", "research a topic on the web", "write a marketing email", "plan the week",
                  "pricing for this project", "draft an email", "newsletter", "what is the price of a laptop", ""):
            self.assertEqual(ctxhook.route(p, self.free), ctxhook.route(p, flipped), p)

    def test_general_non_workspace_prompts_stay_silent_with_the_everyday_recipes_in_the_index(self):
        self.silent(("what is the capital of France?", "hello", "explain recursion", "fix the failing unit test",
                     "write a poem about the sea", "refactor this function", "why does the build fail",
                     "what is a closure in python", "translate this to French", "sort this list"))


class TheOlderRecipesAreUnchanged(IndexCase):
    def test_the_open_piece_recipes_still_route_in_the_free_index(self):
        self.routes(("please draft an email with the claims", "outreach message", "EMAIL the contact"), "draft-an-email")
        self.routes(("follow-up", "followup on the reply", "the interaction history"), "follow-up-a-contact")
        self.routes(("consent", "unsubscribe him", "legal opt-out"), "check-consent")

    def test_the_room_recipes_are_not_in_the_free_index(self):
        ids = set(self.free.recipes)
        self.assertFalse(ids & set(OLD_ROOM), ids)
        self.assertTrue(set(EVERYDAY) | set(OLD_OPEN) <= ids, ids)
        self.silent(("please frame this room, list the requirements", "what does it cost, price the options"))

    def test_the_six_old_recipes_keep_their_ids_pieces_and_triggers(self):
        d = support.ROOT / "machinery" / "templates" / "recipes"
        want = {"check-consent": ("pc_business", ["consent", "unsubscribe", "suppress", "opt-out", "legal"]),
                "draft-an-email": ("pc_outreach", ["draft", "email", "outreach", "message", "claims"]),
                "follow-up-a-contact": ("pc_business", ["follow-up", "followup", "contact", "reply", "interaction"]),
                "frame-a-room": ("pc_clients", ["frame", "framing", "stakeholders", "assumptions", "requirements"]),
                "plan-the-next-step": ("pc_clients", ["next", "tasks", "overdue", "handoff", "continue"]),
                "price-a-cost-line": ("pc_clients", ["price", "pricing", "cost", "rate", "estimate"])}
        for rid, (piece, triggers) in want.items():
            rec = json.loads((d / (rid + ".yaml")).read_text())
            self.assertEqual((rec["piece"], rec["triggers"]), (piece, triggers), rid)


class TheRoomIndexHoldsOnlyItsOwnPiecesRecipes(IndexCase):
    def test_a_room_index_holds_only_pc_clients_recipes_and_never_an_open_one(self):
        idx = self.room()
        ids = set(idx.recipes)
        self.assertEqual({r["piece"] for r in idx.recipes.values()}, {"pc_clients"})
        self.assertEqual(ids, set(OLD_ROOM))
        self.assertFalse(ids & (set(EVERYDAY) | set(OLD_OPEN)))
        self.assertNotIn(ctxcards.OPEN_PIECE, {r["piece"] for r in idx.recipes.values()})

    def test_the_other_classes_never_hold_a_pc_brain_recipe_and_keep_only_their_own_piece(self):
        for cls, piece in (("room", "pc_clients"), ("crm", "pc_business"), ("drafting", "pc_outreach")):
            recs = ctxindex.recipes_for(self.w.root, cls)
            self.assertTrue(recs, cls)
            self.assertEqual({r["piece"] for r in recs}, {piece}, cls)
            self.assertFalse({r["id"] for r in recs} & set(EVERYDAY), cls)

    def test_in_a_room_the_everyday_words_do_not_route_to_an_everyday_recipe(self):
        room = self.room()
        for p in ("research a competitor", "plan the week", "write a newsletter", "search the web for sources"):
            r = ctxhook.route(p, room)
            self.assertFalse(r and r.get("recipe") in EVERYDAY, (p, r))
        self.assertEqual(ctxhook.route("what does it cost, price the options", room), {"recipe": "price-a-cost-line"})
        self.assertEqual(ctxhook.route("please frame this room, list the requirements", room), {"recipe": "frame-a-room"})
        self.assertEqual(ctxhook.route("what are the next tasks and overdue handoff", room), {"recipe": "plan-the-next-step"})


class RecipeHygiene(IndexCase):
    def recipes(self):
        d = support.ROOT / "machinery" / "templates" / "recipes"
        return {p.stem: json.loads(p.read_text()) for p in sorted(d.glob("*.yaml"))}

    def test_ids_are_unique_and_equal_the_file_names_in_the_free_index(self):
        ids = [r for r in self.free.recipes]
        self.assertEqual(len(ids), len(set(ids)))
        for rid, rec in self.recipes().items():
            self.assertEqual(rec["id"], rid)

    def test_no_everyday_recipe_names_a_client_or_a_room(self):
        import re
        for rid in EVERYDAY:
            text = json.dumps(self.recipes()[rid])
            self.assertNotRegex(text, r"rm_[0-9a-f]{4}", rid)
            self.assertNotIn("pc_clients", text, rid)
            self.assertNotIn(ctxfix.ROOM_A, text, rid)
            self.assertNotIn(ctxfix.ROOM_B, text, rid)
            self.assertIsNone(re.search(r"\b[A-Z][a-z]+ (Ltd|Inc|GmbH|LLC)\b", text), rid)

    def test_no_trigger_word_is_shared_between_two_everyday_recipes(self):
        seen = {}
        for rid in EVERYDAY:
            for t in self.recipes()[rid]["triggers"]:
                self.assertNotIn(t, seen, "%s and %s share %s" % (rid, seen.get(t), t))
                seen[t] = rid

    def test_no_everyday_trigger_is_also_a_trigger_of_an_older_recipe_that_shares_an_index_with_it(self):
        """The free index holds the everyday recipes and the CRM's and outreach's; a room recipe is never in it. The one word
        price-a-project shares with a room recipe ("pricing", price-a-cost-line) can therefore never be a tie."""
        old = set()
        for rid in OLD_OPEN:
            old |= set(self.recipes()[rid]["triggers"])
        every = set()
        for rid in EVERYDAY:
            self.assertFalse(set(self.recipes()[rid]["triggers"]) & old, rid)
            every |= set(self.recipes()[rid]["triggers"])
        shared = set()
        for rid in OLD_ROOM:
            shared |= set(self.recipes()[rid]["triggers"])
        self.assertEqual(shared & every, {"pricing"})
        self.assertFalse(set(self.free.recipes) & set(OLD_ROOM))


if __name__ == "__main__":
    unittest.main()
