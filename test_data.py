#!/usr/bin/env python3
"""Small tests for the data handling in server.py. No pytest needed.

Run:  python3 test_data.py
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from server import clean_rows, load_raw, summarise_service

FAILURES = []


def check(name, condition, detail=""):
    print(("PASS " if condition else "FAIL ") + name + ((" — " + detail) if detail and not condition else ""))
    if not condition:
        FAILURES.append(name)


def test_dedupe():
    raw = load_raw()
    rows, anomalies = clean_rows(raw)
    check("raw file has 241 rows", len(raw) == 241, f"got {len(raw)}")
    check("exactly 1 duplicate removed (241 -> 240)",
          len(rows) == 240, f"got {len(rows)}")
    dupes = [a for a in anomalies if a["type"] == "duplicate"]
    check("duplicate is payments-api on 2026-10-12",
          len(dupes) == 1 and dupes[0]["date"] == "2026-10-12"
          and dupes[0]["service"] == "payments-api",
          str(dupes))
    # After normalising "Payments-API", 2026-10-19 has TWO payments-api
    # rows (the normal one + the mislabelled one). That is the casing
    # anomaly itself, not a missed duplicate — exact duplicates are gone,
    # and this pair is the only repeated (date, service) pair.
    from collections import Counter
    pairs = Counter((r["date"], r["service"]) for r in rows)
    repeated = {p: n for p, n in pairs.items() if n > 1}
    check("only repeated (date, service) pair is 2026-10-19 payments-api",
          repeated == {("2026-10-19", "payments-api"): 2},
          str(repeated))


def test_null_p95():
    raw = load_raw()
    rows, _ = clean_rows(raw)
    media = [r for r in rows if r["service"] == "media-resize"]
    p95s = [r["p95_ms"] for r in media if r["p95_ms"] is not None]
    check("media-resize has 1 null p95 (2026-10-05), 29 real values",
          len(p95s) == 29, f"got {len(p95s)}")
    summary = summarise_service(media)
    expected = round(sum(p95s) / len(p95s), 1)
    check("avg p95 excludes the null (mean of 29, not 30)",
          summary["avg_p95_ms"] == expected,
          f"got {summary['avg_p95_ms']}, expected {expected}")
    check("missing_p95_days is counted", summary["missing_p95_days"] == 1,
          str(summary["missing_p95_days"]))


def test_negative_cost_and_casing():
    raw = load_raw()
    rows, anomalies = clean_rows(raw)
    neg = [a for a in anomalies if a["type"] == "negative-cost"]
    check("negative cost flagged (search, 2026-10-09)",
          len(neg) == 1 and neg[0]["date"] == "2026-10-09",
          str(neg))
    search = [r for r in rows if r["service"] == "search"]
    bad = [r for r in search if r["date"] == "2026-10-09"][0]
    check("negative cost excluded from totals (set to missing)",
          bad["cost_usd"] is None)
    casing = [a for a in anomalies if a["type"] == "service-casing"]
    check("'Payments-API' normalised to payments-api",
          len(casing) == 1 and casing[0]["service"] == "payments-api",
          str(casing))
    check("no service name has upper-case left",
          all(r["service"] == r["service"].lower() for r in rows))


def test_error_rate_math():
    raw = load_raw()
    rows, _ = clean_rows(raw)
    search = [r for r in rows if r["service"] == "search"]
    summary = summarise_service(search)
    expected = round(100.0 * sum(r["errors"] for r in search)
                     / sum(r["requests"] for r in search), 3)
    check("error rate = errors / requests (search)",
          summary["error_rate_pct"] == expected,
          f"got {summary['error_rate_pct']}, expected {expected}")
    check("search is flagged worsening (last 7d >> first 7d)",
          summary["worsening"] is True)
    check("search verdict is 'Needs a look'",
          summary["verdict"] == "Needs a look", summary["verdict"])


if __name__ == "__main__":
    test_dedupe()
    test_null_p95()
    test_negative_cost_and_casing()
    test_error_rate_math()
    print()
    if FAILURES:
        print(f"{len(FAILURES)} test(s) FAILED: {FAILURES}")
        sys.exit(1)
    print("All tests passed.")
