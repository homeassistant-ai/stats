# Weekly stats as CSV, with one trend chart

## Intent

Maintainers decide the project's direction (for example, whether to retire an
install method) from usage trends, not issue counts. The weekly Markdown
reports cannot show a trend without scraping tables, and Home Assistant
analytics publishes only a current snapshot, so its history exists only if this
job records it. The first reader is Claude Code answering questions from the
data; the second is a person glancing at a chart.

## Goals

- One row per weekly run in `stats.csv`, plain numbers, empty cell when a
  value is unavailable.
- One chart, `chart.svg`, redrawn every run and shown in the README.
- A README description of every CSV column, so an agent reads the file
  without guessing.
- History backfilled from the existing weekly reports.

## Non-goals

- Charting GHCR pulls. The counter cannot separate CI pulls from user pulls
  and its step changes are unexplained, so it stays in the CSV and report only.
- Telemetry, issue parsing, or any source beyond what the job reads today.
- Replacing the weekly Markdown report.

## Anti-goals

- A chart that mixes units on one axis, or a log axis.
- Columns whose meaning changes from week to week (for example "latest
  version" counts that drop after every release).

## Approaches

1. **Job draws the chart, README shows it (chosen).** matplotlib in the
   workflow, about 100 lines. Always current, visible on the repo page.
2. Mermaid `xychart` in the README. No image tooling, but no legend, so
   several lines on one chart are unreadable.
3. No stored chart; ask Claude Code when needed. No quick overview.

## Design

### CSV (`stats.csv`)

One row per run, appended; the header is written when the file is new.
Columns, in order:

- `date`
- GitHub: `stars`, `forks`, `open_issues`, `clones_14d`, `unique_cloners_14d`,
  `views_14d`, `unique_visitors_14d`, `binary_downloads`
- PyPI: `pypi_current_version`, `pypi_releases`, `pypi_downloads_window`,
  `pypi_downloads_total`,
  `pypi_downloads_week`, `pypi_week_linux`, `pypi_week_macos`,
  `pypi_week_windows`
- GHCR: `ghcr_server`, `ghcr_app_amd64`, `ghcr_app_aarch64`
- Home Assistant analytics (opted-in installs): `component_total`,
  `component_age_0_30`, `component_age_31_90`, `component_age_over_90`,
  `app_total`, `app_age_0_30`, `app_age_31_90`, `app_age_over_90`,
  `app_dev`, `proxy`, `proxy_dev`, `core_mcp_server`, `ha_reporting_installs`

Age columns count installs by the age of the release they run, on the run
date, using each release's PyPI upload date. A version that PyPI does not list
counts in no age column, so the three may sum to less than the total. The
component numbered its versions separately before 9.0.0 (server and component
release in lockstep since then), so component versions below 9.0.0 also count
in no age column.

A second run on the same date updates that date's row; cells it could not
fill keep their earlier value.

`pypi_downloads_week` and the per-OS columns cover the last complete Monday to
Sunday week, summed from pypistats daily counts.

### PyPI corrections

- The report's "Total (since inception)" is a sum over pypistats' rolling
  window of daily counts (181 days when measured on 2026-12-08), not a total.
  Rename it "pypistats window (last ~180 days)"; the CSV stores it as
  `pypi_downloads_window`.
- `pypi_downloads_total` is the real all-time total, derived from the history:
  total on run date D = window count on D + total at the end of the day
  before D's window starts. That earlier total is read from the CSV,
  interpolated linearly between the two nearest rows that have a total, and is
  0 before the first release (2025-11-06). The column is recomputed for every
  row on every run, so the backfilled history is corrected the same way.
  Reports up to early May 2026 need no correction (the package was younger
  than the window); later ones under-count by roughly 12% by December 2026.
- Corrected numbers live in `stats.csv` only. The archived weekly `.md`
  reports stay as recorded; the README says their PyPI figure before this
  change is the window count.
- The first report (2025-12-08) recorded an approximate `~26,000` from
  another source; values written with `~` are treated as unavailable.
- Each pypistats call retries with a pause before falling back to empty.
- Each run also fills the PyPI weekly columns of earlier rows that are empty,
  for weeks pypistats' daily data still covers, so a failed run is repaired
  by the next one.

### Chart (`chart.svg`)

Three panels stacked on one time axis, a vertical grid line at every month,
normal (linear) axes, direct labels at line ends:

1. Installs per method: component, app, Webhook Proxy app, Core `mcp_server`.
2. PyPI downloads per week as a stacked area: Linux, macOS, Windows. Downloads
   with no reported system (about 1%) are not drawn; the end label shows the
   weekly total.
3. GitHub stars.

Drawn by `chart.py` from `stats.csv` after the row is added. The workflow
installs matplotlib and commits `stats.csv`, `chart.svg` and the dated report.

### Backfill (one-time)

`backfill.py` parses the existing `YYYY-MM-DD.md` reports into rows (values
they recorded, empty for the rest; "128k"-style and "TODO" or prose cells
handled), and fills PyPI weekly columns from pypistats daily data for the
weeks it still covers (from June 2026).

### Failure handling

As in the current script: every source falls back to an empty value, and the
row, report and chart are still written.

## Left to the builder

- Where the age-bucket and CSV logic lives (shell plus jq, or a small Python
  script called by `collect-stats.sh`).
- Chart styling details within the rules above.
- Whether the late-November drop across all operating systems in the PyPI
  sample is missing pypistats days; if so, mark those weeks empty rather than
  plotting a false dip.
