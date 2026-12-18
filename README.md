# Service Usage Dashboard — "A dashboard someone can act on"

A small API + page that helps an operations lead decide whether a service is
healthy or needs a look. Data: one row per service per day, 1–30 Oct 2026
(`service-usage.json`, 241 rows).

## Run it (one command)

```bash
python3 server.py
```

Then open http://localhost:8000 — no pip installs, no build step, Python
standard library only. Stop with Ctrl+C.

## What it shows

* **Four headline numbers** — total requests (44,817,354), total errors
  (168,255), overall error rate (0.38%), total cost ($16,860.28, valid rows
  only). These answer "how big is the problem, overall?"
* **Per-service table** — requests, errors, error rate, average p95, total
  cost, and a verdict per service.
* **Verdict rules (shown in the UI):** "Needs a look" if error rate ≥ 1%,
  or average p95 ≥ 500 ms, or the error rate in the last 7 days is ≥ 2×
  the first 7 days. Otherwise "Healthy".
* **Service filter** (dropdown), **date-range filter**, and a **search box**.
* **Daily trend chart** for the selected service (blue bars = requests,
  red line = errors).
* **A callout the page makes on its own:** search's error rate rose from
  0.63% (first 7 days) to 2.70% (last 7 days) — it is getting worse, and
  the page says so at the top.

## API

| Endpoint | What it returns |
|---|---|
| `GET /` | The dashboard page |
| `GET /api/summary` | Totals, per-service stats, anomalies |
| `GET /api/services` | List of service names |
| `GET /api/series?service=X&from=YYYY-MM-DD&to=YYYY-MM-DD` | Daily rows + summary for one service |

## Per-service numbers (cleaned data)

| Service | Requests | Errors | Error rate | Avg p95 (ms) | Cost (USD) | Verdict |
|---|---|---|---|---|---|---|
| auth-api | 4,753,407 | 9,808 | 0.21% | 97.2 | 1,083.92 | Healthy |
| ledger | 1,856,519 | 3,743 | 0.20% | 155.1 | 1,636.14 | Healthy |
| media-resize | 1,478,782 | 12,276 | 0.83% | 427.6 | 2,031.76 | Healthy |
| notifications | 10,581,698 | 33,476 | 0.32% | 62.9 | 933.72 | Healthy |
| payments-api | 3,038,973 | 10,828 | 0.36% | 175.7 | 2,574.97 | Healthy |
| reports | 318,140 | 3,109 | 0.98% | 933.9 | 1,447.10 | Needs a look (p95 ≥ 500 ms) |
| search | 6,930,654 | 79,002 | 1.14% | 455.0 | 3,314.21 | Needs a look (error rate ≥ 1%, and getting worse) |
| web-gateway | 15,859,181 | 16,013 | 0.10% | 44.9 | 3,838.46 | Healthy |

Two things worth acting on: **search** (errors and p95 climb sharply from
21 Oct — errors 2,826 on 21 Oct → 9,911 on 30 Oct, p95 335 ms → 1,389 ms)
and **reports** (slowest service by far, avg p95 934 ms, though its error
rate is flat and just under 1%).

## Rough edges in the data — found, handled, and shown

All of these were verified in the file (not assumed) and are listed in the
UI under "Data notes", with the same wording in `/api/summary`:

1. **Duplicate row** — payments-api, 2026-10-12, appears twice identically.
   One copy is dropped (241 → 240 rows).
2. **Missing p95** — `p95_ms` is null for media-resize 2026-10-05 and
   auth-api 2026-10-15. Treated as missing: excluded from p95 averages
   (media-resize's average is over 29 days, not 30) and counted, not
   treated as 0.
3. **Negative cost** — search, 2026-10-09, cost_usd −130.28. A negative
   cost is invalid, so it is excluded from cost totals and flagged (not
   counted as a refund).
4. **"Payments-API" casing, 2026-10-19** — service name with capital
   letters, normalised to `payments-api`. Its traffic (588,035 requests,
   p95 46 ms) looks like web-gateway's — and web-gateway is absent that
   day — but it is **kept under payments-api and flagged**, not silently
   reassigned, because reassigning would be guessing.
5. **Out-of-order row** — ledger, 2026-10-25, is filed in the JSON among
   the 2026-10-26 rows. Rows are sorted by (date, service) on load, so
   the series is correct.

## Tests

```bash
python3 test_data.py
```

14 checks, no pytest needed. They cover: dedupe (241 → 240, the duplicate
is payments-api 2026-10-12), null-p95 handling (media-resize average over
29 values), negative-cost exclusion, service-name normalisation, and
error-rate math (error rate = errors / requests, verified for search).

## What I'd change with more time

* Alerting: a daily check that pages someone when a service's error rate
  crosses 1% or doubles week-on-week, instead of needing a human to open
  the dashboard.
* Per-region breakdown (the data has a `region` field) — a bad deploy in
  one region currently hides inside the global numbers.
* Cost per 1,000 requests, so a service that is simply big (web-gateway)
  is not confused with a service that is expensive.
