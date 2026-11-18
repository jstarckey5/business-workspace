"""Spec 07b, T28: the URL rules of `engctl snapshot` (blueprint 6, each from a tested bypass). The URL rules protect the fetch;
they do not depend on the session having no web. Synthetic hosts only (`.invalid`)."""
import unittest

from bwlib import snapurl

ALLOW = ["vendor.invalid", "docs.example-two.invalid"]


def refuses(url, allow=ALLOW):
    try:
        snapurl.check(url, allow)
    except snapurl.UrlRefused as e:
        return str(e)
    return None


class ShapeTests(unittest.TestCase):
    def test_a_plain_https_url_on_an_allowed_domain_passes(self):
        p = snapurl.check("https://vendor.invalid/pricing", ALLOW)
        self.assertEqual((p.host, p.path), ("vendor.invalid", "/pricing"))

    def test_a_subdomain_of_an_allowed_domain_passes_but_a_suffix_lookalike_does_not(self):
        self.assertEqual(snapurl.check("https://www.vendor.invalid/a/b", ALLOW).host, "www.vendor.invalid")
        self.assertIsNotNone(refuses("https://evilvendor.invalid/"))
        self.assertIsNotNone(refuses("https://vendor.invalid.evil.invalid/"))
        self.assertIsNotNone(refuses("https://notvendor.invalid/"))

    def test_the_host_is_case_folded_and_the_bare_host_has_a_root_path(self):
        p = snapurl.check("https://VENDOR.invalid", ALLOW)
        self.assertEqual((p.host, p.path), ("vendor.invalid", "/"))

    def test_not_https_is_refused(self):
        for u in ("http://vendor.invalid/", "ftp://vendor.invalid/", "file:///etc/passwd", "//vendor.invalid/", "vendor.invalid/x",
                  "javascript:alert(1)", "HTTP://vendor.invalid/"):
            self.assertIsNotNone(refuses(u), u)

    def test_a_query_string_or_a_fragment_is_refused_whatever_it_holds(self):
        for u in ("https://vendor.invalid/p?x=1", "https://vendor.invalid/p?", "https://vendor.invalid/p#top",
                  "https://vendor.invalid/?q=client-name", "https://vendor.invalid/p#"):
            self.assertIn("query string or a fragment", refuses(u) or "", u)

    def test_userinfo_is_refused(self):
        for u in ("https://user@vendor.invalid/", "https://user:pw@vendor.invalid/", "https://vendor.invalid@evil.invalid/",
                  "https://@vendor.invalid/", "https://vendor.invalid:pw@evil.invalid/"):
            self.assertIsNotNone(refuses(u), u)

    def test_only_port_443_is_allowed(self):
        self.assertIsNone(refuses("https://vendor.invalid:443/x"))
        for u in ("https://vendor.invalid:8443/", "https://vendor.invalid:80/", "https://vendor.invalid:/", "https://vendor.invalid:0443/",
                  "https://vendor.invalid:443:443/"):
            self.assertIsNotNone(refuses(u), u)

    def test_curl_globs_and_other_shell_or_url_syntax_are_refused(self):
        """curl expands `[1-5]` and `{a,b}` into several requests unless it is run with -g, and these never belong in a URL."""
        for u in ("https://vendor.invalid/[1-5]", "https://vendor.invalid/{a,b}", "https://vendor.invalid/a*b",
                  "https://vendor.invalid/a b", "https://vendor.invalid/a\tb", "https://vendor.invalid/a\nb",
                  "https://vendor.invalid/a\\b", "https://vendor.invalid/a|b", "https://vendor.invalid/a;b",
                  "https://vendor.invalid/a'b", "https://vendor.invalid/a\"b", "https://vendor.invalid/a`b",
                  "https://vendor.invalid/a$b", "https://vendor.invalid/a<b", "https://vendor.invalid/a%2e%2e/b",
                  "https://vendor.invalid/%00", "https://[::1]/", "https://vendor.invalid/‮gnp.exe"):
            self.assertIsNotNone(refuses(u), repr(u))

    def test_a_path_that_climbs_is_refused(self):
        for u in ("https://vendor.invalid/../etc", "https://vendor.invalid/a/../b", "https://vendor.invalid/./a",
                  "https://vendor.invalid//a", "https://vendor.invalid/a//b"):
            self.assertIsNotNone(refuses(u), u)

    def test_a_leading_dash_cannot_become_a_curl_option(self):
        self.assertIsNotNone(refuses("-o /tmp/x https://vendor.invalid/"))
        self.assertIsNotNone(refuses("--config https://vendor.invalid/"))

    def test_length_caps(self):
        self.assertIsNotNone(refuses("https://vendor.invalid/" + "a" * 300))
        self.assertIsNotNone(refuses("https://vendor.invalid/" + "/".join(["a"] * 12)))
        self.assertIsNotNone(refuses("https://vendor.invalid/" + "a" * 70))
        self.assertIsNone(refuses("https://vendor.invalid/docs/getting-started-with-the-api"))

    def test_non_strings_are_refused(self):
        for u in (None, 3, b"https://vendor.invalid/", ["https://vendor.invalid/"]):
            self.assertIsNotNone(refuses(u))

    def test_the_message_never_contains_the_url(self):
        for u in ("https://vendor.invalid/p?secret-client-name", "https://secret-client-name.invalid/", "http://x/secret-client-name"):
            self.assertNotIn("secret-client-name", refuses(u))


