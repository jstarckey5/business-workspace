"""Spec 07b, T28: `engctl snapshot` (the fetch) and `eng intake --snapshot` (a page a person saved). The network is never touched:
`run` and the resolver are injected. Rooms come from the real `roomnew.create`."""
import json
import os
import unittest

from tests import support, recfix, roomfix
from bwlib import clock, records, snapshot, optionsmodel

PUBLIC = "93.184.216.34"
PAGE = "<html><body><p>Plans start at 20 a month per team.</p>" + "<p>%s</p>" % ("filler text " * 30) + "</body></html>"


class Fake:
    """A curl stand-in: records the argv, writes the page named by `pages[url]`, answers with the given status line."""

    def __init__(self, pages=None, status=None, code=0):
        self.pages, self.status, self.code, self.calls = pages or {}, status or {}, code, []

    def __call__(self, argv):
        self.calls.append(argv)
        url = argv[argv.index("--url") + 1]
        out = argv[argv.index("--output") + 1]
        body = self.pages.get(url, PAGE)
        if isinstance(body, str):
            body = body.encode()
        with open(out, "wb") as fh:
            fh.write(body)
        return self.code, self.status.get(url, "200 ")


class SnapCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = roomfix.ClientWorld(self.tmp)
        self.room = self.w.new_room()
        self.names = [self.w.names[k] for k in ("alias", "short", "domain", "canary")]

    def allow(self, *domains, n=1, at="2026-11-18T10:00:00Z", verb="eng approve --domains"):
        recfix.put(self.room, "fetch-allowlist", n, domains=list(domains), provenance={"verb": verb, "person": "jacob", "at": at})

    def fetch(self, url="https://vendor.invalid/pricing", run=None, resolver=None, **kw):
        return snapshot.fetch(self.room, url, person="jacob", names=kw.pop("names", self.names),
                              resolver=resolver or (lambda h, p: [PUBLIC]), run=run or Fake(), **kw)

    def log(self):
        p = self.room / "records" / "fetch-log.jsonl"
        return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []


class AllowlistTests(SnapCase):
    def test_no_confirmed_domain_list_means_no_fetch_and_no_curl(self):
        run = Fake()
        with self.assertRaisesRegex(snapshot.SnapshotError, "no domain list.*eng approve --domains"):
            self.fetch(run=run)
        self.assertEqual(run.calls, [])

    def test_the_newest_list_in_force_is_the_one_used(self):
        self.allow("old.invalid", n=1, at="2026-11-18T09:00:00Z")
        self.allow("vendor.invalid", n=2, at="2026-11-18T10:00:00Z")
        self.assertEqual(snapshot.current_allowlist(self.room), ["vendor.invalid"])
        self.assertTrue(self.fetch()["id"].startswith("in_"))

    def test_an_older_list_does_not_widen_the_newer_one(self):
        self.allow("vendor.invalid", n=1, at="2026-11-18T09:00:00Z")
        self.allow("other.invalid", n=2, at="2026-11-18T10:00:00Z")
        with self.assertRaises(snapshot.SnapshotError):
            self.fetch()

    def test_a_list_with_a_forged_stamp_is_never_used(self):
        self.allow("vendor.invalid", verb="eng intake")
        self.assertEqual(snapshot.current_allowlist(self.room), [])
        with self.assertRaises(snapshot.SnapshotError):
            self.fetch()

    def test_a_list_with_a_bad_domain_fails_validation_and_is_not_used(self):
        self.allow("vendor.invalid", "http://evil.invalid/x")
        self.assertEqual(snapshot.current_allowlist(self.room), [])


