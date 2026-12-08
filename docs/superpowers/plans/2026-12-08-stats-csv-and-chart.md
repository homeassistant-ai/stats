# Weekly Stats CSV and Trend Chart Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Each weekly run appends a row to `stats.csv` and redraws a three-panel `chart.svg` shown in the README, with history backfilled from the existing reports.

**Architecture:** `collect-stats.sh` keeps fetching and writing the Markdown report, and also saves every fetched JSON document into a work directory. Python scripts (stdlib plus matplotlib) turn that directory into a CSV row, rebuild PyPI weeks from pypistats daily counts, and draw the chart. Tests run offline against fixture files.

**Tech Stack:** bash, curl, jq, Python 3.14 (same as ha-mcp), matplotlib, pytest.

**Spec:** `docs/superpowers/specs/2026-12-08-stats-csv-and-chart-design.md`

## Global Constraints

- CSV columns and order exactly as listed in the spec's "CSV (`stats.csv`)" section; empty cell for an unavailable value.
- Age groups: 0 to 30 days, 31 to 90 days, over 90 days, by PyPI upload date of the version, on the run date. Component versions below 9.0.0 and versions PyPI does not list count in no group.
- PyPI weekly columns cover the last complete Monday to Sunday week before the run date; a week with fewer than 7 days in pypistats' data is left empty.
- Chart: three panels on one shared time axis, vertical grid line at each month, linear axes, direct labels at line ends; PyPI panel is a stacked area of Linux, macOS, Windows. GHCR is not charted.
- Every source failure leaves empty cells; the report, row and chart are still written.
- Report label "Total (since inception)" becomes "pypistats window (last ~180 days)"; the CSV column is `pypi_downloads_window`, and `pypi_downloads_total` is derived as the spec's "PyPI corrections" section defines. Corrections go to `stats.csv` only; `.md` reports are not edited.
- Tests never reach the network or read the real `stats.csv`.

## Review Focus

- No `stats.csv` yet (first run): the header is written, then the row.
- Same date run twice (manual dispatch after the scheduled run): one row for that date, the newer values.
- Every source down: a row of empty cells except `date` is appended and the chart still draws.
- pypistats rate-limited on run day: next run fills that row's PyPI weekly columns while the daily data still covers the week.
- Chart with only one install point and gaps in PyPI weeks: draws without error, gaps stay gaps (no line or band across them).

---

### Task 1: CSV row building (`stats_csv.py`)

**Files:**
- Create: `stats_csv.py`, `requirements.txt`, `tests/test_stats_csv.py`, `tests/fixtures/inputs/` (one small JSON per source, hand-trimmed from real responses)

**Interfaces:**
- Produces, in `stats_csv.py`:
  - `COLUMNS: list[str]` (spec order)
  - `INPUT_FILES = {"github": "github.json", "pypi": "pypi.json", "overall": "pypistats_overall.json", "system": "pypistats_system.json", "ha_data": "ha_data.json", "ha_custom": "ha_custom.json", "ha_addons": "ha_addons.json", "ghcr": "ghcr.json"}`; a missing or unparsable file means that source is unavailable.
  - `last_complete_week_end(run_date: date) -> date` (the Sunday strictly before `run_date`)
  - `weekly_by_os(daily: list[dict], week_end: date) -> dict[str, int] | None` with keys `total`, `linux`, `macos`, `windows`; `None` when the week has fewer than 7 dates
  - `age_buckets(versions: dict[str, int], released: dict[str, date], run_date: date, min_version: tuple[int, int, int] | None = None) -> tuple[int, int, int]`
  - `build_row(inputs: Path, run_date: date) -> dict[str, str]`
  - `read_rows(path: Path) -> list[dict[str, str]]`, `write_rows(path: Path, rows: list[dict[str, str]]) -> None`
  - `upsert_row(rows: list[dict[str, str]], row: dict[str, str]) -> list[dict[str, str]]` (replaces a row with the same `date`, keeps rows sorted by date)
  - `fill_pypi_weeks(rows: list[dict[str, str]], daily: list[dict]) -> int` (fills empty `pypi_downloads_week`/`pypi_week_*` cells in place; returns how many rows changed)
  - `WINDOW_DAYS = 181`, `FIRST_RELEASE = date(2025, 11, 6)`
  - `fill_pypi_totals(rows: list[dict[str, str]]) -> None` (recomputes `pypi_downloads_total` for every row with a window value, in date order; rows without one stay empty)
  - CLI: `python3 stats_csv.py <inputs_dir> <csv_path> <YYYY-MM-DD>`
- App counts sum slugs `81f33d0f_<slug>` and `a634b1cd_<slug>`; component is `ha_mcp_tools`; Core is `current.integrations.mcp_server`; reporting is `current.reports_integrations`.

