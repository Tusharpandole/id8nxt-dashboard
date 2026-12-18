#!/usr/bin/env python3
"""Service-usage dashboard API + static page. Python standard library only.

Run:  python3 server.py        (serves http://localhost:8000)

Endpoints:
  GET /                                   the dashboard page (index.html)
  GET /api/summary                        totals + per-service stats + anomalies
  GET /api/services                       list of service names
  GET /api/series?service=X&from=YYYY-MM-DD&to=YYYY-MM-DD
                                          daily rows for one service (+ trend)

Data handling (see README.md for the full story):
  * exact duplicate rows are dropped (1 duplicate found)
  * service names are lower-cased ("Payments-API" -> "payments-api")
  * null p95_ms is treated as missing: excluded from averages, counted
  * negative cost_usd is invalid: excluded from cost totals, flagged
  * rows are sorted by (date, service) so an out-of-order row cannot
    skew the series
"""
import json
import os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(HERE, "service-usage.json")

# Health thresholds (also shown in the UI so a reader can argue with them).
ERROR_RATE_ALERT_PCT = 1.0    # error rate >= 1%  -> needs a look
P95_ALERT_MS = 500            # average p95 >= 500 ms -> needs a look
WORSENING_FACTOR = 2.0        # error rate in last 7 days >= 2x first 7 days


def load_raw():
    """Read the JSON file exactly as supplied."""
    with open(DATA_FILE, encoding="utf-8") as f:
        return json.load(f)


def clean_rows(rows):
    """Clean the raw rows. Returns (cleaned_rows, anomalies).

    anomalies is a list of dicts describing every rough edge found,
    so the UI can show them instead of silently hiding them.
    """
    anomalies = []
    seen = set()
    cleaned = []
    for row in rows:
        key = (row["date"], row["service"].lower(), row["region"],
               row["requests"], row["errors"], row["p95_ms"],
               row["cost_usd"])
        if key in seen:
            anomalies.append({
                "type": "duplicate",
                "date": row["date"], "service": row["service"].lower(),
                "detail": "Exact duplicate of another row; dropped.",
            })
            continue
        seen.add(key)
        r = dict(row)
        if r["service"] != r["service"].lower():
            anomalies.append({
                "type": "service-casing",
                "date": r["date"], "service": r["service"].lower(),
                "detail": ("Service written as %r; normalised to %r. "
                           "Note: this row's traffic (588k requests, "
                           "p95 46 ms) looks like web-gateway's, which is "
                           "absent that day — kept under payments-api, "
                           "not silently reassigned." % (row["service"],
                                                         r["service"].lower())),
            })
            r["service"] = r["service"].lower()
        if r["p95_ms"] is None:
            anomalies.append({
                "type": "missing-p95",
                "date": r["date"], "service": r["service"],
                "detail": "p95_ms is null; excluded from p95 averages.",
            })
        if r["cost_usd"] is not None and r["cost_usd"] < 0:
            anomalies.append({
                "type": "negative-cost",
                "date": r["date"], "service": r["service"],
                "detail": ("cost_usd is %.2f (negative); excluded from "
                           "cost totals as invalid." % r["cost_usd"]),
            })
            r["cost_usd"] = None  # invalid -> treat as missing, not as a refund
        cleaned.append(r)
    cleaned.sort(key=lambda r: (r["date"], r["service"]))
    return cleaned, anomalies


def _error_rate(rows):
    req = sum(r["requests"] for r in rows)
    err = sum(r["errors"] for r in rows)
    return (100.0 * err / req) if req else 0.0


