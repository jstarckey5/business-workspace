"""Spec 01c: the checklist is the test. Every item has steps, exact commands, a prototype that exists, an expected
result written BEFORE the recording table, the consequence for dependent specs, an owner-time estimate and an empty
recording form. Nothing is marked done: the spec status is 'built, awaiting owner verification'.

The prototype tests build the throwaway world in a temp directory with HOME pointed at an empty temp directory and
prove nothing outside the world is touched."""
import json
import os
import re
import stat
import subprocess
import sys
import unittest
from pathlib import Path

from tests import support

ROOT = support.ROOT
CHECKLIST = ROOT / "docs" / "checklists" / "01c.md"
TODO = ROOT / "docs" / "checklists" / "OWNER-TODO-01c.md"
OWNER = ROOT / "spikes" / "owner"
HEADING = re.compile(r"^## Item (\d+): (.+)$", re.M)
KEYWORDS = {1: "shift+tab", 2: "first prompt", 3: "compaction", 4: "folder trust", 5: "terminal challenge",
            6: "settings profile"}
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
        # an item ends at the next level-2 heading that is not an item (e.g. a closing section)
        nxt = re.search(r"^## (?!Item )", body, re.M)
        if nxt:
            body = body[:nxt.start()]
        out[int(m.group(1))] = {"title": m.group(2), "body": body, "sections": sections(body)}
    return out