- [ ] **Step 1: Write the failing tests** in `tests/test_stats_csv.py`:
  - `test_week_end_is_previous_sunday`: `last_complete_week_end(date(2026,12,8)) == date(2026,12,6)`; `last_complete_week_end(date(2026,12,7)) == date(2026,12,6)`.
  - `test_incomplete_week_is_empty_not_a_false_dip`: daily rows for 6 of the 7 days return `None`; all 7 return per-OS sums and `total` including `null`/`other` categories.
  - `test_age_groups_follow_release_age`: versions `{"9.4.0": 10, "9.2.0": 5, "8.7.0": 3, "1.2.3": 2, "9.5.0": 1}`, released `{"9.4.0": 2026-12-03, "9.2.0": 2026-10-01, "8.7.0": 2026-06-01, "1.2.3": 2025-12-01}` (9.5.0 absent), run 2026-12-08, `min_version=(9,0,0)` gives `(10, 5, 0)`; with `min_version=None` gives `(10, 5, 5)`.
  - `test_row_from_fixture_inputs`: `build_row(fixtures, date(2026,12,8))` has `component_total == "30777"`, `app_total` equal to the two app slugs summed, `core_mcp_server == "62135"`, and every key of `COLUMNS`.
  - `test_unavailable_source_leaves_cells_empty`: an inputs dir without `ha_*.json` gives `""` for every Home Assistant column and still fills `stars`.
  - `test_same_date_replaces_row`: `upsert_row` with an existing `2026-12-08` row returns one row for that date carrying the new values.
  - `test_first_run_writes_header`: `write_rows` to a new path, then `read_rows`, round-trips and the first line equals `",".join(COLUMNS)`.
  - `test_totals_recover_all_time_downloads_from_window_counts`: build a synthetic daily series from 2025-11-06 to 2026-12-07 (growing, e.g. `100 + day_index * 10`), derive weekly rows whose window value is the sum of the 181 days before each row date, run `fill_pypi_totals`, and assert each row's total is within 0.5% of the true cumulative sum to the day before the row date.
  - `test_total_skips_rows_without_window_value`: a middle row with empty window value keeps an empty total, and the rows after it still get totals.
  - `test_failed_run_is_repaired_by_next_daily_data`: a row with empty PyPI weekly cells is filled by `fill_pypi_weeks` when `daily` covers its week, and left empty when it does not.
- [ ] **Step 2: Run** `python3 -m pytest tests/test_stats_csv.py -q`. Expected: fail on import of `stats_csv`.
- [ ] **Step 3: Implement** `stats_csv.py` per the Interfaces block. Release dates from `pypi.json` `releases[v][0]["upload_time_iso_8601"]`; version tuples by splitting `X.Y.Z` (skip anything else). `requirements.txt`: `matplotlib` and `pytest`, pinned to current releases.
- [ ] **Step 4: Run** `python3 -m pytest tests/test_stats_csv.py -q`. Expected: all pass.
- [ ] **Step 5: Revert check.** Break `weekly_by_os`'s 7-day check, `upsert_row`'s date match, and `fill_pypi_totals`'s earlier-total term (use the window value alone) one at a time; the matching test fails each time; restore.
- [ ] **Step 6: Commit** `feat: build a stats.csv row from the fetched sources`.

### Task 2: Wire the weekly job (`collect-stats.sh`, workflows)

**Files:**
- Modify: `collect-stats.sh`, `.github/workflows/collect-stats.yml`
- Create: `.github/workflows/test.yml`

**Interfaces:**
- Consumes: `stats_csv.py` CLI and `INPUT_FILES` names (Task 1); `chart.py` CLI (Task 4) is called only if the file exists, so this task lands first.
- Produces: `collect-stats.sh` writes the files in `INPUT_FILES` into `WORK_DIR="${STATS_WORK_DIR:-$(mktemp -d)}"`, then runs `python3 stats_csv.py "$WORK_DIR" stats.csv "$DATE"` and, when present, `python3 chart.py stats.csv chart.svg`.

