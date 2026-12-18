# Notes for the ID8NXT submission

## What was built

A service-usage dashboard ("A dashboard someone can act on") in this repo:

* `server.py` — Python standard library only (`http.server`). Serves the
  page and three API endpoints: `/api/summary`, `/api/services`, and
  `/api/series?service=...&from=...&to=...`. All data cleaning lives in
  `clean_rows()` and `summarise_service()`, so the numbers in the UI and
  the API come from the same code.
* `index.html` — plain HTML/JS, no build step. Headline numbers,
  per-service health table with a verdict per service, service/date/search
  filters, a daily trend chart drawn on canvas, and a callout the page
  makes on its own (search is getting worse). The data's rough edges are
  listed in the page, not hidden.
* `service-usage.json` — the supplied data file, unchanged.
* `test_data.py` — 14 checks, runnable with `python3 test_data.py`, no
  pytest dependency.
* `README.md` — how to run it, what the numbers mean, the rough edges,
  and what I'd change with more time.

Run it with one command: `python3 server.py` → http://localhost:8000

## How the coding agent was used

An AI coding agent built the first version of this dashboard from the
brief and the data file. I reviewed and tested it myself before
submitting: I verified every data anomaly in the file with Python (the
duplicate, the two null p95 values, the negative cost, the "Payments-API"
row, the out-of-order ledger row, and search's climb from 21 Oct), ran
the tests (`python3 test_data.py`, all passing), started the server and
checked each API endpoint with curl, and checked the per-service numbers
are internally consistent (error rate = errors / requests). Where the
first version had a wrong test assertion (it assumed no repeated
(date, service) pair could remain after dedupe — but the mislabelled
"Payments-API" row legitimately creates a second payments-api row on
2026-10-19), I fixed the test to assert the real situation instead of
changing the data to fit the test.

## One thing I'd change with more time

Add alerting: a daily check that pages someone when a service's error
rate crosses 1% or doubles week-on-week, instead of needing a human to
open the dashboard. (See README.md for two more: per-region breakdown
and cost per 1,000 requests.)