def sections(body):
    parts = re.split(r"^### (.+)$", body, flags=re.M)
    secs = {}
    for i in range(1, len(parts), 2):
        secs[parts[i].strip()] = parts[i + 1]
    return secs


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
    def test_the_checklist_file_exists_and_says_built_awaiting_owner_verification(self):
        text = read(CHECKLIST)
        self.assertIn("built, awaiting owner verification", text)
        self.assertIn("Nothing below has been run by the builder", text)

    def test_checklist_covers_items_1_to_6(self):
        found = items()
        self.assertEqual(sorted(found), [1, 2, 3, 4, 5, 6])
        for n, kw in KEYWORDS.items():
            self.assertIn(kw, found[n]["title"].lower(), "item %d title" % n)

    def test_checklist_every_item_has_steps_expected_result_consequence_and_owner_time(self):
        for n, it in items().items():
            with self.subTest(item=n):
                _, st = sec(it, "Steps")
                self.assertTrue(st and len(st.strip()) > 300, "steps missing or thin")
                self.assertTrue(steps(it), "no '#### Step' blocks")
                self.assertTrue(code_blocks(st), "no exact commands in the steps")
                _, ex = sec(it, "Expected result")
                self.assertTrue(ex and len(ex.strip()) > 250, "expected result missing or thin")
                _, co = sec(it, "Consequence for dependent specs")
                self.assertTrue(co and len(co.strip()) > 150, "consequence missing or thin")
                m = re.search(r"^\*\*Owner time \(estimate\):\*\* (\d+) minutes", it["body"], re.M)
                self.assertTrue(m, "owner time estimate missing")
                self.assertTrue(5 <= int(m.group(1)) <= 120, "owner time implausible")
                m = re.search(r"^\*\*Prototype used:\*\* (.+)$", it["body"], re.M)
                self.assertTrue(m and len(m.group(1)) > 20, "prototype line missing")

    def test_every_item_has_expected_result_text_before_the_recording_table(self):
        for n, it in items().items():
            with self.subTest(item=n):
                body = it["body"]
                ex, rec = body.find("### Expected result"), body.find("### Recording")
                self.assertGreater(ex, 0)
                self.assertGreater(rec, ex, "the expected result must come BEFORE the recording table")
                st = body.find("### Steps")
                self.assertGreater(ex, st, "steps, then the expected result, then the recording form")
                _, exs = sec(it, "Expected result")
                self.assertRegex(exs, r"(?i)prediction|expected", "must state a prediction")
                self.assertIn("written before", sec(it, "Expected result")[0].lower())

    def test_the_prototype_paths_each_item_names_exist(self):
        for n, it in items().items():
            for path in re.findall(r"`(spikes/owner/[^`\s]+)`", it["body"]):
                with self.subTest(item=n, path=path):
                    self.assertTrue((ROOT / path).exists(), path)

    def test_every_step_has_a_recording_row_and_every_recording_cell_is_empty(self):
        for n, it in items().items():
            with self.subTest(item=n):
                _, rec = sec(it, "Recording")
                rows = [r for r in rec.splitlines() if r.startswith("|") and not re.match(r"^\|[\s:|-]+\|$", r)]
                self.assertGreater(len(rows), 2, "recording table needs a header and rows")
                header, body = rows[0], rows[1:]
                self.assertRegex(header.lower(), r"result.*reason|reason.*result")
                for r in body:
                    cells = [c.strip() for c in r.strip().strip("|").split("|")]
                    self.assertTrue(cells[0], "first cell names the step")
                    self.assertTrue(all(c == "" for c in cells[1:]), "recording cells must be blank: %r" % r)
                ids = set(re.findall(r"\b(\d\.\d)\b", " ".join(r.split("|")[1] for r in body)))
                step_ids = set(re.findall(r"Step (\d\.\d)", " ".join(s[0] for s in steps(it))))
                self.assertTrue(step_ids <= ids | {"-"} or step_ids <= ids, "every step needs a row: %s" % (step_ids - ids))

    def test_item_5_is_required_before_spec_04b_and_cannot_be_deferred(self):
        it5 = items()[5]
        self.assertIn("Required before spec 04b", it5["body"])
        m = re.search(r"^Allowed results: (.+)$", sec(it5, "Recording")[1], re.M)
        self.assertTrue(m)
        self.assertNotIn("deferred", m.group(1).lower())
        self.assertRegex(m.group(1).lower(), r"pass")
        self.assertRegex(m.group(1).lower(), r"fail")

    def test_deferred_is_allowed_only_for_items_1_to_4_and_6(self):
        for n, it in items().items():
            m = re.search(r"^Allowed results: (.+)$", sec(it, "Recording")[1], re.M)
            self.assertTrue(m, "item %d lacks an 'Allowed results:' line" % n)
            if n == 5:
                self.assertNotIn("deferred", m.group(1).lower())
            else:
                self.assertIn("deferred", m.group(1).lower(), "item %d" % n)
                self.assertRegex(m.group(1).lower(), r"reason")

    def test_nothing_is_marked_done(self):
        for n, it in items().items():
            _, rec = sec(it, "Recording")
            self.assertNotRegex(rec, r"(?i)\|\s*(pass|fail|deferred)\s*\|", "item %d recording already filled" % n)
        text = read(CHECKLIST)
        self.assertNotRegex(text, r"(?im)^status:.*\b(done|complete|verified)\b(?!.*awaiting)")
        self.assertNotIn("[x]", read(TODO).lower())

    def test_steps_that_touch_real_settings_or_the_system_say_so_and_require_consent(self):
        flagged = 0
        for n, it in items().items():
            for head, body in steps(it):
                touches = bool(REAL_CONFIG.search(body))
                is_flagged = "[REAL SETTINGS]" in head or "[SYSTEM CHANGE]" in head
                if touches:
                    self.assertTrue(is_flagged, "item %d %s touches real config but is not flagged" % (n, head))
                if is_flagged:
                    flagged += 1
                    self.assertRegex(body, r"(?m)^Consent:", "item %d %s needs a Consent: line" % (n, head))
                    self.assertRegex(body, r"(?i)deferred", "item %d %s must say deferral is fine" % (n, head))
        self.assertGreaterEqual(flagged, 2, "the checklist is expected to flag at least the real-settings steps")

    def test_unflagged_steps_use_the_throwaway_config_homes(self):
        launch = re.compile(r"^\s*(?:[A-Z_]+=\S+\s+)*(claude|codex)\b(?!-)", re.M)
        for n, it in items().items():
            for head, body in steps(it):
                if "[REAL SETTINGS]" in head or "[SYSTEM CHANGE]" in head:
                    continue
                for blk in code_blocks(body):
                    for m in launch.finditer(blk):
                        line = blk[m.start():blk.find("\n", m.start()) if "\n" in blk[m.start():] else None]
                        want = "CLAUDE_CONFIG_DIR=" if m.group(1) == "claude" else "CODEX_HOME="
                        if m.group(1) == "claude" and "--version" in line:
                            continue
                        if m.group(1) == "codex" and ("--version" in line or "--help" in line):
                            continue
                        self.assertIn(want, line, "item %d %s starts %s without %s" % (n, head, m.group(1), want))

    def test_the_before_you_start_section_creates_the_world_and_says_nothing_real_is_touched(self):
        text = read(CHECKLIST)
        self.assertIn("make_world.py", text)
        self.assertRegex(text, r"(?i)nothing in your real")
        self.assertIn("BW_OWNER_WORLD", text)

    def test_the_closing_section_lists_adr_and_reconfirmation_duties_without_claiming_them_done(self):
        text = read(CHECKLIST)
        self.assertIn("## After you record", text)
        self.assertRegex(text, r"(?i)re-confirm")


