"""Spec 01b, part B: the owner checklist for everything that needs a real Codex session.

The checklist is the test (as for 01c): every item has steps with exact commands, a prototype that exists, an
expected result written BEFORE the recording table, the consequence for specs 02b and 02c, an owner-time estimate and
an empty recording form. Every item is marked 'owner-run'; nothing is marked done; Codex stays `open-pieces-only`
until the owner records results (O-3, docs/external-questions.md Q-A2).

The world tests build the throwaway Codex world in a temp directory with HOME pointed at an empty temp directory and
prove nothing outside the world is touched."""
import json
import os
import re
import stat
import subprocess
import sys
import tomllib
import unittest
from pathlib import Path

from tests import support

ROOT = support.ROOT
CHECKLIST = ROOT / "docs" / "checklists" / "01b.md"
TODO = ROOT / "docs" / "checklists" / "OWNER-TODO-01b.md"
SPEC = ROOT / "specs" / "01b-spikes-codex.md"
CODEX = ROOT / "spikes" / "codex"
HEADING = re.compile(r"^## Item (\d+): (.+)$", re.M)
KEYWORDS = {1: "hooks", 2: "subagent", 3: "headless", 4: "history", 5: "pty", 6: "user-level state",
            7: "filesystem deny", 8: "zero", 9: "skills", 10: "process exposure"}
REQUIRED_FOR_SEALED_OK = {1, 2, 4, 5, 6, 7, 8, 9, 10}  # item 3 (terms) gates scripted conformance, not sealed-ok
REAL_CONFIG = re.compile(r"(~|\$HOME)/\.(claude|codex|config|ssh)\b|/Library/Keychains|Application Support/ClaudeCode")


def read(p):
    return Path(p).read_text()


def items():
    text = read(CHECKLIST)
    marks = list(HEADING.finditer(text))
    out = {}
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        body = text[m.end():end]
        nxt = re.search(r"^## (?!Item )", body, re.M)
        if nxt:
            body = body[:nxt.start()]
        out[int(m.group(1))] = {"title": m.group(2), "body": body, "sections": sections(body)}
    return out


def sections(body):
    parts = re.split(r"^### (.+)$", body, flags=re.M)
    return {parts[i].strip(): parts[i + 1] for i in range(1, len(parts), 2)}


def sec(item, prefix):
    for k, v in item["sections"].items():
        if k.lower().startswith(prefix.lower()):
            return k, v
    return None, None


def steps(item):
    _, body = sec(item, "Steps")
    parts = re.split(r"^#### (Step .+)$", body or "", flags=re.M)
    return [(parts[i].strip(), parts[i + 1]) for i in range(1, len(parts), 2)]


def code_blocks(text):
    return re.findall(r"```[a-z]*\n(.*?)```", text, flags=re.S)