class HostTests(unittest.TestCase):
    LOOPBACKS = ("127.0.0.1", "127.1", "127.0.1", "2130706433", "0x7f000001", "0x7f.0.0.1", "0177.0.0.1", "0177.0000.0000.0001",
                 "017700000001", "127.000.000.001", "0x7f.1", "localhost", "[::1]", "::1", "0.0.0.0", "0", "1.1.1.1", "8.8.8.8",
                 "127.0.0.1.", "localhost.", "foo.localhost", "vendor.invalid.localhost")

    def test_sixteen_and_more_loopback_and_numeric_spellings_are_refused_even_on_an_allowlist_that_names_them(self):
        self.assertGreaterEqual(len(self.LOOPBACKS), 16)
        for h in self.LOOPBACKS:
            self.assertIsNotNone(refuses("https://%s/" % h, allow=list(self.LOOPBACKS)), h)

    def test_hosts_that_are_not_plain_dns_names_are_refused(self):
        for h in ("vendor.invalid%2f", "vend%6fr.invalid", "vendör.invalid", "vendor.invalid。evil.invalid", "xn--vendr-bra.invalid",
                  "-vendor.invalid", "vendor-.invalid", "ven dor.invalid", "vendor..invalid", ".vendor.invalid", "vendor.invalid.",
                  "a" * 64 + ".invalid", "vendor.123", "vendor.in-valid1", "ven_dor.invalid", "vendor.i"):
            self.assertIsNotNone(refuses("https://%s/" % h, allow=[h.strip(".")]), h)

    def test_a_single_label_host_is_refused(self):
        self.assertIsNotNone(refuses("https://vendor/", allow=["vendor"]))

    def test_the_allowlist_must_hold_the_host(self):
        self.assertIsNotNone(refuses("https://vendor.invalid/", allow=[]))
        self.assertIsNotNone(refuses("https://vendor.invalid/", allow=None))
        self.assertIsNotNone(refuses("https://other.invalid/", allow=ALLOW))


class EntropyTests(unittest.TestCase):
    def test_a_token_that_could_carry_data_is_refused_in_a_path_or_a_host_label(self):
        for seg in ("bm90LXRoZS1zZWNyZXQtY2xpZW50", "9f86d081884c7d659a2feaa0c55ad015", "A1b2C3d4E5f6G7h8I9j0K1l2",
                    "c2VjcmV0LWNsaWVudC1uYW1l", "deadbeefdeadbeefdeadbeef"):
            self.assertIn("looks like data", refuses("https://vendor.invalid/%s" % seg) or "", seg)
            self.assertIn("looks like data", refuses("https://%s.vendor.invalid/" % seg) or "", seg)

    def test_ordinary_long_words_and_slugs_are_fine(self):
        for seg in ("getting-started-with-the-application-programming-interface", "pricing", "documentation-and-support",
                    "how-to-export-invoices-every-month", "terms-of-service-and-privacy-policy"):
            self.assertIsNone(refuses("https://vendor.invalid/%s" % seg) if len(seg) <= 60 else None, seg)

    def test_the_entropy_function_ranks_a_repeat_below_a_token(self):
        self.assertLess(snapurl.entropy("aaaaaaaaaaaaaaaa"), snapurl.entropy("9f86d081884c7d65"))
        self.assertEqual(snapurl.entropy(""), 0.0)