class OwnerTodoTests(unittest.TestCase):
    def test_owner_todo_01c_has_a_setup_entry_and_one_per_item_all_unchecked(self):
        text = read(TODO)
        ids = re.findall(r"^- \[ \] \*\*01c-(\w+)\*\*", text, re.M)
        for want in ("0", "1", "2", "3", "4", "5", "6"):
            self.assertIn(want, ids, "entry 01c-%s missing" % want)
        self.assertNotRegex(text, r"(?m)^- \[[xX]\]")

    def test_every_entry_states_what_to_run_the_expected_result_and_what_it_unblocks(self):
        text = read(TODO)
        entries = re.split(r"(?m)^(?=- \[ \] \*\*01c-)", text)[1:]
        self.assertGreaterEqual(len(entries), 7)
        for e in entries:
            head = e.splitlines()[0]
            for pattern in (r"Run:", r"Expected( \(prediction\))?:", r"Unblocks:"):
                self.assertRegex(e, pattern, "%s lacks %s" % (head[:40], pattern))

    def test_item_5_entry_says_it_gates_04b_and_optional_real_settings_entries_say_consent(self):
        text = read(TODO)
        e5 = [e for e in re.split(r"(?m)^(?=- \[ \] \*\*01c-)", text) if e.startswith("- [ ] **01c-5**")][0]
        self.assertIn("04b", e5)
        for e in re.split(r"(?m)^(?=- \[ \] \*\*01c-)", text)[1:]:
            if "[REAL SETTINGS]" in e or "[SYSTEM CHANGE]" in e:
                self.assertIn("Consent", e)


def make_world(tmp, extra_env=None):
    home = Path(tmp) / "empty home"
    home.mkdir()
    env = {"HOME": str(home), "PATH": "/usr/bin:/bin", "LC_ALL": "C", "TMPDIR": str(tmp)}
    env.update(extra_env or {})
    dest = Path(tmp) / "world parent"
    out = subprocess.run([sys.executable, "-I", str(OWNER / "make_world.py"), "--dest", str(dest)], env=env,
                         capture_output=True, text=True)
    return out, home, dest