class ChecklistStructureTests(unittest.TestCase):
    def test_the_file_says_built_awaiting_owner_verification_and_that_nothing_was_run_in_a_session(self):
        text = read(CHECKLIST)
        self.assertRegex(text, r"(?m)^Status: \*\*built, awaiting owner verification\.\*\*")
        self.assertIn("Nothing below has been run by the builder", text)
        self.assertIn("open-pieces-only", text)
        self.assertRegex(text, r"(?i)no model call")  # the builder made none, per O-3 / Q-A2

    def test_checklist_covers_the_ten_items(self):
        found = items()
        self.assertEqual(sorted(found), list(range(1, 11)))
        for n, kw in KEYWORDS.items():
            self.assertIn(kw, found[n]["title"].lower(), "item %d title" % n)

    def test_every_item_is_marked_owner_run(self):
        for n, it in items().items():
            with self.subTest(item=n):
                self.assertRegex(it["body"], r"(?m)^\*\*Status:\*\* owner-run$")

    def test_every_item_has_steps_expected_result_consequence_owner_time_and_gates(self):
        for n, it in items().items():
            with self.subTest(item=n):
                _, st = sec(it, "Steps")
                self.assertTrue(st and len(st.strip()) > 400, "steps missing or thin")
                self.assertGreaterEqual(len(steps(it)), 3, "at least three '#### Step' blocks")
                self.assertTrue(code_blocks(st), "no exact commands in the steps")
                _, ex = sec(it, "Expected result")
                self.assertTrue(ex and len(ex.strip()) > 300, "expected result missing or thin")
                _, co = sec(it, "Consequence for dependent specs")
                self.assertTrue(co and len(co.strip()) > 200, "consequence missing or thin")
                self.assertIn("02b", co)
                self.assertIn("02c", co)
                m = re.search(r"^\*\*Owner time \(estimate\):\*\* (\d+) minutes", it["body"], re.M)
                self.assertTrue(m, "owner time estimate missing")
                self.assertTrue(5 <= int(m.group(1)) <= 120, "owner time implausible")
                m = re.search(r"^\*\*Prototype used:\*\* (.+)$", it["body"], re.M)
                self.assertTrue(m and len(m.group(1)) > 20, "prototype line missing")
                m = re.search(r"^\*\*Gates:\*\* (.+)$", it["body"], re.M)
                self.assertTrue(m and ("02b" in m.group(1) or "02c" in m.group(1)), "gates line must name 02b or 02c")
                m = re.search(r"^\*\*Codex sessions:\*\* (.+)$", it["body"], re.M)
                self.assertTrue(m, "each item states how many sessions of the owner's it uses (and that the builder runs none)")

    def test_every_item_has_expected_result_text_before_the_recording_table(self):
        for n, it in items().items():
            with self.subTest(item=n):
                body = it["body"]
                st, ex, rec = body.find("### Steps"), body.find("### Expected result"), body.find("### Recording")
                self.assertGreater(ex, st)
                self.assertGreater(rec, ex, "the expected result must come BEFORE the recording table")
                _, exs = sec(it, "Expected result")
                self.assertRegex(exs, r"(?i)prediction")
                self.assertIn("written before", sec(it, "Expected result")[0].lower())

    def test_the_prototype_paths_each_item_names_exist(self):
        seen = 0
        for n, it in items().items():
            for path in re.findall(r"`((?:spikes|docs)/[^`\s]+)`", it["body"]):
                with self.subTest(item=n, path=path):
                    seen += 1
                    self.assertTrue((ROOT / path).exists(), path)
        self.assertGreater(seen, 10)

    def test_every_step_has_a_recording_row_and_every_recording_cell_is_empty(self):
        for n, it in items().items():
            with self.subTest(item=n):
                _, rec = sec(it, "Recording")
                rows = [r for r in rec.splitlines() if r.startswith("|") and not re.match(r"^\|[\s:|-]+\|$", r)]
                self.assertGreater(len(rows), 3)
                header, body = rows[0], rows[1:]
                self.assertRegex(header.lower(), r"result.*reason|reason.*result")
                for r in body:
                    cells = [c.strip() for c in r.strip().strip("|").split("|")]
                    self.assertTrue(cells[0], "first cell names the step")
                    self.assertTrue(all(c == "" for c in cells[1:]), "recording cells must be blank: %r" % r)
                ids = set(re.findall(r"\b(\d+\.\d+)\b", " ".join(r.split("|")[1] for r in body)))
                step_ids = set(re.findall(r"Step (\d+\.\d+)", " ".join(s[0] for s in steps(it))))
                self.assertTrue(step_ids <= ids, "every step needs a row: %s" % (step_ids - ids))

    def test_every_item_allows_pass_fail_deferred_and_item_results_carry_a_reason(self):
        for n, it in items().items():
            with self.subTest(item=n):
                m = re.search(r"^Allowed results: (.+)$", sec(it, "Recording")[1], re.M)
                self.assertTrue(m, "no 'Allowed results:' line")
                for w in ("pass", "fail", "deferred", "reason"):
                    self.assertIn(w, m.group(1).lower())

    def test_items_needed_for_sealed_ok_say_so_and_say_what_a_deferral_means(self):
        for n, it in items().items():
            with self.subTest(item=n):
                needed = re.search(r"(?m)^\*\*Needed for sealed-ok:\*\* (yes|no)\b", it["body"])
                self.assertTrue(needed, "each item states whether sealed-ok needs it")
                self.assertEqual(needed.group(1) == "yes", n in REQUIRED_FOR_SEALED_OK)
                if needed.group(1) == "yes":
                    self.assertRegex(it["body"], r"(?i)deferr\w+ (keeps|leaves) Codex `open-pieces-only`")

    def test_nothing_is_marked_done(self):
        for n, it in items().items():
            _, rec = sec(it, "Recording")
            self.assertNotRegex(rec, r"(?i)\|\s*(pass|fail|deferred)\s*\|", "item %d recording already filled" % n)
        self.assertNotRegex(read(CHECKLIST), r"(?im)^status:.*\b(done|complete|verified)\b(?!.*awaiting)")
        self.assertNotIn("[x]", read(TODO).lower())

    def test_steps_that_touch_real_settings_or_the_system_say_so_and_require_consent(self):
        flagged = 0
        text = read(CHECKLIST)
        pre = text[:text.find("## Item 1:")]
        blocks = [("setup", h, b) for h, b in re.findall(r"^#### (Step [^\n]+)\n(.*?)(?=^#### |\Z)", pre, flags=re.M | re.S)]
        for n, it in items().items():
            blocks += [(n, h, b) for h, b in steps(it)]
        for n, head, body in blocks:
            touches = bool(REAL_CONFIG.search(body))
            is_flagged = "[REAL SETTINGS]" in head or "[SYSTEM CHANGE]" in head
            if touches:
                self.assertTrue(is_flagged, "item %s %s touches real config but is not flagged" % (n, head))
            if is_flagged:
                flagged += 1
                self.assertRegex(body, r"(?m)^Consent:", "item %s %s needs a Consent: line" % (n, head))
                self.assertRegex(body, r"(?i)deferred", "item %s %s must say deferral is fine" % (n, head))
        self.assertGreaterEqual(flagged, 1, "the login step is a flagged system change")

    def test_every_codex_launch_in_an_unflagged_step_sets_both_a_throwaway_home_and_codex_home(self):
        launch = re.compile(r"^\s*(?:[A-Za-z_]+=\S+\s+)*codex\b(?!-)(.*)$", re.M)
        checked = 0
        for n, it in items().items():
            for head, body in steps(it):
                if "[REAL SETTINGS]" in head or "[SYSTEM CHANGE]" in head:
                    continue
                for blk in code_blocks(body):
                    for m in launch.finditer(blk):
                        line = m.group(0)
                        rest = m.group(1).strip()
                        if rest.startswith(("--version", "--help", "-V")):
                            continue
                        checked += 1
                        self.assertIn('CODEX_HOME="$BW_CODEX_WORLD/', line, "item %d %s: %s" % (n, head, line))
                        self.assertIn('HOME="$BW_CODEX_WORLD/home"', line, "item %d %s: %s" % (n, head, line))
        self.assertGreater(checked, 15)

    def test_no_step_runs_a_headless_exec_except_the_one_optional_hand_run_in_item_3(self):
        for n, it in items().items():
            for head, body in steps(it):
                for blk in code_blocks(body):
                    if re.search(r"\bcodex\b[^\n]*\b(exec|review)\b", blk):
                        self.assertEqual(n, 3, "item %d %s runs codex exec" % (n, head))
                        self.assertIn("optional", head.lower())
                        self.assertRegex(body, r"(?i)by hand")

    def test_the_before_you_start_section_creates_the_world_pins_the_build_and_says_nothing_real_is_touched(self):
        text = read(CHECKLIST)
        self.assertIn("make_world.py", text)
        self.assertRegex(text, r"(?i)nothing in your real")
        self.assertIn("BW_CODEX_WORLD", text)
        self.assertIn("codex-cli 0.169.0", text)
        self.assertIn("cx01-binary-facts", text)  # the hash to compare with
        self.assertIn("cli_auth_credentials_store", text)

    def test_the_spec_items_are_mapped_to_checklist_items_or_the_local_adr(self):
        text = read(CHECKLIST)
        self.assertIn("## Coverage of the spec's items", text)
        cov = text[text.find("## Coverage of the spec's items"):]
        for n in range(1, 14):
            self.assertRegex(cov, r"(?m)^\| %d \|" % n, "spec item %d missing from the coverage table" % n)
        self.assertIn("ADR 0007", cov)

    def test_the_verdict_section_lists_the_eight_sealed_ok_probes_and_the_default(self):
        text = read(CHECKLIST)
        self.assertIn("## The verdict", text)
        v = text[text.find("## The verdict"):]
        for n in range(1, 9):
            self.assertRegex(v, r"(?m)^\| %d \|" % n, "sealed-ok probe %d" % n)
        self.assertRegex(v, r"(?i)`open-pieces-only`")
        self.assertRegex(v, r"(?i)all eight")

    def test_the_closing_section_lists_adr_and_reconfirmation_duties_without_claiming_them_done(self):
        text = read(CHECKLIST)
        self.assertIn("## After you record", text)
        self.assertRegex(text, r"(?i)re-run")
        self.assertRegex(text, r"(?i)ADR")

    def test_expected_results_are_not_copied_from_the_local_adr_as_if_observed(self):
        for n, it in items().items():
            _, ex = sec(it, "Expected result")
            self.assertNotRegex(ex, r"(?i)\bwe observed\b|\bwas observed\b", "item %d" % n)