def summarise_service(rows):
    """Per-service numbers from cleaned rows. Returns a dict."""
    req = sum(r["requests"] for r in rows)
    err = sum(r["errors"] for r in rows)
    p95s = [r["p95_ms"] for r in rows if r["p95_ms"] is not None]
    costs = [r["cost_usd"] for r in rows if r["cost_usd"] is not None]
    error_rate = (100.0 * err / req) if req else 0.0
    avg_p95 = (sum(p95s) / len(p95s)) if p95s else None
    # Worsening trend: error rate of the last 7 days vs the first 7 days.
    dates = sorted({r["date"] for r in rows})
    first7 = [r for r in rows if r["date"] in dates[:7]]
    last7 = [r for r in rows if r["date"] in dates[-7:]]
    rate_first7 = _error_rate(first7)
    rate_last7 = _error_rate(last7)
    worsening = (rate_first7 > 0 and rate_last7 >= WORSENING_FACTOR * rate_first7)
    verdict = "Healthy"
    reasons = []
    if error_rate >= ERROR_RATE_ALERT_PCT:
        verdict = "Needs a look"
        reasons.append("error rate %.2f%% is at/above %.1f%%"
                       % (error_rate, ERROR_RATE_ALERT_PCT))
    if avg_p95 is not None and avg_p95 >= P95_ALERT_MS:
        verdict = "Needs a look"
        reasons.append("average p95 %.0f ms is at/above %d ms"
                       % (avg_p95, P95_ALERT_MS))
    if worsening:
        verdict = "Needs a look"
        reasons.append("error rate rose from %.2f%% (first 7 days) to %.2f%% "
                       "(last 7 days)" % (rate_first7, rate_last7))
    return {
        "service": rows[0]["service"],
        "days": len(dates),
        "requests": req,
        "errors": err,
        "error_rate_pct": round(error_rate, 3),
        "avg_p95_ms": round(avg_p95, 1) if avg_p95 is not None else None,
        "missing_p95_days": len(rows) - len(p95s),
        "total_cost_usd": round(sum(costs), 2),
        "error_rate_first7_pct": round(rate_first7, 3),
        "error_rate_last7_pct": round(rate_last7, 3),
        "worsening": worsening,
        "verdict": verdict,
        "verdict_reasons": reasons,
    }


def build_summary():
    raw = load_raw()
    rows, anomalies = clean_rows(raw)
    services = {}
    for r in rows:
        services.setdefault(r["service"], []).append(r)
    per_service = [summarise_service(services[s]) for s in sorted(services)]
    return {
        "date_range": [rows[0]["date"], rows[-1]["date"]],
        "rows_raw": len(raw),
        "rows_after_cleaning": len(rows),
        "duplicates_removed": len(raw) - len(rows),
        "total_requests": sum(r["requests"] for r in rows),
        "total_errors": sum(r["errors"] for r in rows),
        "total_cost_usd": round(sum(r["cost_usd"] for r in rows
                                    if r["cost_usd"] is not None), 2),
        "services": per_service,
        "anomalies": anomalies,
    }


def series_for(service, date_from=None, date_to=None):
    raw = load_raw()
    rows, _ = clean_rows(raw)
    rows = [r for r in rows if r["service"] == service]
    if date_from:
        rows = [r for r in rows if r["date"] >= date_from]
    if date_to:
        rows = [r for r in rows if r["date"] <= date_to]
    return rows


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=HERE, **kwargs)

    def _send_json(self, payload, status=200):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802 - http.server naming
        parsed = urlparse(self.path)
        if parsed.path == "/api/summary":
            self._send_json(build_summary())
        elif parsed.path == "/api/services":
            raw = load_raw()
            rows, _ = clean_rows(raw)
            self._send_json(sorted({r["service"] for r in rows}))
        elif parsed.path == "/api/series":
            q = parse_qs(parsed.query)
            service = (q.get("service") or [None])[0]
            if not service:
                self._send_json({"error": "missing ?service="}, status=400)
                return
            rows = series_for(service, q.get("from", [None])[0],
                              q.get("to", [None])[0])
            if not rows:
                self._send_json({"error": "unknown service or no rows "
                                 "in range"}, status=404)
                return
            self._send_json({
                "service": service,
                "rows": rows,
                "summary": summarise_service(rows),
            })
        else:
            super().do_GET()

    def log_message(self, *args):  # keep the console quiet
        pass


def main():
    server = ThreadingHTTPServer(("127.0.0.1", 8000), Handler)
    print("Dashboard at http://localhost:8000  (Ctrl+C to stop)")
    server.serve_forever()


if __name__ == "__main__":
    main()