class FetchTests(SnapCase):
    def setUp(self):
        super().setUp()
        self.allow("vendor.invalid")

    def test_a_good_fetch_files_the_page_as_a_snapshot_with_its_url_date_and_hash(self):
        res = self.fetch()
        rec = json.loads((self.room / "inputs" / "provenance" / (res["id"] + ".json")).read_text())
        self.assertEqual((rec["kind"], rec["captured"], rec["source_url"]), ("snapshot", "script", "https://vendor.invalid/pricing"))
        self.assertRegex(rec["retrieved"], r"^\d{4}-\d{2}-\d{2}$")
        data = (self.room / res["stored_as"]).read_bytes()
        self.assertEqual(data, PAGE.encode())
        self.assertEqual(res["size"], len(data))
        self.assertEqual(records.validate(self.room, "room"), [])        # a valid record, nothing stray

    def test_the_filed_snapshot_backs_a_quote_through_the_real_reader(self):
        res = self.fetch()
        recs, _ = records.load_all(self.room, "room")
        text, why = optionsmodel._snapshot_text(self.room, recs["intake"][res["id"]])
        self.assertIsNone(why)
        self.assertTrue(optionsmodel.quote_in_snapshot(text, "Plans start at 20 a month per team"))

    def test_curl_is_run_as_a_list_with_the_checked_address_and_every_protection(self):
        run = Fake()
        self.fetch(run=run)
        (argv,) = run.calls
        self.assertIsInstance(argv, list)
        self.assertEqual(argv[:2], ["/usr/bin/curl", "-q"])
        pairs = dict(zip(argv, argv[1:]))
        self.assertEqual(pairs["--resolve"], "vendor.invalid:443:%s" % PUBLIC)
        self.assertEqual((pairs["--proto"], pairs["--proto-redir"], pairs["--max-redirs"], pairs["--noproxy"]),
                         ("=https", "=https", "0", "*"))
        self.assertIn("-g", argv)

    def test_every_attempt_that_reached_the_network_is_logged_with_its_url(self):
        res = self.fetch()
        lines = self.log()
        self.assertEqual([l["outcome"] for l in lines], ["http 200", "filed %s" % res["id"]])
        self.assertTrue(all(l.get("url") == "https://vendor.invalid/pricing" for l in lines))
        self.assertTrue(all(l["person"] == "jacob" for l in lines))

    def test_a_snapshot_is_not_a_new_client_input_and_the_log_is_not_a_record(self):
        from bwlib import roomgates
        roomfix.put_input(self.room, 1, "We need the monthly export.\n", source="typed")
        recfix.put(self.room, "frame", 1)
        roomfix.stamp_frame(self.room)
        self.fetch()
        recs, probs = records.load_all(self.room, "room")
        self.assertEqual(probs, [])
        self.assertEqual(roomgates.late_info(recs["frame"], recs["intake"], records.requirements_digest(self.room))["new_inputs"], 0)

    def test_a_visible_text_count_flags_a_page_built_by_javascript(self):
        res = self.fetch(run=Fake(pages={"https://vendor.invalid/pricing": "<html><body><script>load()</script><div id=app></div></body></html>"}))
        self.assertLess(res["visible"], snapshot.THIN_PAGE)
        self.assertGreater(self.fetch()["visible"], snapshot.THIN_PAGE)

    def test_a_non_200_or_a_failed_curl_or_a_binary_page_files_nothing(self):
        before = set(os.listdir(self.room / "inputs")) if (self.room / "inputs").exists() else set()
        for run in (Fake(status={"https://vendor.invalid/pricing": "404 "}), Fake(code=22),
                    Fake(pages={"https://vendor.invalid/pricing": b"%PDF-1.7\xff\xfe\x00\x01"}),
                    Fake(pages={"https://vendor.invalid/pricing": b""})):
            with self.assertRaises(snapshot.SnapshotError):
                self.fetch(run=run)
        after = set(os.listdir(self.room / "inputs")) if (self.room / "inputs").exists() else set()
        self.assertEqual(before, after)

    def test_a_page_over_the_size_cap_is_refused(self):
        with self.assertRaisesRegex(snapshot.SnapshotError, "too large"):
            self.fetch(run=Fake(pages={"https://vendor.invalid/pricing": "x" * (snapshot.MAX_BYTES + 1)}))

    def test_the_temporary_download_folder_is_removed(self):
        import tempfile
        before = {p for p in os.listdir(tempfile.gettempdir()) if p.startswith("bw-snap-")}
        self.fetch()
        with self.assertRaises(snapshot.SnapshotError):
            self.fetch(run=Fake(code=7))
        self.assertEqual({p for p in os.listdir(tempfile.gettempdir()) if p.startswith("bw-snap-")}, before)


