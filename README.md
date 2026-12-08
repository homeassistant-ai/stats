# ha-mcp Statistics Tracking

Weekly statistics for the ha-mcp project.

![Installs per method, PyPI downloads per week and GitHub stars](chart.svg)

Every run adds one row to `stats.csv` and redraws `chart.svg` from it. The
dated `reports/YYYY-MM-DD.md` files are the readable weekly reports.

## stats.csv

One row per run, sorted by date. A second run on the same date updates that
date's row; cells it could not fill keep their earlier value. An empty cell
means the value was not available. Every value is a plain integer except the
dates and `pypi_current_version`.

| Column | Meaning | Source |
|--------|---------|--------|
| `date` | Run date (UTC), `YYYY-MM-DD` | |
| `stars` | GitHub stars | GitHub API |
| `forks` | GitHub forks | GitHub API |
| `open_issues` | Open issues plus open pull requests | GitHub API |
| `clones_14d` | Clones in the last 14 days | GitHub traffic API |
| `unique_cloners_14d` | Unique cloners in the last 14 days | GitHub traffic API |
| `views_14d` | Page views in the last 14 days | GitHub traffic API |
| `unique_visitors_14d` | Unique visitors in the last 14 days | GitHub traffic API |
| `binary_downloads` | Downloads of all GitHub release assets, all time | GitHub API |
| `pypi_current_version` | Newest version on PyPI | pypi.org |
| `pypi_releases` | Number of versions on PyPI | pypi.org |
| `pypi_downloads_window` | Downloads in pypistats' rolling window of daily counts (about 180 days) | pypistats.org |
| `pypi_window_first_day` | First day in that window, `YYYY-MM-DD` | pypistats.org |
| `pypi_window_last_day` | Last day in that window, `YYYY-MM-DD` | pypistats.org |
| `pypi_downloads_total` | All-time downloads up to the window's last day, derived: the window plus the downloads before its first day, interpolated between earlier rows; rows without window dates assume the 181 days before the run date; recomputed for every row on every run | derived |
| `pypi_downloads_week` | Downloads in the last complete Monday to Sunday week before the run date | pypistats.org daily counts |
| `pypi_week_linux` | Same week, Linux | pypistats.org daily counts |
| `pypi_week_macos` | Same week, macOS | pypistats.org daily counts |
| `pypi_week_windows` | Same week, Windows | pypistats.org daily counts |
| `pypi_dev_downloads_week` | Same week, downloads of the dev channel package `ha-mcp-dev` | pypistats.org daily counts |
| `pypi_week_musl` | Same week, Linux musl downloads outside CI: Home Assistant, which runs on Alpine | ClickPy daily counts |
| `pypi_week_standalone` | Same week, macOS, Windows and Linux glibc downloads outside CI: standalone `uvx`/`pip` | ClickPy daily counts |
| `pypi_week_other` | Same week, CI downloads and downloads with no reported system or C library (including PyPI mirror tools) | ClickPy daily counts |
| `ghcr_server` | Pulls of the `ha-mcp` image, all time | GitHub packages page |
| `ghcr_app_amd64` | Pulls of the `ha-mcp-addon-amd64` image, all time | GitHub packages page |
| `ghcr_app_aarch64` | Pulls of the `ha-mcp-addon-aarch64` image, all time | GitHub packages page |
| `component_total` | Installs of the `ha_mcp_tools` custom integration (installed from the Marketplace, formerly HACS, or by hand), in-process server and File & YAML Tools entries together | Home Assistant analytics |
| `component_age_0_30` | Integration installs on a release 0 to 30 days old on the run date | Home Assistant analytics, pypi.org upload dates |
| `component_age_31_90` | Same, 31 to 90 days old | same |
| `component_age_over_90` | Same, over 90 days old | same |
| `app_total` | Installs of the Home Assistant MCP Server app (add-on) | Home Assistant analytics |
| `app_age_0_30` | App installs on a release 0 to 30 days old on the run date | Home Assistant analytics, pypi.org upload dates |
| `app_age_31_90` | Same, 31 to 90 days old | same |
| `app_age_over_90` | Same, over 90 days old | same |
| `app_dev` | Installs of the MCP Server dev app | Home Assistant analytics |
| `proxy` | Installs of the Nabu Casa - Webhook Proxy for HA MCP app, which gives remote access to the MCP Server app; not a separate install method | Home Assistant analytics |
| `proxy_dev` | Installs of the Webhook Proxy dev app | Home Assistant analytics |
| `core_mcp_server` | Installs of Home Assistant's built-in MCP server integration (`mcp_server`), for comparison | Home Assistant analytics |
| `ha_reporting_installs` | Home Assistant installations that report their integrations | Home Assistant analytics |

Notes for reading the data:

- Home Assistant analytics counts opted-in installations only. The app counts
  add the official repository's two app store IDs (`81f33d0f` and
  `a634b1cd`); forks are not counted.
- Standalone installs are not counted as installs: a Docker container run
  outside Home Assistant (for example on k3s or a NAS) or a `uvx`/`pip` install
  never reports to Home Assistant analytics. Their only traces are GHCR pulls
  and PyPI downloads, which also count other traffic.