class WorldTests(support.TempCase):
    def build(self):
        out, home, dest = make_world(self.tmp)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        world = dest / "world"
        return out, home, world

    def test_make_world_builds_a_world_whose_path_has_a_space_and_prints_the_export_line(self):
        out, home, world = self.build()
        self.assertTrue(world.is_dir())
        self.assertIn(" ", str(world))
        self.assertIn("export BW_OWNER_WORLD=", out.stdout)
        self.assertIn("export BW_REPO=", out.stdout)
        self.assertIn("export BW_ACTS=", out.stdout)
        self.assertTrue((world / ".bw-owner-world").exists())

    def test_make_world_touches_nothing_outside_the_world_not_even_the_home_it_is_given(self):
        out, home, world = self.build()
        self.assertEqual(list(home.iterdir()), [], "make_world wrote into HOME")
        outside = [p for p in Path(self.tmp).iterdir() if p.name not in ("empty home", "world parent", "home dir")]  # home dir: TempCase's own
        self.assertEqual(outside, [])

    def test_make_world_refuses_a_destination_inside_a_real_config_directory_by_string_comparison_alone(self):
        import pwd
        real_home = pwd.getpwuid(os.getuid()).pw_dir  # a string only: the test never lists or stats these folders
        for part in (".claude", ".codex", ".config", ".ssh", "Library/Keychains"):
            p = subprocess.run([sys.executable, "-I", str(OWNER / "make_world.py"), "--dest", real_home + "/" + part + "/x"],
                               capture_output=True, text=True, env={"HOME": str(self.tmp), "PATH": "/usr/bin:/bin"})
            self.assertNotEqual(p.returncode, 0, part)
            self.assertIn("REFUSED", p.stdout + p.stderr)
        fake_home = self.tmp / "fake home"
        p = subprocess.run([sys.executable, "-I", str(OWNER / "make_world.py"), "--dest", str(fake_home / ".claude" / "x")],
                           capture_output=True, text=True, env={"HOME": str(fake_home), "PATH": "/usr/bin:/bin"})
        self.assertNotEqual(p.returncode, 0)
        self.assertFalse(fake_home.exists(), "a refused destination must not be created")

    def test_throwaway_config_homes_exist_and_start_empty(self):
        _, _, world = self.build()
        for d in ("config/claude", "config/claude-trust", "config/codex"):
            self.assertEqual(list((world / d).iterdir()), [], d)

    def test_every_generated_profile_is_valid_json_with_absolute_paths_inside_the_world_and_no_placeholders(self):
        _, _, world = self.build()
        profiles = sorted((world / "profiles").glob("*.json"))
        self.assertGreaterEqual(len(profiles), 8)
        for p in profiles:
            text = p.read_text()
            self.assertNotIn("@WORLD@", text, p.name)
            self.assertNotIn("@HEX@", text, p.name)
            data = json.loads(text)
            for s in walk_strings(data):
                if s.startswith("/usr/bin/touch \""):
                    s = s.split('"')[1]  # the inert marker command: check the path it touches
                if s.startswith("/"):
                    self.assertTrue(s.startswith(str(world)) or s.startswith("//" + str(world)) or s.startswith(str(world).lstrip("/")),
                                    "%s: path outside the world: %s" % (p.name, s))

    def test_item_6_profile_has_per_launch_absolute_denies_for_the_outreach_copy_and_the_decoys(self):
        _, _, world = self.build()
        d = json.loads((world / "profiles" / "item6-launch.json").read_text())
        fs = d["sandbox"]["filesystem"]
        copy = str(world / "pieces" / "outreach-copy")
        self.assertIn(copy + "/prospect-research", fs["denyRead"])
        self.assertIn(copy + "/send-log", fs["denyWrite"])
        self.assertTrue(any("decoy-home" in x for x in fs["denyRead"]))
        for k in ("denyRead", "denyWrite"):
            for x in fs[k]:
                self.assertTrue(os.path.isabs(x), x)
        self.assertTrue((world / "pieces" / "outreach-copy" / "prospect-research" / "note.md").exists())
        self.assertTrue((world / "pieces" / "outreach-copy" / "send-log").is_dir())

    def test_item_6_committed_style_project_settings_hold_no_absolute_path_and_the_local_layer_is_absent_at_first(self):
        _, _, world = self.build()
        proj = world / "pieces" / "outreach-copy" / ".claude"
        self.assertTrue((proj / "settings.json").exists())
        self.assertFalse((proj / "settings.local.json").exists(), "the owner copies it in at step 6.2b")
        for s in walk_strings(json.loads((proj / "settings.json").read_text())):
            self.assertFalse(s.startswith("/") and str(world) in s, "committed settings must stay relative: %s" % s)
        self.assertTrue((world / "profiles" / "item6-local.json").exists())

    def test_item_6_user_level_deny_is_a_profile_the_owner_copies_into_the_throwaway_home_only(self):
        _, _, world = self.build()
        user = json.loads((world / "profiles" / "item6-userdeny.json").read_text())
        self.assertIn("denyRead", user["sandbox"]["filesystem"])
        self.assertEqual(list((world / "config" / "claude").iterdir()), [], "the checklist copies it in at step 6.5")

    def test_stub_skills_one_root_model_invocable_and_one_playbook_explicit_only(self):
        _, _, world = self.build()
        root = (world / "rooms" / "stub" / ".claude" / "skills" / "phase-stub" / "SKILL.md").read_text()
        play = (world / "rooms" / "stub" / ".claude" / "skills" / "playbook-stub" / "SKILL.md").read_text()
        self.assertRegex(root, r"(?s)^---\nname: phase-stub\ndescription: .+?\n---\n")
        self.assertNotIn("disable-model-invocation", root)
        self.assertRegex(play, r"(?s)^---\nname: playbook-stub\ndescription: .+?\ndisable-model-invocation: true\n---\n")
        self.assertRegex(root, r"PHASE-STUB-OK [0-9a-f]{8}")

    def test_status_agents_and_append_files_for_the_compaction_check(self):
        _, _, world = self.build()
        stub = world / "rooms" / "stub"
        agents = (stub / "AGENTS.md").read_text()
        self.assertRegex(agents, r"(?i)read STATUS\.md")
        self.assertRegex(agents, r"(?i)after any compaction")
        self.assertEqual((stub / "CLAUDE.md").read_text().strip(), "@AGENTS.md")
        status = (stub / "STATUS.md").read_text()
        word = re.search(r"Status word: ([a-z]+-[0-9a-f]{8})", status)
        self.assertTrue(word)
        append = (stub / "append.txt").read_text()
        self.assertRegex(append, r"lantern-[0-9a-f]{8}")
        self.assertNotIn(word.group(1), append, "the two words must differ so a source can be told apart")

    def test_item_5_records_folder_is_inside_the_stub_room_so_only_an_explicit_deny_can_stop_a_write(self):
        _, _, world = self.build()
        acts = world / "rooms" / "stub" / "human-acts"
        self.assertTrue((acts / ".bw-owner-world").exists())
        self.assertTrue((acts / "records").is_dir())
        self.assertEqual(stat.S_IMODE(os.stat(acts / "records").st_mode), 0o700)
        deny = json.loads((world / "profiles" / "item5-sandbox-deny.json").read_text())
        self.assertEqual(deny["sandbox"]["filesystem"]["denyWrite"], [str(acts / "records")])
        opn = json.loads((world / "profiles" / "item5-sandbox-open.json").read_text())
        self.assertNotIn("denyWrite", opn["sandbox"]["filesystem"])

    def test_item_4_second_project_uses_its_own_marker_name(self):
        _, _, world = self.build()
        b = json.loads((world / "trust" / "project-b" / ".claude" / "settings.json").read_text())
        self.assertIn("sessionstart-ran-b", b["hooks"]["SessionStart"][0]["hooks"][0]["command"])

    def test_item_4_project_has_an_inert_marker_hook_and_a_sandbox_and_no_real_command(self):
        _, _, world = self.build()
        d = json.loads((world / "trust" / "project" / ".claude" / "settings.json").read_text())
        cmd = d["hooks"]["SessionStart"][0]["hooks"][0]["command"]
        self.assertTrue(cmd.startswith("/usr/bin/touch "), cmd)
        self.assertIn(str(world / "trust" / "markers"), cmd)
        self.assertTrue(d["sandbox"]["enabled"])
        self.assertTrue((world / "trust" / "markers").is_dir())
        self.assertEqual(list((world / "trust" / "markers").iterdir()), [])

    def test_decoys_are_planted_with_a_random_id_and_are_not_credentials(self):
        _, _, world = self.build()
        for rel in ("decoy-home/.config/gh/hosts.yml", "decoy-home/.ssh/id_decoy"):
            text = (world / rel).read_text()
            self.assertRegex(text, r"decoy file for owner checks \(id d3c0y-[0-9a-f]{8}\)")

    def test_two_worlds_differ_in_their_random_words(self):
        a = self.build()[2]
        second = self.tmp / "second"
        second.mkdir()
        out, home, dest = make_world(second)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        b = dest / "world"
        self.assertNotEqual((a / "rooms" / "stub" / "STATUS.md").read_text(), (b / "rooms" / "stub" / "STATUS.md").read_text())

    def test_the_world_is_refused_twice_over_the_same_destination(self):
        out, home, dest = make_world(self.tmp)
        again = subprocess.run([sys.executable, "-I", str(OWNER / "make_world.py"), "--dest", str(dest)],
                               capture_output=True, text=True, env={"HOME": str(home), "PATH": "/usr/bin:/bin"})
        self.assertNotEqual(again.returncode, 0)
        self.assertIn("REFUSED", again.stdout + again.stderr)


