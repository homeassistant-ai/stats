"""Turn the JSON documents fetched by collect-stats.sh into a stats.csv row.

Usage: python3 scripts/stats_csv.py <inputs_dir> <csv_path> <YYYY-MM-DD>
"""

import csv
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

COLUMNS = [
    "date",
    "stars", "forks", "open_issues", "clones_14d", "unique_cloners_14d",
    "views_14d", "unique_visitors_14d", "binary_downloads",
    "pypi_current_version", "pypi_releases", "pypi_downloads_window",
    "pypi_window_first_day", "pypi_window_last_day", "pypi_downloads_total",
    "pypi_downloads_week", "pypi_week_linux", "pypi_week_macos",
    "pypi_week_windows", "pypi_dev_downloads_week",
    "pypi_week_musl", "pypi_week_standalone", "pypi_week_other",
    "ghcr_server", "ghcr_app_amd64", "ghcr_app_aarch64",
    "component_total", "component_age_0_30", "component_age_31_90",
    "component_age_over_90",
    "app_total", "app_age_0_30", "app_age_31_90", "app_age_over_90",
    "app_dev", "proxy", "proxy_dev", "core_mcp_server", "ha_reporting_installs",
]

INPUT_FILES = {
    "github": "github.json",
    "pypi": "pypi.json",
    "overall": "pypistats_overall.json",
    "system": "pypistats_system.json",
    "dev_overall": "pypistats_dev_overall.json",
    "clickpy": "clickpy_daily.json",
    "ha_data": "ha_data.json",
    "ha_custom": "ha_custom.json",
    "ha_addons": "ha_addons.json",
    "ghcr": "ghcr.json",
}

# Days of daily counts pypistats keeps, ending the day before the run; used
# for rows that do not record the window's dates.
WINDOW_DAYS = 181
FIRST_RELEASE = date(2025, 11, 6)

# Home Assistant app store slug prefixes of the official repository: the first
# 8 hex digits of sha1 of its URL, without and with ".git".
APP_PREFIXES = ("81f33d0f", "a634b1cd")
# The component numbered its versions separately before it joined the
# server's release cycle at 9.0.0.
COMPONENT_MIN_VERSION = (9, 0, 0)

PYPI_WEEK_COLUMNS = {
    "pypi_downloads_week": "total",
    "pypi_week_linux": "linux",
    "pypi_week_macos": "macos",
    "pypi_week_windows": "windows",
}
# The dev channel is published as the separate package ha-mcp-dev.
DEV_WEEK_COLUMNS = {"pypi_dev_downloads_week": "total"}
OS_CATEGORIES = {"Linux": "linux", "Darwin": "macos", "Windows": "windows"}
# ClickPy daily counts split by who downloads: Home Assistant runs on Alpine
# (musl), standalone uvx/pip runs on macOS, Windows or glibc Linux.
SOURCE_WEEK_COLUMNS = {
    "pypi_week_musl": "musl",
    "pypi_week_standalone": "standalone",
    "pypi_week_other": "other",
}