- [ ] **Step 1:** In `collect-stats.sh`, have `fetch_json` take an optional output name and save the body (or `{}`) into `$WORK_DIR`; write `github.json` with `jq -n` from the values the script already holds; save `ghcr.json` from `GHCR_JSON`. Fetch `pypistats_system.json` once and reuse it for the report's OS split.
- [ ] **Step 2:** Add `--retry 3 --retry-delay 30` to the pypistats calls in `fetch_json` (curl retries 429 and 5xx). Rename the report row "Total (since inception)" to "pypistats window (last ~180 days)" and drop the now-wrong fallback text "Check pypistats.org manually if rate limited" in favour of `n/a`.
- [ ] **Step 3:** In `collect-stats.yml`: `actions/setup-python` with 3.14, `pip install -r requirements.txt`, and `git add "${DATE}.md" stats.csv chart.svg` (ignore a missing `chart.svg`). `test.yml`: on `pull_request`, same setup, `python3 -m pytest -q`.
- [ ] **Step 4: Verify.** `STATS_WORK_DIR=$(mktemp -d) ./collect-stats.sh` writes the report and a `stats.csv` with a header and one filled row; run it again and `stats.csv` still has one row for today. Point the pypistats URL at `http://127.0.0.1:9` and confirm the run still exits 0 with empty PyPI cells. Serve a 429 from a local `python3 -m http.server`-style stub and confirm curl retries (three extra requests in the stub's log), then remove the stub.
- [ ] **Step 5: Commit** `feat: write stats.csv from the weekly job`.

### Task 3: Backfill from existing reports (`backfill.py`)

**Files:**
- Create: `backfill.py`, `tests/test_backfill.py`, `tests/fixtures/reports/` (copies of `2025-12-08.md`, `2026-01-17.md`, `2026-04-14.md`, `2026-12-08.md`)
- Modify: `stats.csv` (generated, committed)

**Interfaces:**
- Consumes: `COLUMNS`, `read_rows`, `write_rows`, `upsert_row`, `fill_pypi_weeks` (Task 1).
- Produces: `parse_report(md: str, report_date: date) -> dict[str, str]`; CLI `python3 backfill.py <reports_dir> <csv_path>` (fetches pypistats `/system` once for `fill_pypi_weeks`; existing CSV rows win over parsed ones).

- [ ] **Step 1: Write the failing tests** in `tests/test_backfill.py`, one per format the reports used:
  - `test_k_suffix_is_thousands`: the `2026-01-17` fixture gives `ghcr_server == "128000"`.
  - `test_prose_cell_is_empty`: the `2026-04-14` fixture ("Check pypistats.org manually…") gives `pypi_downloads_window == ""`.
  - `test_comma_numbers_and_approximate_values`: `2025-12-08` gives `ghcr_server == "7970"` and `pypi_downloads_window == ""` from `~26,000`.
  - `test_current_layout_maps_every_recorded_value`: the `2026-12-08` fixture fills `stars`, `forks`, traffic, GHCR and the Home Assistant columns it records; columns the report never had are `""`.
- [ ] **Step 2: Run** `python3 -m pytest tests/test_backfill.py -q`. Expected: fail on import.
- [ ] **Step 3: Implement** `parse_report` by reading table rows by label within their `##` section (GHCR `ha-mcp` row is under the GHCR heading only). Numbers: strip `,`; a value starting with `~` is `""`; `k` multiplies by 1000, anything else non-numeric is `""`.
- [ ] **Step 4: Run** the tests. Expected: pass. Revert check: drop the `k` handling, `test_k_suffix_is_thousands` fails; restore.
- [ ] **Step 5: Generate** `python3 backfill.py . stats.csv` (it calls `fill_pypi_totals` after parsing). Check: one row per report date (50 today), `pypi_downloads_total` equals `pypi_downloads_window` up to early May 2026 and is larger afterwards (about 2.65M on 2026-12-02), never decreasing; PyPI weekly columns filled from June 2026 on, `ghcr_server` increases monotonically except where the reports did.
- [ ] **Step 6: Commit** `feat: backfill stats.csv from the weekly reports`.

### Task 4: Chart (`chart.py`) and README

**Files:**
- Create: `chart.py`, `tests/test_chart.py`
- Modify: `README.md`, `chart.svg` (generated)

**Interfaces:**
- Consumes: `read_rows` (Task 1); `stats.csv` from Task 3.
- Produces: `draw(rows: list[dict[str, str]], out: Path) -> None`; CLI `python3 chart.py <csv_path> <svg_path>`.

- [ ] **Step 1: Write the failing tests** in `tests/test_chart.py`, using a temp dir and an in-test list of rows:
  - `test_chart_draws_with_one_install_point_and_pypi_gaps`: three rows, installs only in the last, PyPI weekly empty in the middle row; `draw` writes an SVG containing the three panel titles "Installs per method", "PyPI downloads per week", "GitHub stars".
  - `test_gap_week_is_not_bridged`: with the middle week empty, the PyPI panel draws two separate filled areas, not one (assert on the number of `PolyCollection`s in that axes, via a `draw` helper `_pypi_segments(rows) -> list[list[dict]]` returning contiguous runs).
- [ ] **Step 2: Run** `python3 -m pytest tests/test_chart.py -q`. Expected: fail on import.
- [ ] **Step 3: Implement** `draw` following the spec's Chart section and the sample at `local/stats-chart-panels.png`: panel 1 points/lines for component, app, Webhook Proxy app, Core `mcp_server`; panel 2 `stackplot` per contiguous run from `_pypi_segments`, colours Linux `#257de0`, macOS `#f47230`, Windows `#00b894`, a legend plus end labels; panel 3 stars. Month locator for x ticks and vertical grid, `matplotlib.use("Agg")`.
- [ ] **Step 4: Run** the tests. Expected: pass. Revert check: make `_pypi_segments` return one run; `test_gap_week_is_not_bridged` fails; restore.
- [ ] **Step 5:** Generate `python3 chart.py stats.csv chart.svg` and open it: labels do not collide, month lines visible, last point dated today.
- [ ] **Step 6:** README: embed `chart.svg` at the top, add a "stats.csv columns" table (column, meaning, source, unit) covering every entry of `COLUMNS`; note GHCR counts include CI pulls and are not charted, and that the `.md` reports' PyPI figure before this change is the pypistats window count, corrected in `stats.csv`.
- [ ] **Step 7: Run** `python3 -m pytest -q` (all tests). Expected: pass.
- [ ] **Step 8: Commit** `feat: draw the weekly trend chart and document stats.csv`.