class RefusalTests(SnapCase):
    def setUp(self):
        super().setUp()
        self.allow("vendor.invalid")

    def refused(self, url, **kw):
        run = kw.pop("run", None) or Fake()
        with self.assertRaises(snapshot.SnapshotError) as cm:
            self.fetch(url, run=run, **kw)
        self.assertEqual(run.calls, [], "curl must never run for a refused URL")
        return str(cm.exception)

    def test_every_url_rule_refuses_before_curl_runs(self):
        for u in ("http://vendor.invalid/p", "https://vendor.invalid/p?x=1", "https://user@vendor.invalid/p",
                  "https://other.invalid/p", "https://127.0.0.1/p", "https://vendor.invalid/[1-5]",
                  "https://vendor.invalid:8443/p", "https://vendor.invalid/" + "9f86d081884c7d659a2feaa0c55ad015"):
            self.assertIn("Next:", self.refused(u), u)

    def test_a_rebinding_name_is_refused_before_curl_runs(self):
        self.refused("https://vendor.invalid/p", resolver=lambda h, p: ["127.0.0.1"])
        self.refused("https://vendor.invalid/p", resolver=lambda h, p: [PUBLIC, "10.0.0.1"])

    def test_a_client_identifier_in_the_url_is_refused_and_never_logged(self):
        short = self.w.names["short"]
        msg = self.refused("https://vendor.invalid/%s" % short)
        self.assertNotIn(short, msg)
        self.assertNotIn(short, (self.room / "records" / "fetch-log.jsonl").read_text())
        self.refused("https://vendor.invalid/%s" % self.w.names["canary"])

    def test_a_refused_url_is_logged_as_a_rule_never_as_the_url(self):
        self.refused("https://vendor.invalid/p?secret=1")
        (entry,) = self.log()
        self.assertTrue(entry["outcome"].startswith("refused:"))
        self.assertNotIn("secret", json.dumps(entry))
        self.assertNotIn("url", entry)

    def test_a_scan_that_cannot_run_fails_closed(self):
        self.refused("https://vendor.invalid/p", names=None)

    def test_a_symlinked_log_is_not_followed_and_does_not_hide_the_refusal(self):
        d = self.room / "records"
        d.mkdir(exist_ok=True)
        real = self.tmp / "elsewhere.log"
        real.write_text("")
        (d / "fetch-log.jsonl").symlink_to(real)
        self.refused("https://vendor.invalid/p?x=1")
        self.assertEqual(real.read_text(), "")


class FetchCapTests(SnapCase):
    """Cold review, note 10: a session that holds room secrets could leak a few bits per fetch, so there is a cap per room per day."""

    def setUp(self):
        super().setUp()
        self.allow("vendor.invalid")

    def fill(self, n, day=None):
        d = self.room / "records"
        d.mkdir(exist_ok=True)
        day = day or clock.now_iso()[:10]  # the cap counts UTC days (snapshot._fetches_today), so the fixture must too
        with open(d / "fetch-log.jsonl", "a") as fh:
            for i in range(n):
                fh.write(json.dumps({"at": day + "T10:00:00Z", "person": "jacob", "url": "https://vendor.invalid/p%d" % i,
                                     "hop": 0, "outcome": "http 200"}) + "\n")

    def test_the_cap_refuses_before_curl_runs_and_says_how_to_go_on(self):
        self.fill(snapshot.MAX_FETCHES_PER_DAY)
        run = Fake()
        with self.assertRaisesRegex(snapshot.SnapshotError, "fetch limit.*Next:"):
            self.fetch(run=run)
        self.assertEqual(run.calls, [])

    def test_below_the_cap_it_goes_through_and_another_day_does_not_count(self):
        self.fill(snapshot.MAX_FETCHES_PER_DAY - 1)
        self.assertTrue(self.fetch()["id"].startswith("in_"))
        (self.room / "records" / "fetch-log.jsonl").unlink()
        self.fill(snapshot.MAX_FETCHES_PER_DAY * 2, day="2026-01-01")
        self.assertTrue(self.fetch()["id"].startswith("in_"))

    def test_refusals_that_never_reached_the_network_do_not_use_the_cap(self):
        for _ in range(snapshot.MAX_FETCHES_PER_DAY + 5):
            with self.assertRaises(snapshot.SnapshotError):
                self.fetch("https://vendor.invalid/p?x=1")
        self.assertTrue(self.fetch()["id"].startswith("in_"))