class AddressTests(unittest.TestCase):
    def test_global_addresses_pass_and_everything_special_is_refused(self):
        self.assertTrue(snapurl.is_global("93.184.216.34"))
        self.assertTrue(snapurl.is_global("2606:2800:220:1:248:1893:25c8:1946"))
        for ip in ("127.0.0.1", "127.255.255.254", "10.0.0.1", "172.16.0.1", "172.31.255.255", "192.168.1.1", "169.254.169.254",
                   "100.64.0.1", "100.127.255.254",              # CGNAT and a Tailscale tailnet
                   "0.0.0.0", "0.1.2.3", "224.0.0.1", "239.255.255.255", "255.255.255.255", "240.0.0.1", "192.0.0.1",
                   "192.0.2.1", "198.51.100.1", "203.0.113.1", "198.18.0.1", "192.88.99.1",
                   "::", "::1", "fe80::1", "fc00::1", "fd12:3456::1", "ff02::1", "2001:db8::1",
                   "64:ff9b::7f00:1", "64:ff9b::808:808", "64:ff9b:1::1",       # NAT64
                   "2002:7f00:1::", "2002:0808:0808::1",                          # 6to4
                   "2001:0:4136:e378:8000:63bf:3fff:fdd2",                        # Teredo
                   "::ffff:127.0.0.1", "::ffff:7f00:1", "::ffff:10.0.0.1", "::ffff:8.8.8.8",   # v4-mapped (even a public one)
                   "::127.0.0.1", "not an address", "", "1.2.3", "1.2.3.4.5", "999.1.1.1"):
            self.assertFalse(snapurl.is_global(ip), ip)

    def test_a_scoped_or_bracketed_spelling_is_not_an_address(self):
        for ip in ("fe80::1%lo0", "[::1]", " 8.8.8.8", "8.8.8.8 ", "8.8.8.8\n"):
            self.assertFalse(snapurl.is_global(ip), repr(ip))


class ResolveTests(unittest.TestCase):
    def test_resolution_happens_once_and_every_address_must_be_global(self):
        calls = []

        def resolver(host, port):
            calls.append((host, port))
            return ["93.184.216.34", "2606:2800:220:1:248:1893:25c8:1946"]
        self.assertEqual(snapurl.resolve("vendor.invalid", resolver), "93.184.216.34")
        self.assertEqual(calls, [("vendor.invalid", 443)])

    def test_a_rebinding_name_is_refused_when_any_answer_is_private(self):
        for answers in (["127.0.0.1"], ["93.184.216.34", "127.0.0.1"], ["10.0.0.5", "93.184.216.34"], ["100.64.1.1"],
                        ["::1"], ["64:ff9b::7f00:1"], ["::ffff:127.0.0.1"]):
            with self.assertRaises(snapurl.UrlRefused, msg=str(answers)):
                snapurl.resolve("vendor.invalid", lambda h, p, a=answers: a)

    def test_no_answer_or_a_failing_resolver_is_a_refusal(self):
        with self.assertRaises(snapurl.UrlRefused):
            snapurl.resolve("vendor.invalid", lambda h, p: [])

        def boom(h, p):
            raise OSError("no such host")
        with self.assertRaises(snapurl.UrlRefused):
            snapurl.resolve("vendor.invalid", boom)

    def test_a_malformed_answer_is_a_refusal(self):
        with self.assertRaises(snapurl.UrlRefused):
            snapurl.resolve("vendor.invalid", lambda h, p: [None])