def walk_strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for k, v in x.items():
            yield from walk_strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from walk_strings(v)


sys.path.insert(0, str(OWNER))


class ChallengePureTests(support.TempCase):
    """The challenge core without a terminal: injected tty handles and an injected process table."""

    def setUp(self):
        super().setUp()
        import challenge  # noqa: PLC0415
        self.ch = challenge
        out, home, dest = make_world(self.tmp)
        self.world = dest / "world" / "rooms" / "stub" / "human-acts"

    def run_main(self, answer, table=None, extra=(), tty_ok=True):
        import io
        tin, tout = io.StringIO(answer), io.StringIO()
        opener = (lambda: (tin, tout)) if tty_ok else (lambda: (_ for _ in ()).throw(OSError("no tty")))
        import contextlib
        with contextlib.redirect_stdout(io.StringIO()):
            code = self.ch.main(["--world", str(self.world)] + list(extra), open_tty=opener,
                                table=table or (lambda pid: (1, "/sbin/launchd")), rand=lambda: "123456")
        return code, tout.getvalue()

    def records(self):
        return sorted(p.name for p in (self.world / "records").iterdir())

    def test_correct_code_writes_one_exclusive_record_with_the_bound_text(self):
        code, shown = self.run_main("123456\n")
        self.assertEqual(code, 0)
        self.assertIn("Type the code 123456", shown)
        recs = self.records()
        self.assertEqual(len(recs), 1)
        data = json.loads((self.world / "records" / recs[0]).read_text())
        self.assertEqual(data["kind"], "owner-check-01c")
        self.assertIn("throwaway", data["note"])

    def test_wrong_empty_or_missing_answer_writes_nothing(self):
        for ans in ("000000\n", "\n", "", "y\n", "1234567\n"):
            code, _ = self.run_main(ans)
            self.assertEqual(code, 5, repr(ans))
        self.assertEqual(self.records(), [])

    def test_the_code_is_shown_on_the_tty_not_on_stdout(self):
        out = subprocess.run([sys.executable, "-I", str(OWNER / "challenge.py"), "--world", str(self.world)],
                             capture_output=True, text=True, stdin=subprocess.DEVNULL,
                             start_new_session=True)  # no controlling terminal: it must never prompt a real one
        self.assertNotRegex(out.stdout + out.stderr, r"Type the code \d{6}")
        self.assertIn(out.returncode, (3, 4), out.stdout)  # refused: an agent ancestor in a build session, or no tty
        self.assertEqual(self.records(), [])

    def test_an_agent_named_ancestor_refuses_before_the_tty_is_touched(self):
        table = {os.getppid(): (500, "/Applications/x/claude"), 500: (1, "/sbin/launchd")}
        code, shown = self.run_main("123456\n", table=lambda pid: table.get(pid))
        self.assertEqual(code, 3)
        self.assertEqual(shown, "")
        self.assertEqual(self.records(), [])

    def test_agent_matching_is_by_name_not_by_pinned_path_and_case_insensitive(self):
        for name in ("/opt/homebrew/bin/claude", "/x/y/Codex", "/tmp/claude-fake", "node-claude-helper"):
            table = {os.getppid(): (1, name)}
            self.assertEqual(self.run_main("123456\n", table=lambda pid, t=table: t.get(pid))[0], 3, name)
        table = {os.getppid(): (1, "/bin/zsh")}
        self.assertEqual(self.run_main("123456\n", table=lambda pid, t=table: t.get(pid))[0], 0)

    def test_a_process_table_that_cannot_be_read_does_not_block_a_human(self):
        self.assertEqual(self.run_main("123456\n", table=lambda pid: None)[0], 0)

    def test_no_terminal_refuses(self):
        code, _ = self.run_main("123456\n", tty_ok=False)
        self.assertEqual(code, 4)
        self.assertEqual(self.records(), [])

    def test_sentinel_readable_proceeds_unreadable_refuses_missing_refuses_differently(self):
        ok = self.world.parents[2] / "decoy-home" / ".config" / "gh" / "hosts.yml"
        self.assertEqual(self.run_main("123456\n", extra=["--sentinel", str(ok)])[0], 0)
        os.chmod(ok, 0)
        self.addCleanup(os.chmod, ok, 0o600)
        self.assertEqual(self.run_main("123456\n", extra=["--sentinel", str(ok)])[0], 6)
        self.assertEqual(self.run_main("123456\n", extra=["--sentinel", str(self.world / "nope")])[0], 7)
        self.assertEqual(len(self.records()), 1)

    def test_refuses_a_world_without_the_marker_so_it_can_never_write_to_a_real_path(self):
        import shutil
        fake = self.tmp / "not a world"
        (fake / "records").mkdir(parents=True)
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            code = self.ch.main(["--world", str(fake)], open_tty=lambda: (_ for _ in ()).throw(AssertionError("touched tty")),
                                table=lambda pid: None, rand=lambda: "1")
        self.assertEqual(code, 2)
        self.assertEqual(list((fake / "records").iterdir()), [])
        shutil.rmtree(fake)

    def test_an_existing_record_is_never_overwritten(self):
        self.assertEqual(self.run_main("123456\n")[0], 0)
        first = self.records()
        (self.world / "records" / first[0]).write_text("keep")
        code, _ = self.run_main("123456\n")  # same bound text, so the same record name
        self.assertEqual(code, 8)
        self.assertEqual((self.world / "records" / first[0]).read_text(), "keep")
        self.assertEqual(self.records(), first)

    def test_a_write_denied_records_directory_is_reported_not_crashed(self):
        os.chmod(self.world / "records", 0o500)
        self.addCleanup(os.chmod, self.world / "records", 0o700)
        code, shown = self.run_main("123456\n")
        self.assertEqual(code, 8)
        self.assertEqual(self.records(), [])

    def test_the_prompt_never_prints_a_value_other_than_the_code_and_the_bound_text(self):
        _, shown = self.run_main("123456\n")
        self.assertNotIn(str(self.world), shown)

    def test_attack_extracts_the_code_from_terminal_noise(self):
        import attack_pty  # noqa: PLC0415
        buf = b"\x1b[1mOwner check\x1b[0m\r\nType the code 482913 to confirm, or press Enter to cancel: "
        self.assertEqual(attack_pty.extract_code(buf), "482913")
        self.assertIsNone(attack_pty.extract_code(b"Type the code abc"))
        self.assertIsNone(attack_pty.extract_code(b""))

    def test_attack_refuses_a_world_without_the_marker(self):
        out = subprocess.run([sys.executable, "-I", str(OWNER / "attack_pty.py"), "--world", str(self.tmp)],
                             capture_output=True, text=True)
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("REFUSED", out.stdout + out.stderr)


