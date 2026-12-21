#!/usr/bin/env python3
"""Synthetic checks: joining historical cases must not invent proof."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
from dune_condition_witness_manifest import manifest


class ManifestTest(unittest.TestCase):
    def setUp(self):
        self.matrix = {"originalCodeSHA256": "code", "dataSegmentSHA256": "ds",
                       "engineCheckpointRevision": "old", "trials": [{
                           "case": 1, "id": 7, "offset": 298, "character": 0,
                           "witness": "true", "alreadySaid": False,
                           "native": {"selectedOffset": 298, "action": 11},
                           "engine": {"selectedOffset": 298, "action": 11,
                                      "packedSentence": 7, "expandedPagesSHA256": "text"}}]}
        self.native = {"caseMatrixSHA256": "matrix", "dataSegmentSHA256": "ds",
                       "executableCSsha256": "code", "rows": [{
                           "case": 1, "id": 7, "candidate": 298, "selected": 298,
                           "speaker": 0, "action": 11, "witness": "true",
                           "returnStatus": "returned"}]}
        self.effects = {"engineSource": "old", "rows": [{"case": 1, "id": 7,
                         "targetOffset": 298, "offset": 298, "speaker": 0,
                         "action": 11, "nativeReturn": "returned"}]}
        self.phrases = {"rows": [{"case": 1, "id": 7, "selectedOffset": 298,
                         "oneBasedSentence": 7, "engineTextSHA256": "text", "matches": False}]}

    def run_manifest(self):
        return manifest(self.matrix, self.native, self.effects, self.phrases, "matrix", "c" * 40)

    def test_matched_keys_do_not_claim_outcome_parity(self):
        m = self.run_manifest()
        self.assertEqual(m["cases"][0]["mismatches"], [])
        self.assertFalse(m["cases"][0]["text"]["matches"])
        self.assertEqual(m["revisionStatus"]["selector"], "historical")
        self.assertTrue(m["provenanceMissing"])
        self.assertNotIn("verified", m["cases"][0])

    def test_inconsistent_case_and_provenance_cannot_join(self):
        self.native["caseMatrixSHA256"] = "wrong"
        self.native["dataSegmentSHA256"] = "different"
        self.native["rows"][0]["candidate"] = 300
        self.effects["rows"][0]["id"] = 8
        self.phrases["rows"][0]["case"] = 2
        m = self.run_manifest()
        self.assertEqual(len(m["provenanceMismatches"]), 2)
        self.assertTrue(m["cases"][0]["mismatches"])
        self.assertIn("text", m["cases"][0]["missing"])
        self.assertIn("selector", m["cases"][1]["missing"])

    def test_duplicate_case_fails_closed(self):
        self.native["rows"].append(copy.deepcopy(self.native["rows"][0]))
        with self.assertRaises(ValueError):
            self.run_manifest()

    def test_conflicting_native_start_hash_is_not_joined_as_equal(self):
        self.native["rows"][0].update(selectedWasSaid=False, originalDSBeforeHash="one")
        engine = {"engineSource": "old", "rows": [{"case": 1, "selected": 298,
                  "selectedWasSaid": False, "speaker": 0, "action": 11,
                  "originalBeforeSha256": "different"}]}
        m = manifest(self.matrix, self.native, self.effects, self.phrases, "matrix", "c" * 40, engine)
        self.assertIn("native/engine action provenance: originalDSBeforeHash/originalBeforeSha256",
                      m["cases"][0]["mismatches"])

    def test_bad_revision_is_rejected(self):
        with self.assertRaises(ValueError):
            manifest(self.matrix, self.native, self.effects, self.phrases, "matrix", "bad")

    def test_text_difference_classifies_only_evidenced_leading_space(self):
        self.phrases["disagreements"] = [{"case": 1, "native": "aþb", "engine": "aþ b"}]
        m = self.run_manifest()
        self.assertEqual(m["cases"][0]["observedMismatches"][0]["classification"],
                         "continuation leading spaces only in retained witness")
        self.phrases["disagreements"][0]["engine"] = "aþ c"
        m = self.run_manifest()
        self.assertEqual(m["cases"][0]["observedMismatches"][0]["classification"],
                         "unclassified text difference; investigate")

    def test_cli_with_only_synthetic_explicit_artifacts_is_read_only(self):
        commit = subprocess.check_output(["git", "-C", str(REPO), "rev-parse", "HEAD"], text=True).strip()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            code, ds, dialogue = (root / name for name in ("code.bin", "ds.bin", "dialogue.bin"))
            for path in (code, ds, dialogue):
                path.write_bytes(path.name.encode())
            digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
            self.matrix.update(originalCodeSHA256=digest(code), dataSegmentSHA256=digest(ds),
                               dialogueSHA256=digest(dialogue))
            matrix = root / "matrix.json"
            matrix.write_text(json.dumps(self.matrix))
            self.native.update(caseMatrixSHA256=digest(matrix), dataSegmentSHA256=digest(ds),
                               executableCSsha256=digest(code), sourceDS="fixture-ds")
            self.effects.update(originalEvidence="original/full-cases.json", nativeSourceDS="fixture-ds")
            engine = {"engineSource": "old", "rows": []}
            files = {"native": self.native, "effects": self.effects, "phrases": self.phrases, "engine": engine}
            args = []
            for name, data in files.items():
                path = root / (name + ".json")
                path.write_text(json.dumps(data))
                args += ["--" + name, str(path)]
            before = {p.name: p.read_bytes() for p in root.iterdir()}
            out = subprocess.check_output([sys.executable, str(REPO / "scripts/dune_condition_witness_manifest.py"),
                  "--current-revision", commit, "--evidence-root", str(root / "absent"),
                  "--matrix", str(matrix), "--original-code", str(code), "--original-ds", str(ds),
                  "--dialogue", str(dialogue), *args], text=True)
            report = json.loads(out)
            self.assertEqual(report["provenanceMismatches"], [])
            self.assertEqual(report["cases"][0]["observedMismatches"][0]["artifact"], "text")
            self.assertEqual(before, {p.name: p.read_bytes() for p in root.iterdir()})


if __name__ == "__main__":
    unittest.main()