class CurlTests(unittest.TestCase):
    def argv(self, ip="93.184.216.34"):
        return snapurl.curl_argv("/usr/bin/curl", "vendor.invalid", ip, "https://vendor.invalid/pricing", "/tmp/out", 2_000_000, 30)

    def test_the_command_carries_every_protection(self):
        a = self.argv()
        self.assertEqual(a[0], "/usr/bin/curl")
        self.assertEqual(a[1], "-q")                       # no ~/.curlrc
        for flag in ("-g", "--noproxy", "--max-filesize", "--max-time"):
            self.assertIn(flag, a)
        pairs = dict(zip(a, a[1:]))
        self.assertEqual(pairs["--proto"], "=https")
        self.assertEqual(pairs["--proto-redir"], "=https")
        self.assertEqual(pairs["--max-redirs"], "0")
        self.assertEqual(pairs["--noproxy"], "*")
        self.assertEqual(pairs["--resolve"], "vendor.invalid:443:93.184.216.34")      # connects ONLY to the resolved address
        self.assertEqual(pairs["--url"], "https://vendor.invalid/pricing")
        self.assertEqual(pairs["--max-filesize"], "2000000")

    def test_an_ipv6_address_is_bracketed_for_resolve(self):
        pairs = dict(zip(self.argv("2606:2800:220:1:248:1893:25c8:1946"), self.argv("2606:2800:220:1:248:1893:25c8:1946")[1:]))
        self.assertEqual(pairs["--resolve"], "vendor.invalid:443:[2606:2800:220:1:248:1893:25c8:1946]")

    def test_the_argument_list_is_a_list_never_a_shell_string(self):
        self.assertIsInstance(self.argv(), list)
        self.assertTrue(all(isinstance(x, str) for x in self.argv()))


class RedirectTests(unittest.TestCase):
    def test_a_hop_must_pass_every_rule_and_stay_on_the_same_registrable_domain(self):
        ok = snapurl.check_redirect("https://vendor.invalid/a", "https://www.vendor.invalid/b", ALLOW)
        self.assertEqual(ok.host, "www.vendor.invalid")
        for target in ("https://docs.example-two.invalid/b",        # an allowed domain, but a different site
                       "http://vendor.invalid/b", "https://vendor.invalid/b?x=1", "https://evil.invalid/b", "https://127.0.0.1/b",
                       "https://vendor.invalid:8443/b", "/relative/path", "//evil.invalid/b", "https://user@vendor.invalid/b"):
            with self.assertRaises(snapurl.UrlRefused, msg=target):
                snapurl.check_redirect("https://vendor.invalid/a", target, ALLOW)

    def test_the_registrable_domain_uses_a_suffix_list_not_a_string_suffix(self):
        self.assertEqual(snapurl.registrable("www.vendor.invalid"), "vendor.invalid")
        self.assertEqual(snapurl.registrable("a.b.shop.co.uk"), "shop.co.uk")
        self.assertEqual(snapurl.registrable("shop.co.uk"), "shop.co.uk")
        self.assertNotEqual(snapurl.registrable("a.co.uk"), snapurl.registrable("b.co.uk"))
        self.assertEqual(snapurl.registrable("x.y.com.au"), "y.com.au")
        self.assertNotEqual(snapurl.registrable("evil.github.io"), snapurl.registrable("good.github.io"))


class IdentifierTests(unittest.TestCase):
    NAMES = ["Praxis 7f3a Ltd", "praxis7f3a", "praxis-7f3a.invalid", "zx-canary-91ab"]

    def test_a_client_identifier_in_the_url_is_refused_in_every_spelling(self):
        for u in ("https://vendor.invalid/praxis7f3a", "https://vendor.invalid/Praxis-7f3a-Ltd", "https://vendor.invalid/praxis_7f3a",
                  "https://praxis7f3a.vendor.invalid/", "https://vendor.invalid/zx-canary-91ab",
                  "https://vendor.invalid/ZX-CANARY-91AB/page", "https://vendor.invalid/praxis-7f3a-ltd-pricing"):
            with self.assertRaises(snapurl.UrlRefused, msg=u):
                snapurl.scan_identifiers(u, self.NAMES)

    def test_a_clean_url_passes_and_the_message_names_no_identifier(self):
        snapurl.scan_identifiers("https://vendor.invalid/pricing", self.NAMES)
        try:
            snapurl.scan_identifiers("https://vendor.invalid/praxis7f3a", self.NAMES)
        except snapurl.UrlRefused as e:
            self.assertNotIn("praxis7f3a", str(e))

    def test_a_very_short_alias_only_matches_a_whole_segment(self):
        snapurl.scan_identifiers("https://vendor.invalid/about-the-app", ["ab"])
        with self.assertRaises(snapurl.UrlRefused):
            snapurl.scan_identifiers("https://vendor.invalid/ab/pricing", ["ab"])

    def test_an_unusable_name_list_fails_closed(self):
        for bad in (None, "x", [3], [None]):
            with self.assertRaises(snapurl.UrlRefused):
                snapurl.scan_identifiers("https://vendor.invalid/pricing", bad)


if __name__ == "__main__":
    unittest.main()