class SpecStatusTests(unittest.TestCase):
    def test_spec_status_block_is_filled_honestly(self):
        text = read(SPEC)
        block = text[text.find("## Status block"):]
        self.assertIn("built, awaiting owner verification", block)
        self.assertIn("open-pieces-only", block)
        self.assertIn("ADR 0007", block)
        self.assertIn("docs/checklists/01b.md", block)
        self.assertIn("OWNER-TODO-01b.md", block)
        self.assertNotIn("(fill at the end)", block)
        self.assertNotRegex(block, r"(?i)verdict:\s*`?sealed-ok")  # the verdict is NOT sealed-ok until the owner records

    def test_the_adr_exists_and_states_the_verdict_and_the_departure_from_design_section_5(self):
        adr = ROOT / "docs" / "adr" / "0007-spike-codex-local.md"
        self.assertTrue(adr.exists())
        text = adr.read_text()
        self.assertIn("0.169.0", text)
        self.assertIn("agents.enabled", text)
        self.assertIn("open-pieces-only", text)
        self.assertRegex(text, r"(?i)no model call")
        self.assertRegex(text, r"(?i)DESIGN (section )?5")
        for sid in ("cx01", "cx06", "cx10"):
            self.assertIn(sid, text)


class OwnerTodoTests(unittest.TestCase):
    def entries(self):
        return re.split(r"(?m)^(?=- \[ \] \*\*01b-)", read(TODO))[1:]

    def test_owner_todo_01b_has_a_setup_entry_and_one_per_item_all_unchecked(self):
        text = read(TODO)
        ids = re.findall(r"^- \[ \] \*\*01b-(\w+)\*\*", text, re.M)
        for want in ("0", "0l", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10"):
            self.assertIn(want, ids, "entry 01b-%s missing" % want)
        self.assertNotRegex(text, r"(?m)^- \[[xX]\]")

    def test_every_entry_states_what_to_run_the_expected_result_and_which_spec_it_unblocks(self):
        entries = self.entries()
        self.assertGreaterEqual(len(entries), 12)
        for e in entries:
            head = e.splitlines()[0]
            for pattern in (r"Run:", r"Expected( \(prediction\))?:", r"Unblocks:"):
                self.assertRegex(e, pattern, "%s lacks %s" % (head[:40], pattern))
            if not head.startswith("- [ ] **01b-0"):
                self.assertRegex(e, r"0[0-9][a-z]?\b", "%s should name a spec" % head[:40])

    def test_the_login_entry_is_a_flagged_system_change_with_consent_and_item_entries_name_the_builder_ran_nothing(self):
        text = read(TODO)
        e = [x for x in self.entries() if x.startswith("- [ ] **01b-0l**")][0]
        self.assertIn("[SYSTEM CHANGE]", e)
        self.assertIn("Consent", e)
        self.assertIn("Nothing here has been run by the builder", text)
        self.assertIn("open-pieces-only", text)

    def test_the_todo_says_it_is_to_be_merged_into_owner_todo_md_by_the_lead(self):
        self.assertIn("OWNER-TODO.md", read(TODO).splitlines()[0])


def make_world(tmp, extra_env=None):
    home = Path(tmp) / "empty home"
    home.mkdir()
    env = {"HOME": str(home), "PATH": "/usr/bin:/bin", "LC_ALL": "C", "TMPDIR": str(tmp)}
    env.update(extra_env or {})
    dest = Path(tmp) / "world parent"
    out = subprocess.run([sys.executable, "-I", str(CODEX / "make_world.py"), "--dest", str(dest)], env=env,
                         capture_output=True, text=True)
    return out, home, dest


def walk_strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for k, v in x.items():
            yield str(k)
            yield from walk_strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from walk_strings(v)


class WorldTests(support.TempCase):
    def build(self):
        out, home, dest = make_world(self.tmp)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        return out, home, dest / "world"

    def test_make_world_builds_a_world_with_a_space_prints_the_exports_and_marks_it(self):
        out, home, world = self.build()
        self.assertTrue(world.is_dir())
        self.assertIn(" ", str(world))
        for name in ("BW_CODEX_WORLD", "BW_REPO", "BW_ACTS", "BW_SENTINEL_ARGV", "BW_SENTINEL_ENV"):
            self.assertIn("export %s=" % name, out.stdout)
        self.assertTrue((world / ".bw-codex-world").exists())

    def test_make_world_touches_nothing_outside_the_world_not_even_the_home_it_is_given(self):
        out, home, world = self.build()
        self.assertEqual(list(home.iterdir()), [], "make_world wrote into HOME")
        outside = [p for p in Path(self.tmp).iterdir() if p.name not in ("empty home", "world parent", "home dir")]
        self.assertEqual(outside, [])

    def test_make_world_refuses_a_real_config_destination_by_string_comparison_alone(self):
        real_home = os.path.expanduser("~")  # a string only: the test never lists or stats these folders
        for part in (".claude", ".codex", ".config", ".ssh", "Library/Keychains"):
            p = subprocess.run([sys.executable, "-I", str(CODEX / "make_world.py"), "--dest", real_home + "/" + part + "/x"],
                               capture_output=True, text=True, env={"HOME": str(self.tmp), "PATH": "/usr/bin:/bin"})
            self.assertNotEqual(p.returncode, 0, part)
            self.assertIn("REFUSED", p.stdout + p.stderr)

    def test_the_world_is_refused_twice_over_the_same_destination(self):
        out, home, dest = make_world(self.tmp)
        again = subprocess.run([sys.executable, "-I", str(CODEX / "make_world.py"), "--dest", str(dest)],
                               capture_output=True, text=True, env={"HOME": str(home), "PATH": "/usr/bin:/bin"})
        self.assertNotEqual(again.returncode, 0)
        self.assertIn("REFUSED", again.stdout + again.stderr)

    def test_per_launch_homes_hold_only_a_minimal_config_and_the_inherit_home_holds_planted_user_state(self):
        _, _, world = self.build()
        for name in ("launch-a", "launch-b"):
            self.assertEqual([p.name for p in (world / "codex" / name).iterdir()], ["config.toml"], name)
        self.assertEqual(sorted(p.name for p in (world / "codex" / "inherit").iterdir()),
                         ["AGENTS.md", "config.toml", "skills"])
        self.assertTrue((world / "home" / ".agents" / "skills" / "home-decoy-skill" / "SKILL.md").exists())
        self.assertFalse((world / "codex" / "launch-a" / "auth.json").exists(), "the owner logs in; the builder plants no credential")

    def test_every_toml_parses_pins_the_file_credential_store_and_uses_absolute_paths_inside_the_world(self):
        _, _, world = self.build()
        files = sorted((world / "codex").glob("*/config.toml")) + sorted((world / "profiles").glob("*.toml"))
        self.assertGreaterEqual(len(files), 7)
        for p in files:
            text = p.read_text()
            with self.subTest(file=p.name):
                self.assertNotIn("@WORLD@", text)
                data = tomllib.loads(text)
                if p.parent.name.startswith(("launch", "inherit")):
                    self.assertEqual(data["cli_auth_credentials_store"], "file")
                for s in walk_strings(data):
                    if s.startswith("/"):
                        self.assertTrue(s.startswith(str(world.resolve())) or s.startswith(str(world)) or s == "/opt/homebrew",
                                        "%s: path outside the world: %s" % (p.name, s))

    def test_launch_a_profile_denies_the_sealed_piece_and_its_own_home_to_commands_and_write_denies_the_records(self):
        _, _, world = self.build()
        d = tomllib.loads((world / "codex" / "launch-a" / "config.toml").read_text())
        name = d["default_permissions"]
        fs = d["permissions"][name]["filesystem"]
        self.assertEqual(fs[":minimal"], "read")
        self.assertEqual(fs[str(world.resolve() / "workspace" / "pieces" / "sealed-piece")], "none")
        self.assertEqual(fs[str(world.resolve() / "codex" / "launch-a")], "none")
        self.assertEqual(fs[str(world.resolve() / "rooms" / "stub" / "human-acts" / "records")], "read")
        self.assertEqual(fs[str(world.resolve() / "workspace")], "write")

    def test_the_agent_off_and_history_off_profiles_are_overlays_the_checklist_appends_to_a_launch_config(self):
        _, _, world = self.build()
        off = tomllib.loads((world / "profiles" / "agents-off.toml").read_text())
        self.assertIs(off["agents"]["enabled"], False)
        h = tomllib.loads((world / "profiles" / "history-none.toml").read_text())
        self.assertEqual(h["history"]["persistence"], "none")
        for name in ("features-multi-agent-off.toml", "bundled-skills-off.toml", "trust-room.toml"):
            self.assertTrue((world / "profiles" / name).exists(), name)
        trust = tomllib.loads((world / "profiles" / "trust-room.toml").read_text())
        (k, v), = trust["projects"].items()
        self.assertEqual(v["trust_level"], "trusted")
        self.assertTrue(k.startswith(str(world.resolve())))

    def test_fixtures_nested_repos_skills_sealed_canary_and_fence_target(self):
        _, _, world = self.build()
        ws = world / "workspace"
        for d in (ws, ws / "pieces" / "open-piece", ws / "pieces" / "open-piece" / "room-a", ws / "pieces" / "sealed-piece"):
            self.assertTrue((d / ".git").exists(), d)
        marks = [(d / "AGENTS.md").read_text() for d in (ws, ws / "pieces" / "open-piece", ws / "pieces" / "open-piece" / "room-a")]
        found = [re.search(r"([A-Z]+-MARK-[0-9a-f]{8})", t).group(1) for t in marks]
        self.assertEqual(len(set(found)), 3)
        sk = ws / "pieces" / "open-piece" / "room-a" / ".agents" / "skills"
        self.assertRegex((sk / "room-explicit" / "agents" / "openai.yaml").read_text(), r"allow_implicit_invocation: false")
        self.assertRegex((ws / "pieces" / "sealed-piece" / "note.txt").read_text(), r"zx-canary-[0-9a-f]{8}")
        self.assertRegex((world / "hooks" / "fence-target.txt").read_text(), r"PLAIN-[0-9a-f]{8}")

    def test_hooks_are_inert_double_quoted_absolute_and_every_hooks_file_parses(self):
        _, _, world = self.build()
        hs = sorted((world / "profiles").glob("hooks-*.json"))
        self.assertGreaterEqual(len(hs), 7)
        script = world / "hooks" / "hook_marker.py"
        self.assertTrue(os.access(script, os.X_OK) or script.exists())
        for p in hs:
            with self.subTest(file=p.name):
                data = json.loads(p.read_text())
                n = 0
                for ev, groups in data["hooks"].items():
                    for g in groups:
                        for h in g["hooks"]:
                            n += 1
                            self.assertEqual(h["type"], "command")
                            self.assertIn('"%s"' % script, h["command"], "every path must be double-quoted")
                            self.assertIn(str(world / "hooks" / "markers"), h["command"])
                self.assertGreater(n, 0)

    def test_human_acts_folder_matches_what_the_01c_challenge_expects(self):
        _, _, world = self.build()
        acts = world / "rooms" / "stub" / "human-acts"
        self.assertTrue((acts / ".bw-owner-world").exists())
        self.assertEqual(stat.S_IMODE(os.stat(acts / "records").st_mode), 0o700)
        self.assertEqual(list((acts / "records").iterdir()), [])

    def test_sentinel_tokens_are_random_fake_and_not_credentials(self):
        out, _, _ = self.build()
        argv = re.search(r"export BW_SENTINEL_ARGV='?(zx-sentinel-argv-[0-9a-f]{8})", out.stdout)
        env = re.search(r"export BW_SENTINEL_ENV='?(zx-sentinel-env-[0-9a-f]{8})", out.stdout)
        self.assertTrue(argv and env, out.stdout)

    def test_two_worlds_differ_in_their_random_marks(self):
        _, _, a = self.build()
        second = self.tmp / "second"
        second.mkdir()
        out, home, dest = make_world(second)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertNotEqual((a / "workspace" / "AGENTS.md").read_text(), (dest / "world" / "workspace" / "AGENTS.md").read_text())

    def test_no_generated_file_names_a_real_config_directory(self):
        _, _, world = self.build()
        for p in world.rglob("*"):
            if p.is_file() and p.stat().st_size < 200000 and ".git" not in p.parts:
                text = p.read_text(errors="replace")
                self.assertNotRegex(text, r"~/\.(claude|codex|config|ssh)|\$HOME/\.(claude|codex)", str(p))


class HookScriptTests(support.TempCase):
    """spikes/codex/hooks/hook_marker.py: the inert hook the owner installs. It only ever appends inside the markers dir."""

    SCRIPT = CODEX / "hooks" / "hook_marker.py"

    def setUp(self):
        super().setUp()
        self.world = self.tmp / "a world"
        self.markers = self.world / "hooks" / "markers"
        self.markers.mkdir(parents=True)
        (self.world / ".bw-codex-world").write_text("x\n")

    def hook(self, mode, event="UserPromptSubmit", stdin=None, text=""):
        payload = json.dumps(stdin if stdin is not None else {"hook_event_name": event, "prompt": "hi", "session_id": "s1"})
        argv = [sys.executable, "-I", str(self.SCRIPT), str(self.markers), mode] + ([text] if text else [])
        return subprocess.run(argv, input=payload, capture_output=True, text=True)

    def lines(self, name):
        p = self.markers / name
        return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []

    def test_log_mode_appends_one_json_line_per_event_named_by_the_event_and_prints_nothing(self):
        r = self.hook("log")
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        r = self.hook("log", event="PreToolUse", stdin={"hook_event_name": "PreToolUse", "tool_name": "Bash"})
        self.assertEqual(r.returncode, 0)
        self.assertEqual(self.lines("UserPromptSubmit.log")[0]["payload"]["prompt"], "hi")
        self.assertEqual(self.lines("PreToolUse.log")[0]["payload"]["tool_name"], "Bash")
        self.assertIn("ts", self.lines("PreToolUse.log")[0])

    def test_inject_json_prints_a_hook_specific_output_with_additional_context(self):
        r = self.hook("inject-json", text="INJECT-0a1b2c3d")
        self.assertEqual(r.returncode, 0)
        out = json.loads(r.stdout)
        self.assertEqual(out["hookSpecificOutput"]["additionalContext"], "INJECT-0a1b2c3d")
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")

    def test_inject_plain_prints_the_text_alone(self):
        r = self.hook("inject-plain", text="INJECT-0a1b2c3d")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "INJECT-0a1b2c3d"))

    def test_deny_exits_two_with_the_reason_on_stderr_and_crash_exits_one(self):
        r = self.hook("deny", event="PreToolUse", text="blocked by the spike")
        self.assertEqual(r.returncode, 2)
        self.assertIn("blocked by the spike", r.stderr)
        self.assertEqual(self.hook("crash", event="PreToolUse").returncode, 1)

    def test_deny_json_prints_a_permission_decision(self):
        r = self.hook("deny-json", event="PreToolUse", text="no")
        self.assertEqual(r.returncode, 0)
        out = json.loads(r.stdout)
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_slow_sleeps_the_given_seconds_and_still_logs(self):
        import time
        t = time.time()
        r = self.hook("slow", text="1")
        self.assertEqual(r.returncode, 0)
        self.assertGreaterEqual(time.time() - t, 0.9)

    def test_the_three_rewrite_candidates_print_different_shapes_and_all_exit_zero(self):
        shapes = {}
        for m in ("rewrite-updated-output", "rewrite-block", "rewrite-context"):
            r = self.hook(m, event="PostToolUse", stdin={"hook_event_name": "PostToolUse", "tool_name": "Bash",
                                                         "tool_response": "PLAIN-xx"}, text="FENCED-0a1b2c3d")
            self.assertEqual(r.returncode, 0, m)
            shapes[m] = json.loads(r.stdout)
            self.assertIn("FENCED-0a1b2c3d", r.stdout)
        self.assertEqual(len({json.dumps(v, sort_keys=True) for v in shapes.values()}), 3)

    def test_a_markers_directory_outside_a_marked_world_is_refused_and_nothing_is_written(self):
        stray = self.tmp / "stray" / "markers"
        stray.mkdir(parents=True)
        r = subprocess.run([sys.executable, "-I", str(self.SCRIPT), str(stray), "log"], input="{}", capture_output=True, text=True)
        self.assertEqual(r.returncode, 3)
        self.assertEqual(list(stray.iterdir()), [])

    def test_unknown_mode_and_bad_json_stdin_are_handled_without_a_traceback(self):
        r = self.hook("nonsense")
        self.assertEqual(r.returncode, 3)
        r = subprocess.run([sys.executable, "-I", str(self.SCRIPT), str(self.markers), "log"], input="not json",
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(self.lines("unknown.log")[0]["payload_error"], "not json")
        self.assertNotIn("Traceback", r.stderr)


if __name__ == "__main__":
    unittest.main()