def _load(inputs: Path, source: str) -> dict:
    try:
        data = json.loads((inputs / INPUT_FILES[source]).read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _cell(value) -> str:
    if value is None or isinstance(value, bool):
        return ""
    if isinstance(value, (int, float)):
        return str(int(value))
    return str(value)


def _version_tuple(version: str) -> tuple[int, int, int] | None:
    parts = version.split(".")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        return None
    return int(parts[0]), int(parts[1]), int(parts[2])


def last_complete_week_end(run_date: date) -> date:
    """The Sunday strictly before run_date."""
    return run_date - timedelta(days=run_date.weekday() + 1)


def _week(daily: list[dict], week_end: date) -> list[dict] | None:
    """The Monday-Sunday rows ending at week_end; None unless all 7 days exist."""
    first = (week_end - timedelta(days=6)).isoformat()
    last = week_end.isoformat()
    week = [r for r in daily if first <= r.get("date", "") <= last]
    if len({r["date"] for r in week}) < 7:
        return None
    return week


def weekly_by_os(daily: list[dict], week_end: date) -> dict[str, int] | None:
    """Monday-Sunday sums ending at week_end; None unless all 7 days exist."""
    week = _week(daily, week_end)
    if week is None:
        return None
    sums = {"total": 0, "linux": 0, "macos": 0, "windows": 0}
    for r in week:
        sums["total"] += r["downloads"]
        key = OS_CATEGORIES.get(r.get("category"))
        if key:
            sums[key] += r["downloads"]
    return sums


def _source(r: dict) -> str:
    if r.get("ci") == "true":
        return "other"
    system, libc = r.get("system"), r.get("libc")
    if system == "Linux" and libc == "musl":
        return "musl"
    if system in ("Darwin", "Windows") or (system == "Linux" and libc == "glibc"):
        return "standalone"
    return "other"


def weekly_by_source(daily: list[dict], week_end: date) -> dict[str, int] | None:
    """Monday-Sunday sums of ClickPy daily counts by source; None unless all
    7 days exist."""
    week = _week(daily, week_end)
    if week is None:
        return None
    sums = {"musl": 0, "standalone": 0, "other": 0}
    for r in week:
        sums[_source(r)] += r["downloads"]
    return sums


def age_buckets(
    versions: dict[str, int],
    released: dict[str, date],
    run_date: date,
    min_version: tuple[int, int, int] | None = None,
) -> tuple[int, int, int]:
    """Installs on releases 0-30, 31-90 and over 90 days old on run_date."""
    buckets = [0, 0, 0]
    for version, count in versions.items():
        when = released.get(version)
        parsed = _version_tuple(version)
        if when is None or parsed is None:
            continue
        if min_version is not None and parsed < min_version:
            continue
        age = (run_date - when).days
        buckets[0 if age <= 30 else 1 if age <= 90 else 2] += count
    return buckets[0], buckets[1], buckets[2]


def _release_dates(pypi: dict) -> dict[str, date]:
    released = {}
    for version, files in (pypi.get("releases") or {}).items():
        if files:
            stamp = files[0]["upload_time_iso_8601"]
            released[version] = datetime.fromisoformat(stamp).date()
    return released


def _merged_app(addons: dict, slug: str) -> dict | None:
    entries = [addons[f"{p}_{slug}"] for p in APP_PREFIXES if f"{p}_{slug}" in addons]
    if not entries:
        return None
    versions: dict[str, int] = {}
    for entry in entries:
        for v, n in (entry.get("versions") or {}).items():
            versions[v] = versions.get(v, 0) + n
    return {"total": sum(e.get("total", 0) for e in entries), "versions": versions}


def _set_ages(row: dict, prefix: str, groups: tuple[int, int, int]) -> None:
    for name, n in zip(("0_30", "31_90", "over_90"), groups):
        row[f"{prefix}_age_{name}"] = str(n)


def build_row(inputs: Path, run_date: date) -> dict[str, str]:
    row = dict.fromkeys(COLUMNS, "")
    row["date"] = run_date.isoformat()

    github = _load(inputs, "github")
    for column in COLUMNS[1:9]:
        row[column] = _cell(github.get(column))

    pypi = _load(inputs, "pypi")
    released = _release_dates(pypi)
    row["pypi_current_version"] = _cell((pypi.get("info") or {}).get("version"))
    if pypi.get("releases"):
        row["pypi_releases"] = str(len(pypi["releases"]))

    overall = _load(inputs, "overall").get("data") or []
    if overall:
        row["pypi_downloads_window"] = str(sum(r["downloads"] for r in overall))
        days = sorted(r["date"] for r in overall)
        row["pypi_window_first_day"], row["pypi_window_last_day"] = days[0], days[-1]
    fill_pypi_weeks([row], _load(inputs, "system").get("data") or [])
    fill_pypi_weeks([row], _load(inputs, "dev_overall").get("data") or [],
                    DEV_WEEK_COLUMNS)
    fill_pypi_weeks([row], _load(inputs, "clickpy").get("data") or [],
                    SOURCE_WEEK_COLUMNS, weekly_by_source)

    ghcr = _load(inputs, "ghcr")
    row["ghcr_server"] = _cell(ghcr.get("ha-mcp"))
    row["ghcr_app_amd64"] = _cell(ghcr.get("ha-mcp-addon-amd64"))
    row["ghcr_app_aarch64"] = _cell(ghcr.get("ha-mcp-addon-aarch64"))

    component = _load(inputs, "ha_custom").get("ha_mcp_tools")
    if component:
        row["component_total"] = _cell(component.get("total"))
        if released:
            _set_ages(row, "component", age_buckets(
                component.get("versions") or {}, released, run_date,
                COMPONENT_MIN_VERSION))

    addons = _load(inputs, "ha_addons")
    app = _merged_app(addons, "ha_mcp")
    if app:
        row["app_total"] = str(app["total"])
        if released:
            _set_ages(row, "app", age_buckets(app["versions"], released, run_date))
    for column, slug in (("app_dev", "ha_mcp_dev"),
                         ("proxy", "ha_mcp_webhook_proxy"),
                         ("proxy_dev", "ha_mcp_webhook_proxy_dev")):
        merged = _merged_app(addons, slug)
        row[column] = str(merged["total"]) if merged else ""

    current = _load(inputs, "ha_data").get("current") or {}
    row["core_mcp_server"] = _cell((current.get("integrations") or {}).get("mcp_server"))
    row["ha_reporting_installs"] = _cell(current.get("reports_integrations"))
    return row


def read_rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(newline="") as f:
        return [{c: r.get(c) or "" for c in COLUMNS} for r in csv.DictReader(f)]


def write_rows(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def upsert_row(rows: list[dict[str, str]], row: dict[str, str]) -> list[dict[str, str]]:
    """Add row, or merge it into the row with the same date: its non-empty
    cells win, and cells it could not fill keep their earlier value."""
    merged = dict(row)
    for old in rows:
        if old["date"] == row["date"]:
            merged = {c: row[c] or old[c] for c in COLUMNS}
    kept = [r for r in rows if r["date"] != row["date"]]
    return sorted(kept + [merged], key=lambda r: r["date"])


def fill_pypi_weeks(
    rows: list[dict[str, str]],
    daily: list[dict],
    columns: dict[str, str] = PYPI_WEEK_COLUMNS,
    weekly=weekly_by_os,
) -> int:
    """Fill empty weekly PyPI cells from daily counts; return rows changed.

    columns maps each CSV column to a key of weekly's result; a row is
    filled when its first column is empty.
    """
    first = next(iter(columns))
    changed = 0
    for row in rows:
        if row[first]:
            continue
        week_end = last_complete_week_end(date.fromisoformat(row["date"]))
        sums = weekly(daily, week_end)
        if sums is None:
            continue
        for column, key in columns.items():
            row[column] = str(sums[key])
        changed += 1
    return changed


def fill_pypi_totals(rows: list[dict[str, str]]) -> None:
    """Recompute the all-time PyPI total of every row from window counts.

    A row's total is its window count plus the downloads before the window's
    first day. Those are interpolated between earlier rows' totals, and are 0
    on or before the first release. Rows without recorded window dates use
    the WINDOW_DAYS days before their date.
    """
    # (day, downloads before that day)
    known: list[tuple[date, int]] = [(FIRST_RELEASE, 0)]
    for row in sorted(rows, key=lambda r: r["date"]):
        row["pypi_downloads_total"] = ""
        if not row["pypi_downloads_window"]:
            continue
        run = date.fromisoformat(row["date"])
        first = row["pypi_window_first_day"]
        last = row["pypi_window_last_day"]
        first_day = date.fromisoformat(first) if first else run - timedelta(days=WINDOW_DAYS)
        last_day = date.fromisoformat(last) if last else run - timedelta(days=1)
        earlier = _total_at(known, first_day)
        if earlier is None:
            continue
        total = int(row["pypi_downloads_window"]) + earlier
        row["pypi_downloads_total"] = str(total)
        known.append((last_day + timedelta(days=1), total))


def _total_at(known: list[tuple[date, int]], when: date) -> int | None:
    if when <= known[0][0]:
        return 0
    for (d1, t1), (d2, t2) in zip(known, known[1:]):
        if d1 <= when <= d2:
            return round(t1 + (t2 - t1) * (when - d1).days / (d2 - d1).days)
    return None


def main(argv: list[str]) -> int:
    inputs, csv_path, run = Path(argv[1]), Path(argv[2]), date.fromisoformat(argv[3])
    rows = upsert_row(read_rows(csv_path), build_row(inputs, run))
    fill_pypi_weeks(rows, _load(inputs, "system").get("data") or [])
    fill_pypi_weeks(rows, _load(inputs, "dev_overall").get("data") or [],
                    DEV_WEEK_COLUMNS)
    fill_pypi_weeks(rows, _load(inputs, "clickpy").get("data") or [],
                    SOURCE_WEEK_COLUMNS, weekly_by_source)
    fill_pypi_totals(rows)
    write_rows(csv_path, rows)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