class RedirectTests(SnapCase):
    def setUp(self):
        super().setUp()
        self.allow("vendor.invalid", "docs.example-two.invalid")

    def test_a_same_site_redirect_is_followed_by_hand_and_the_final_url_is_recorded(self):
        run = Fake(status={"https://vendor.invalid/old": "301 https://www.vendor.invalid/new"})
        res = self.fetch("https://vendor.invalid/old", run=run)
        self.assertEqual(len(run.calls), 2)
        self.assertEqual(res["url"], "https://www.vendor.invalid/new")
        self.assertEqual(json.loads((self.room / "inputs" / "provenance" / (res["id"] + ".json")).read_text())["source_url"],
                         "https://www.vendor.invalid/new")

    def test_every_hop_is_resolved_and_checked_again(self):
        seen = []
        run = Fake(status={"https://vendor.invalid/old": "302 https://www.vendor.invalid/new"})

        def resolver(host, port):
            seen.append(host)
            return [PUBLIC]
        self.fetch("https://vendor.invalid/old", run=run, resolver=resolver)
        self.assertEqual(seen, ["vendor.invalid", "www.vendor.invalid"])

    def test_a_redirect_to_another_site_even_an_allowed_one_is_refused(self):
        run = Fake(status={"https://vendor.invalid/old": "301 https://docs.example-two.invalid/new"})
        with self.assertRaisesRegex(snapshot.SnapshotError, "leaves the site"):
            self.fetch("https://vendor.invalid/old", run=run)
        self.assertEqual(len(run.calls), 1)

    def test_a_redirect_to_a_private_name_or_a_query_is_refused(self):
        for loc in ("https://127.0.0.1/x", "https://vendor.invalid/x?leak=1", "http://vendor.invalid/x", "/relative"):
            run = Fake(status={"https://vendor.invalid/old": "301 " + loc})
            with self.assertRaises(snapshot.SnapshotError, msg=loc):
                self.fetch("https://vendor.invalid/old", run=run)

    def test_a_redirect_loop_stops_after_three_hops(self):
        run = Fake(status={"https://vendor.invalid/a": "301 https://vendor.invalid/b",
                           "https://vendor.invalid/b": "301 https://vendor.invalid/a"})
        with self.assertRaisesRegex(snapshot.SnapshotError, "too many redirects"):
            self.fetch("https://vendor.invalid/a", run=run)
        self.assertEqual(len(run.calls), snapshot.MAX_HOPS + 1)


class HumanCaptureTests(SnapCase):
    def provider(self):
        return {"rm_00000001": [self.w.names["alias"]], "rm_00000002": ["another client ltd", "other-client.invalid"]}

    def save(self, text, name="saved.html"):
        p = self.tmp / name
        p.write_text(text)
        return p

    def file(self, url="https://vendor.invalid/pricing", text=PAGE, name="saved.html"):
        return snapshot.file_human(self.room, url, self.save(text, name), person="jacob", aliases_provider=self.provider)

    def test_a_saved_page_is_filed_with_captured_human_and_its_url(self):
        res = self.file()
        rec = json.loads((self.room / "inputs" / "provenance" / (res["id"] + ".json")).read_text())
        self.assertEqual((rec["kind"], rec["captured"], rec["source_url"]), ("snapshot", "human", "https://vendor.invalid/pricing"))
        self.assertEqual(records.validate(self.room, "room"), [])

    def test_the_url_needs_no_allowlist_but_must_be_a_plain_https_address(self):
        self.file(url="https://anywhere.invalid/page")
        for bad in ("http://vendor.invalid/p", "https://vendor.invalid/p?x=1", "https://u@vendor.invalid/p", "vendor.invalid/p",
                    "https://vendor.invalid/p#x", "https://vendor.invalid/" + "a" * 300, "https://vendor.invalid/a b", ""):
            with self.assertRaises(snapshot.SnapshotError, msg=bad):
                self.file(url=bad)

    def test_the_light_intake_guards_still_apply(self):
        with self.assertRaises(Exception):
            self.file(name="CLAUDE.md")
        with self.assertRaises(Exception):
            self.file(text="This page belongs to another client ltd, a different room.")
        with self.assertRaises(Exception):
            snapshot.file_human(self.room, "https://vendor.invalid/p", self.save("x"), person="jacob", aliases_provider=None)

    def test_a_binary_file_is_refused(self):
        p = self.tmp / "p.pdf"
        p.write_bytes(b"%PDF\xff\xfe\x00")
        with self.assertRaises(Exception):
            snapshot.file_human(self.room, "https://vendor.invalid/p", p, person="jacob", aliases_provider=self.provider)


if __name__ == "__main__":
    unittest.main()
