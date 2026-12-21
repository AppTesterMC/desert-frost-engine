#!/usr/bin/env python3
"""Index historical floppy witness artifacts; never changes the parity ledger.

Output is JSON on stdout. A matching case number is not proof of equivalent
initial states, scene behavior, native text rendering, or full save parity.
"""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def index(rows, name):
    result = {}
    for row in rows:
        case = row.get("case")
        if not isinstance(case, int) or case in result:
            raise ValueError(f"missing or duplicate case in {name}: {case!r}")
        result[case] = row
    return result


def compare_fields(left, right, pairs, missing, mismatches, label):
    for a, b in pairs:
        if a not in left or b not in right or left[a] is None or right[b] is None:
            missing.append(f"{label}: {a}/{b}")
        elif left[a] != right[b]:
            mismatches.append(f"{label}: {a}/{b}")


def manifest(matrix, native, effects, phrases, matrix_hash, current_revision, engine=None):
    if len(current_revision) != 40 or any(c not in "0123456789abcdef" for c in current_revision):
        raise ValueError("a full lowercase 40-character git SHA is required")
    trials = index(matrix.get("trials", []), "matrix")
    origins = index(native.get("rows", []), "native action")
    scenes = index(effects.get("rows", []), "scene action")
    texts = index(phrases.get("rows", []), "text")
    engines = index((engine or {}).get("rows", []), "engine action")
    provenance_missing, provenance_mismatches = [], []
    compare_fields(matrix, native, [("dataSegmentSHA256", "dataSegmentSHA256"),
                                    ("originalCodeSHA256", "executableCSsha256")],
                   provenance_missing, provenance_mismatches, "native provenance")
    if not native.get("caseMatrixSHA256"):
        provenance_missing.append("native provenance: caseMatrixSHA256")
    elif native["caseMatrixSHA256"] != matrix_hash:
        provenance_mismatches.append("native provenance: caseMatrixSHA256")
    # Text artifact has no source-resource or revision hashes in its schema.
    provenance_missing.append("text provenance: original resources and engine revision not recorded")
    provenance_missing.append("scene provenance: equivalent full engine starting state and RNG not established")
    provenance_missing.append("selector provenance: condition-table hash not recorded in matrix")
    provenance_missing.append("native action provenance: full RAM image hash not checked against a local image")
    compare_fields(effects, engine or {}, [("engineSource", "engineSource")],
                   provenance_missing, provenance_mismatches, "scene engine revision")
    revisions = {"selector": matrix.get("engineCheckpointRevision"),
                 "scene": effects.get("engineSource")}
    stale = {name: ("unknown" if not value else
                    "same commit; build unverified" if value == current_revision else "historical")
             for name, value in revisions.items()}
    disagreements = index(phrases.get("disagreements", []), "text disagreements")
    rows = []
    for case in sorted(set(trials) | set(origins) | set(scenes) | set(texts) | set(engines)):
        t, n, s, p, e = (source.get(case) for source in (trials, origins, scenes, texts, engines))
        missing, mismatch = [], []
        for label, obj in (("selector", t), ("original action", n),
                           ("engine scene action", s), ("text", p), ("engine action provenance", e)):
            if obj is None:
                missing.append(label)
        if t and n:
            compare_fields(t, n, [("id", "id"), ("offset", "candidate"),
                                  ("character", "speaker"), ("witness", "witness")],
                           missing, mismatch, "selector/original action")
            compare_fields(t.get("native", {}), n, [("selectedOffset", "selected"), ("action", "action")],
                           missing, mismatch, "native selected record")
        if t and s:
            compare_fields(t, s, [("id", "id"), ("offset", "targetOffset"), ("character", "speaker")],
                           missing, mismatch, "selector/scene")
            compare_fields(t.get("engine", {}), s, [("selectedOffset", "offset"), ("action", "action")],
                           missing, mismatch, "engine selected record")
        if t and p:
            compare_fields(t, p, [("id", "id")], missing, mismatch, "selector/text")
            compare_fields(t.get("engine", {}), p, [("selectedOffset", "selectedOffset"),
                           ("packedSentence", "oneBasedSentence"), ("expandedPagesSHA256", "engineTextSHA256")],
                           missing, mismatch, "text selection")
        if n and s:
            compare_fields(n, s, [("selected", "offset"), ("action", "action"),
                                  ("returnStatus", "nativeReturn")], missing, mismatch, "action records")
        if n and e:
            compare_fields(n, e, [("selected", "selected"), ("selectedWasSaid", "selectedWasSaid"),
                                  ("speaker", "speaker"), ("action", "action"),
                                  ("originalDSBeforeHash", "originalBeforeSha256")],
                           missing, mismatch, "native/engine action provenance")
        observed_mismatch = []
        for field in ("targetBranchMatch", "fallbackSelectionMatch", "chosenSentenceIdAndActionMatch",
                      "commonCommitMatch", "localActionResultMatch"):
            if t and t.get(field) is False:
                observed_mismatch.append({"artifact": "selector", "comparison": field,
                                          "classification": "reported difference; investigate"})
        if p and p.get("matches") is False:
            d = disagreements.get(case, {})
            original, candidate = d.get("native"), d.get("engine")
            classification = "unclassified text difference; investigate"
            if isinstance(original, str) and isinstance(candidate, str) and candidate.replace("þ ", "þ") == original:
                classification = "continuation leading spaces only in retained witness"
            observed_mismatch.append({"artifact": "text", "comparison": "native vs engine text hash",
                                      "classification": classification})
        comparison = (s or {}).get("engineAfterQueue", {}).get("comparison", {})
        if comparison.get("comparableSavedFieldsMatch") is False:
            observed_mismatch.append({"artifact": "scene", "comparison": "normalized partial saved fields",
                                      "classification": "reported difference; investigate"})
        # Presence and structural agreement are separate from outcome evidence.
        rows.append({"case": case, "id": t.get("id") if t else None,
                     "physicalOffset": t.get("offset") if t else None,
                     "witness": t.get("witness") if t else None,
                     "alreadySaid": t.get("alreadySaid") if t else None,
                     "selector": t, "nativeAction": n, "engineSceneAction": s, "text": p,
                     "engineActionProvenance": e,
                     "missing": missing, "mismatches": mismatch, "observedMismatches": observed_mismatch,
                     "evidenceLimitations": ["constructed input; reachability unproven",
                         "normalized partial saved fields are not full persistent-state parity",
                         "no original-versus-engine real menu-save comparison established",
                         "original and engine visible rendered gameplay not established"]})
    return {"scope": "historical witness index only; no gameplay outcome is marked verified",
            "revisionCaveat": "Commit identity does not establish a clean source tree or matching compiled binary.",
            "currentRevision": current_revision, "engineRevisions": revisions,
            "revisionStatus": stale, "provenanceMissing": provenance_missing,
            "provenanceMismatches": provenance_mismatches, "cases": rows}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--current-revision", required=True, help="full commit of the engine under test")
    p.add_argument("--evidence-root", type=Path, default=REPO / "notes/temp/des33-condition-parity",
                   help="root of retained local evidence; game data is not included")
    p.add_argument("--matrix", type=Path, help="explicit selector matrix JSON")
    p.add_argument("--native", type=Path, help="explicit native scene-action JSON")
    p.add_argument("--effects", type=Path, help="explicit action comparison JSON")
    p.add_argument("--engine", type=Path, help="explicit engine scene-action JSON")
    p.add_argument("--phrases", type=Path, help="explicit dialogue text comparison JSON")
    p.add_argument("--repo", type=Path, default=REPO, help="repository containing the commit")
    p.add_argument("--original-code", type=Path, help="explicit original code segment for hash check")
    p.add_argument("--original-ds", type=Path, help="explicit original data segment for hash check")
    p.add_argument("--dialogue", type=Path, help="explicit decoded dialogue data for hash check")
    a = p.parse_args()
    root = a.evidence_root
    a.matrix = a.matrix or root / "floppy-callers/matrix.json"
    a.native = a.native or root / "floppy-callers/scene-effects/original/full-cases.json"
    a.effects = a.effects or root / "floppy-callers/scene-effects/comparison-candidate-full.json"
    a.engine = a.engine or root / "floppy-callers/scene-effects/engine/cases-candidate.json"
    a.phrases = a.phrases or root / "floppy-callers/phrase-compare.json"
    a.original_code = a.original_code or root.parent / "des253-credit-clock-dec07/floppy-code-segment.bin"
    a.original_ds = a.original_ds or root.parent / "des282-flight-dec07/native/c16-02-sighting.ds.bin"
    a.dialogue = a.dialogue or root / "floppy-callers/DIALOGUE.data"
    if len(a.current_revision) != 40 or any(c not in "0123456789abcdef" for c in a.current_revision):
        p.error("--current-revision must be a full lowercase 40-character git SHA")
    commit = subprocess.run(["git", "-C", str(a.repo), "cat-file", "-t", a.current_revision],
                            capture_output=True, text=True, check=False)
    if commit.returncode or commit.stdout.strip() != "commit":
        p.error("--current-revision is not an available commit in --repo")
    read = lambda path: json.loads(path.read_text(encoding="utf-8"))
    matrix, native, effects = read(a.matrix), read(a.native), read(a.effects)
    result = manifest(matrix, native, effects, read(a.phrases),
                      sha256(a.matrix), a.current_revision, read(a.engine))
    result["artifactSHA256"] = {name: sha256(path) for name, path in
                                (("matrix", a.matrix), ("native", a.native), ("effects", a.effects),
                                 ("phrases", a.phrases), ("engine", a.engine))}
    for label, path, expected in (("original code", a.original_code, matrix.get("originalCodeSHA256")),
                                  ("original DS", a.original_ds, matrix.get("dataSegmentSHA256")),
                                  ("dialogue", a.dialogue, matrix.get("dialogueSHA256"))):
        if not path.is_file() or not expected:
            result["provenanceMissing"].append(f"{label}: local path or expected hash unavailable")
        elif sha256(path) != expected:
            result["provenanceMismatches"].append(f"{label}: local file hash differs")
    if effects.get("originalEvidence") != "original/full-cases.json":
        result["provenanceMismatches"].append("scene: unexpected original evidence path")
    if not effects.get("nativeSourceDS") or effects.get("nativeSourceDS") != native.get("sourceDS"):
        result["provenanceMismatches"].append("scene: source DS paths differ or are missing")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