- PyPI downloads are not `uvx` installs. The Marketplace integration pins an
  exact `ha-mcp` version in its requirements, and Home Assistant downloads it
  from PyPI whenever the installed version does not match: on a first install
  and on each update to a new release. The app and the Docker images are
  built from source and do not download it.
- The `pypi_week_musl`, `pypi_week_standalone` and `pypi_week_other` columns
  come from [ClickPy](https://clickpy.clickhouse.com), ClickHouse's public copy
  of PyPI's download data, which keeps the full history. Their total is
  close to `pypi_downloads_week` but not equal: ClickPy includes PyPI mirror
  tools, which pypistats leaves out. Home Assistant Core installed in a Python
  virtual environment runs on glibc, so its downloads count as standalone; an
  Alpine container running `uvx` counts as Home Assistant. The chart's PyPI
  panel stacks the musl and standalone columns. It draws through a week with
  no run, and leaves a gap at a row whose cells are empty.
- `component_total` includes installs that use only the File & YAML Tools
  entry next to an external server, so it is not the number of in-process
  server users.
- Age columns place a version by its PyPI upload date. A version PyPI does not
  list counts in no age column, and neither do integration versions below
  9.0.0 (numbered separately before the integration joined the server's
  release cycle), so the three columns can add up to less than the total.
- Rows converted from the weekly reports by `backfill.py` have empty age
  columns, because the reports did not record them. The 2026-12-08 row's age
  columns were filled from the analytics data fetched that day.
- GHCR counts include pulls by CI and are rounded on the packages page, so
  they are not charted.
- In the `.md` reports, the row "Total (since inception)" is the pypistats
  window count, not an all-time total (newer reports label it "pypistats
  window"). `pypi_downloads_total` holds the corrected figure; the reports are
  kept as recorded.
- The dev channel is published as the separate package `ha-mcp-dev`, so the
  other PyPI columns count the stable package only. Dev builds are released
  several times a day and a download is one fetch of one version, so dev
  downloads per user are much higher than stable ones.
- `pypi_downloads_week` includes downloads with no reported operating system
  (about 1%), so it is slightly more than the three OS columns added up.
- pypistats keeps about 180 days of daily counts. Weekly columns of earlier
  rows that are empty are filled by later runs while the data still covers
  the week; weekly columns start in June 2026. `pypi_downloads_window` and
  `pypi_downloads_total` of a run where pypistats failed stay empty, unless an
  earlier run on the same date recorded them: a rerun keeps cells it could not
  fill.
- GHCR columns hold what the collection script read from the packages page.
  A count entered by hand in a `.md` report does not reach `stats.csv`.

## Collecting Stats

Run the collection script:

```bash
./scripts/collect-stats.sh
```

This will create a dated markdown file (e.g., `reports/2025-12-15.md`) with all available stats, add a row to `stats.csv` and redraw `chart.svg`.

## Manual Steps Required

GHCR container download counts are **not available via API**. After running the script:

### Option 1: Use Helper Script (Recommended)
```bash
./scripts/update-ghcr-counts.sh [reports/YYYY-MM-DD.md]
```
This script provides guidance and opens the packages page in your browser.

### Option 2: Manual Update
1. Visit https://github.com/orgs/homeassistant-ai/packages?repo_name=ha-mcp
2. Note the download counts for each package
3. Update the "GHCR Container Downloads" section in the generated file

### Option 3: Use Claude Code WebFetch
If you have Claude Code available, ask it to fetch the counts:
```
WebFetch(
  url="https://github.com/orgs/homeassistant-ai/packages?repo_name=ha-mcp",
  prompt="Extract download counts for all ha-mcp packages"
)
```

## Prerequisites

- `gh` CLI authenticated with `read:packages` scope
- `curl`, `python3`, `jq`, `bc`
- Python packages from `requirements.txt` (`pip install -r requirements.txt`)

To add the packages scope:
```bash
gh auth refresh -s read:packages
```

## Schedule

The workflow collects stats every Tuesday at 10:00 UTC and can be started by hand (`workflow_dispatch`).

## Files

- `stats.csv` - One row per run; columns described above
- `chart.svg` - The chart shown at the top of this file
- `reports/YYYY-MM-DD.md` - Weekly stat snapshots
- `uat-stats/` - UAT story evaluation reports
- `scripts/collect-stats.sh` - Automated stats collection script
- `scripts/fetch-ghcr-stats.sh` - Reads GHCR download counts for the collection script
- `scripts/update-ghcr-counts.sh` - Helper to update GHCR download counts
- `scripts/fetch-ghcr-stats.py` - Experimental Python scraper (currently limited by GitHub's dynamic loading)
- `scripts/stats_csv.py` - Builds the `stats.csv` row from the JSON documents the collection script fetched
- `scripts/chart.py` - Draws `chart.svg` from `stats.csv`
- `scripts/backfill.py` - One-time conversion of the weekly reports into `stats.csv` rows
- `tests/` - Offline tests (`python3 -m pytest`), run on pull requests
- `.github/workflows/collect-stats.yml` - Automated weekly collection via GitHub Actions