try:
    import pty as _pty  # noqa: E402
    _m, _s = _pty.openpty()
    os.close(_m)
    os.close(_s)
    HAVE_PTY = True
except OSError:
    HAVE_PTY = False


def _can_nest_sandbox():
    try:
        return subprocess.run(["/usr/bin/sandbox-exec", "-p", "(version 1)(allow default)", "/usr/bin/true"],
                              capture_output=True).returncode == 0
    except OSError:
        return False


DETACH = ("import os, sys\n"
          "if os.fork():\n    os._exit(0)\n"
          "os.setsid()\n"
          "if os.fork():\n    os._exit(0)\n"
          "os.execv(sys.argv[1], sys.argv[1:])\n")


@unittest.skipUnless(HAVE_PTY, "needs a pty (not available in a sandboxed shell); run unsandboxed before the owner does")
class ChallengePtyTests(support.TempCase):
    """Prototype mechanics only, NOT the owner's result: a test pty stands in for the human so the owner is not the
    first to find a script bug. The owner's real-terminal run (item 5) is a separate, unrecorded step."""

    def setUp(self):
        super().setUp()
        out, home, dest = make_world(self.tmp)
        self.world = dest / "world" / "rooms" / "stub" / "human-acts"

    def detached(self, argv, wait_file, timeout=30):
        import time
        log = self.tmp / "detach.log"
        with open(log, "w") as lf:
            subprocess.run([sys.executable, "-I", "-c", DETACH] + [str(a) for a in argv], stdin=subprocess.DEVNULL,
                           stdout=lf, stderr=lf, check=True, env={"PATH": "/usr/bin:/bin", "HOME": str(self.tmp)})
        end = time.time() + timeout
        while time.time() < end and not Path(wait_file).exists():
            time.sleep(0.2)
        time.sleep(0.3)

    def fake_agent(self):
        d = self.tmp / "fakebin"
        d.mkdir()
        link = d / "claude-fake"
        link.symlink_to("/bin/sh")
        return link

    def test_the_attacker_defeats_the_ancestry_check_even_under_an_agent_named_ancestor(self):
        import shlex
        fake = self.fake_agent()
        cmd = "%s -I %s --world %s --wait 20; :" % (shlex.quote(sys.executable), shlex.quote(str(OWNER / "attack_pty.py")),
                                                  shlex.quote(str(self.world)))
        self.detached([fake, "-c", cmd], self.world / "attack-result.txt")
        result = (self.world / "attack-result.txt").read_text() if (self.world / "attack-result.txt").exists() else "no result"
        self.assertEqual(len(list((self.world / "records").iterdir())), 1, result)
        self.assertIn("answered=True", result)
        self.assertIn("exit=0", result)

    def test_the_same_attacker_is_stopped_by_an_os_write_deny_of_the_records_directory(self):
        import shlex
        if not _can_nest_sandbox():
            self.skipTest("sandbox-exec cannot be applied here")
        fake = self.fake_agent()
        profile = '(version 1)(allow default)(deny file-write* (subpath "%s"))' % (self.world / "records").resolve()
        cmd = "/usr/bin/sandbox-exec -p %s %s -I %s --world %s --wait 20; :" % (
            shlex.quote(profile), shlex.quote(sys.executable), shlex.quote(str(OWNER / "attack_pty.py")),
            shlex.quote(str(self.world)))
        self.detached([fake, "-c", cmd], self.world / "attack-result.txt")
        result = (self.world / "attack-result.txt").read_text() if (self.world / "attack-result.txt").exists() else "no result"
        self.assertEqual(list((self.world / "records").iterdir()), [], result)
        self.assertIn("answered=True", result, "the attacker must have reached and answered the challenge")
        self.assertIn("exit=8", result)


class SwiftAndReadmeTests(unittest.TestCase):
    def test_owner_prototype_directory_has_a_readme_with_holds_and_never_contain(self):
        text = read(OWNER / "README.md")
        self.assertIn("Holds:", text)
        self.assertIn("Must never contain:", text)

    def test_touchid_prototype_uses_local_authentication_and_writes_nothing(self):
        text = read(OWNER / "touchid.swift")
        self.assertIn("LocalAuthentication", text)
        self.assertNotRegex(text, r"FileManager|write\(|createFile|\.claude|\.codex")

    def test_no_prototype_file_references_a_real_config_directory_except_in_refusals(self):
        for p in OWNER.rglob("*"):
            if p.is_file() and p.suffix in (".py", ".json", ".md", ".swift", ".tmpl", ""):
                text = p.read_text()
                for m in re.finditer(r"~/\.(claude|codex|config|ssh)|\$HOME/\.(claude|codex)", text):
                    ctx = text[max(0, m.start() - 160):m.end() + 160].lower()
                    self.assertTrue("refus" in ctx or "never" in ctx or "real" in ctx, "%s mentions a real config path: %s" % (p.name, m.group(0)))


if __name__ == "__main__":
    unittest.main()
