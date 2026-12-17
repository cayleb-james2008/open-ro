"""Tests for scripts/incident_bench.py (frozen SHA-256 incident-replay benchmark)."""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import incident_bench as ib  # noqa: E402


def test_frozen_manifest_has_at_least_eight_cases_and_verifies():
    assert len(ib.CORPUS) >= 8
    res = ib.verify_manifest()
    assert res["ok"] is True
    assert res["case_count"] == len(ib.CORPUS)
    assert res["problems"] == []


def test_manifest_tampering_is_detected():
    tampered_corpus = copy.deepcopy(list(ib.CORPUS))
    tampered_corpus[0]["bad"] += "\n-- tampered\n"
    res = ib.verify_manifest(corpus=tampered_corpus, manifest=ib.FROZEN_MANIFEST)
    assert res["ok"] is False
    assert any("mismatch" in p or "differs" in p for p in res["problems"])

    tampered_manifest = copy.deepcopy(ib.FROZEN_MANIFEST)
    tampered_manifest["corpus_sha256"] = "0" * 64
    res2 = ib.verify_manifest(corpus=ib.CORPUS, manifest=tampered_manifest)
    assert res2["ok"] is False

    # run_benchmark must also fail immediately on manifest tamper
    bench = ib.run_benchmark(corpus=tampered_corpus, manifest=ib.FROZEN_MANIFEST)
    assert bench["ok"] is False
    assert bench["manifest_ok"] is False


def test_benchmark_catches_all_bad_and_zero_false_positives():
    report = ib.run_benchmark()
    assert report["ok"] is True
    assert report["manifest_ok"] is True
    assert report["total_incidents"] >= 8
    assert report["caught"] == report["total_incidents"]
    assert report["missed"] == 0
    assert report["false_positives"] == 0
    assert report["catch_rate"] == 1.0
    assert report["false_positive_rate"] == 0.0
    assert set(report["per_gate"]) == {
        "server_safety_audit",
        "escaped_defect_audit",
        "ui_readability_check",
    }


def test_benchmark_reports_missed_bad_and_good_false_positive():
    # Case 1: bad fixture no longer triggers defect -> missed
    missed_corpus = copy.deepcopy(list(ib.CORPUS))
    missed_corpus[0]["bad"] = missed_corpus[0]["good"]
    missed_manifest = ib.compute_manifest(missed_corpus)
    res_miss = ib.run_benchmark(corpus=missed_corpus, manifest=missed_manifest)
    assert res_miss["ok"] is False
    assert res_miss["missed"] == 1
    assert res_miss["catch_rate"] < 1.0
    assert any("MISSED" in e for e in res_miss["errors"])

    # Case 2: good fixture introduces defect -> false positive
    fp_corpus = copy.deepcopy(list(ib.CORPUS))
    fp_corpus[7]["good"] = fp_corpus[7]["bad"]  # phone_text_under_11pt_floor
    fp_manifest = ib.compute_manifest(fp_corpus)
    res_fp = ib.run_benchmark(corpus=fp_corpus, manifest=fp_manifest)
    assert res_fp["ok"] is False
    assert res_fp["false_positives"] == 1
    assert res_fp["false_positive_rate"] > 0.0
    assert any("FALSE_POSITIVE" in e for e in res_fp["errors"])


def test_cli_verify_manifest_and_json():
    root = Path(__file__).resolve().parents[1]
    script = root / "scripts" / "incident_bench.py"

    r1 = subprocess.run([sys.executable, str(script), "--verify-manifest", "--json"], capture_output=True, text=True, timeout=30)
    assert r1.returncode == 0, r1.stderr
    p1 = json.loads(r1.stdout)
    assert p1["ok"] is True

    r2 = subprocess.run([sys.executable, str(script), "--json"], capture_output=True, text=True, timeout=60)
    assert r2.returncode == 0, r2.stderr
    p2 = json.loads(r2.stdout)
    assert p2["ok"] is True
    assert p2["catch_rate"] == 1.0
    assert p2["false_positive_rate"] == 0.0
