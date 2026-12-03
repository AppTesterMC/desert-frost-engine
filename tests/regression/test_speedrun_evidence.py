"""The completion gate must not turn assisted or stale evidence into a UI pass."""
import importlib.util
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

MODULE = Path(__file__).resolve().parents[2] / "scripts/dune_speedrun_evidence.py"
spec = importlib.util.spec_from_file_location("evidence", MODULE)
evidence = importlib.util.module_from_spec(spec)
spec.loader.exec_module(evidence)

END = "Speedrun: day 87: step 56 OK: the Emperor's throne room, the end\nSpeedrun: day 87: end\n"


class EvidenceTests(unittest.TestCase):
    def test_ecology_requires_native_growth_capture_and_credits(self):
        log = """Speedrun: day 1: start (late-ecology, floppy)
Shipments: shipped 1000 kg
Ecology: 16 bulbs grown at place 62
Ecology: wind-trap assembled at place 16
Ecology: vegetation starts at place 16
Speedrun: day 86: last fort won at day 86
Ecology: the vegetation takes place 41 from the Harkonnens
Ecology: the vegetation takes place 1 from the Harkonnens
Speedrun: day 153: Late-campaign ecology: vegetation 49 -> 1925 cells
Story: Paul enters the Baron's hall, the end
Scene: script 0x128f starts
Credits: slideshow (16 scenes)
Speedrun: day 153: Ecology: the palace victory scene reached its ending
Speedrun: day 153: end
"""
        self.assertTrue(evidence.assess(log, "late-ecology")["passed"])
        self.assertFalse(evidence.assess(log, "ecology")["passed"])
        fresh = log.replace("(late-ecology, floppy)", "(ecology, floppy)").replace(
            "last fort won at day 86", "Ecology: fresh campaign through native irrigation")
        result = evidence.assess(fresh, "ecology")
        self.assertTrue(result["passed"])
        self.assertEqual(result["vegetation_forts"], [41])
        self.assertTrue(result["palace_taken_by_vegetation"])
        for disqualifier in ("Ecology: all mapped desert terrain is sprouting green",
                             "Saves: slot 0 loaded, time 32", "last fort won at day 86"):
            self.assertFalse(evidence.assess(disqualifier + "\n" + fresh, "ecology")["passed"])
        for before, after in [("49 -> 1925", "49 -> 49"), ("takes place 1", "takes place 10"),
                              ("Credits: slideshow (16 scenes)", "Scene: script 0x128f skipped in a capture run")]:
            with self.subTest(before=before):
                self.assertFalse(evidence.assess(log.replace(before, after), "late-ecology")["passed"])


    def test_legacy_success_is_never_player_ui_proof(self):
        result = evidence.assess(END)
        self.assertTrue(result["passed"])
        self.assertTrue(result["legacy_coverage_unknown"])
        self.assertFalse(result["player_ui_completion_verified"])

    def test_historical_direct_fallback_fails_default_gate(self):
        result = evidence.assess("Speedrun: day 1: orders: troop 2 moves (set directly)\n" + END)
        self.assertFalse(result["passed"])
        self.assertEqual(result["direct_order_fallbacks"], 1)

    def test_explicit_assisted_mode_preserves_bypass_count(self):
        result = evidence.assess("Speedrun: day 1: orders: troop 2 moves (set directly)\n" + END,
                                 allow_order_bypasses=True)
        self.assertTrue(result["passed"])
        self.assertEqual(result["direct_order_fallbacks"], 1)
        self.assertFalse(result["player_ui_completion_verified"])

    def test_refusing_an_order_is_not_a_bypass(self):
        result = evidence.assess("Speedrun: day 1: orders: troop 2 defers movement (no enabled move row)\n" + END)
        self.assertTrue(result["passed"])
        self.assertEqual(result["direct_order_fallbacks"], 0)

    def test_full_forced_fails_even_in_assisted_override(self):
        self.assertFalse(evidence.assess("Speedrun: day 1: FORCED phase\n" + END,
                                        allow_order_bypasses=True)["passed"])

    def test_campaign_seed_is_explicit(self):
        result = evidence.assess("Speedrun: day 1: FORCED campaign start: seeded army\n"
                                 "Speedrun: day 3: FORCED day 3: troops fetched the sietches' free weapons (time passes)\n" + END,
                                 part="campaign")
        self.assertTrue(result["passed"])
        self.assertEqual(result["forced_shortcuts"], 2)
        self.assertEqual(result["forced_setup_shortcuts"], 2)
        self.assertEqual(result["forced_progression_shortcuts"], 0)

    def test_campaign_progression_shortcut_fails_even_in_override(self):
        result = evidence.assess("Speedrun: day 1: FORCED campaign start: seeded army\n"
                                 "Speedrun: day 70: FORCED final attack stage 3 -> 4\n" + END,
                                 part="campaign", allow_order_bypasses=True)
        self.assertFalse(result["passed"])
        self.assertEqual(result["forced_setup_shortcuts"], 1)
        self.assertEqual(result["forced_progression_shortcuts"], 1)

    def test_campaign_unknown_forced_marker_is_not_accepted_setup(self):
        self.assertFalse(evidence.assess("Speedrun: day 1: FORCED phase\n" + END,
                                        part="campaign")["passed"])

    def test_losing_battle_then_reloading_is_not_a_blocker(self):
        result = evidence.assess('Story: the ending "Winning a battle..."\nSaves: slot 1 loaded\n' + END)
        self.assertTrue(result["passed"])
        self.assertFalse(result["player_ui_completion_verified"])

    def test_actual_blocker_fails_even_with_an_ending_marker(self):
        self.assertFalse(evidence.assess("Speedrun: day 1: BLOCKED phase\n" + END)["passed"])

    def test_crash_or_stale_tail_fails(self):
        self.assertFalse(evidence.assess(END, process_exit=9)["passed"])
        self.assertFalse(evidence.assess(END + "unfinished next run\n")["passed"])
        self.assertFalse(evidence.assess("")["passed"])

    def test_ui_mode_does_not_trust_a_self_declared_marker(self):
        result = evidence.assess("Speedrun: day 1: coverage player-ui\n" + END,
                                 require_player_ui=True)
        self.assertFalse(result["passed"])
        self.assertFalse(result["player_ui_completion_verified"])

    def test_declared_assisted_run_is_still_not_ui_proof(self):
        result = evidence.assess("Speedrun: day 1: coverage engine-assisted-v1\n" + END)
        self.assertTrue(result["passed"])
        self.assertFalse(result["legacy_coverage_unknown"])
        self.assertFalse(result["player_ui_completion_verified"])

    def test_cli_retains_exact_log_and_binary_hashes(self):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            log, binary, output = [directory / name for name in ("run.log", "engine", "evidence.json")]
            log.write_text(END)
            binary.write_bytes(b"test-binary-identity")
            completed = subprocess.run([sys.executable, str(MODULE), str(log), "--binary", str(binary),
                                        "--json", str(output)], capture_output=True, text=True)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            result = json.loads(output.read_text())
            self.assertEqual(result["binary_sha256"], hashlib.sha256(binary.read_bytes()).hexdigest())
            self.assertEqual(result["log_sha256"], hashlib.sha256(log.read_bytes()).hexdigest())
            self.assertIn("assisted engine completion", completed.stdout)
            self.assertFalse(result["player_ui_completion_verified"])



    def test_historical_startup_banner_is_not_input_evidence(self):
        categories = ", ".join(sorted(evidence.REQUIRED_PLAYER_UI_CATEGORIES))
        log = f"Speedrun: day 1: coverage player-ui-v1: {categories}\n" + END
        result = evidence.assess(log, require_player_ui=True, require_uninterrupted=True)
        self.assertFalse(result["passed"])
        self.assertFalse(result["player_ui_completion_verified"])
        self.assertFalse(result["uninterrupted"])
        self.assertEqual(result["classification"], "assisted")
        self.assertEqual(result["player_ui_declared_categories"], sorted(evidence.REQUIRED_PLAYER_UI_CATEGORIES))
        self.assertEqual(result["player_ui_missing_categories"], sorted(evidence.REQUIRED_PLAYER_UI_CATEGORIES))
        self.assertTrue(evidence.assess(log)["passed"])
        self.assertFalse(evidence.assess(log)["player_ui_completion_verified"])

    def test_no_rewinds_checks_all_slots_and_allows_saving(self):
        self.assertTrue(evidence.assess("Saves: slot 0 saved\n" + END, require_no_rewinds=True)["passed"])
        for slot in (0, 1, 2, 3):
            result = evidence.assess(f"Saves: slot {slot} loaded, time 32\n" + END, require_no_rewinds=True)
            self.assertFalse(result["passed"])
            self.assertEqual(result["total_saved_game_loads"], 1)

    def test_battle_save_reload_retry_is_interrupted(self):
        result = evidence.assess('Story: the ending "Winning a battle..."\nSaves: slot 1 loaded\n' + END)
        self.assertTrue(result["passed"])
        self.assertFalse(result["uninterrupted"])
        self.assertTrue(result["interrupted"])
        self.assertEqual(result["classification"], "interrupted")
        self.assertEqual(result["reload_count"], 1)

    def test_strict_uninterrupted_reports_separate_battle_and_input_failures(self):
        result = evidence.assess("Saves: slot 1 loaded\n" + END, require_uninterrupted=True)
        self.assertEqual(len(result["failures"]), 2)
        self.assertEqual(result["classification"], "interrupted")
        self.assertEqual(result["reload_count"], 1)


if __name__ == "__main__":
    unittest.main()
