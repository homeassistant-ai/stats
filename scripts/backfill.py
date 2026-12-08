"""One-time conversion of the weekly YYYY-MM-DD.md reports into stats.csv rows.

Usage: python3 scripts/backfill.py <reports_dir> <csv_path>

Rows already in the CSV win over rows parsed from reports.
"""

import json
import re
import sys
import time
import urllib.request
from datetime import date
from pathlib import Path

from stats_csv import (
    COLUMNS,
    DEV_WEEK_COLUMNS,
    fill_pypi_totals,
    fill_pypi_weeks,
    read_rows,
    upsert_row,
    write_rows,
)

SYSTEM_URL = "https://pypistats.org/api/packages/ha-mcp/system"
DEV_URL = "https://pypistats.org/api/packages/ha-mcp-dev/overall?mirrors=false"

# (section heading prefix, row label) -> column; the value is the first cell.
LABELS = {
    ("Project Overview", "Current Version"): "pypi_current_version",
    ("Project Overview", "Total PyPI Releases"): "pypi_releases",
    ("PyPI Downloads", "Total (since inception)"): "pypi_downloads_window",
    ("PyPI Downloads", "pypistats window (last ~180 days)"): "pypi_downloads_window",
    ("GitHub Traffic", "Clones"): "clones_14d",
    ("GitHub Traffic", "Unique cloners"): "unique_cloners_14d",
    ("GitHub Traffic", "Page views"): "views_14d",
    ("GitHub Traffic", "Unique visitors"): "unique_visitors_14d",
    ("GitHub Repository", "Stars"): "stars",
    ("GitHub Repository", "Forks"): "forks",
    ("GitHub Repository", "Open issues"): "open_issues",
    ("GitHub Repository", "Binary downloads"): "binary_downloads",
    ("GHCR Container Downloads", "ha-mcp"): "ghcr_server",
    ("GHCR Container Downloads", "ha-mcp-addon-amd64"): "ghcr_app_amd64",
    ("GHCR Container Downloads", "ha-mcp-addon-aarch64"): "ghcr_app_aarch64",
    ("Home Assistant Analytics", "HA-MCP integration (`ha_mcp_tools`, any entry type)"): "component_total",
    ("Home Assistant Analytics", "HA-MCP app"): "app_total",
    ("Home Assistant Analytics", "HA-MCP app (dev)"): "app_dev",
    ("Home Assistant Analytics", "Webhook Proxy app"): "proxy",
    ("Home Assistant Analytics", "Webhook Proxy app (dev)"): "proxy_dev",
    ("Home Assistant Analytics", "Core MCP server integration (`mcp_server`)"): "core_mcp_server",
    ("Home Assistant Analytics", "Installations reporting integrations"): "ha_reporting_installs",
}

NUMBER = re.compile(r"(\d+(?:\.\d+)?)(k?)")


def _number(cell: str) -> str:
    """'1,234' and '6.19k' become digits; approximate or prose cells become ''."""
    match = NUMBER.fullmatch(cell.replace(",", ""))
    if not match:
        return ""
    value = float(match.group(1)) * (1000 if match.group(2) else 1)
    return str(round(value))


def parse_report(md: str, report_date: date) -> dict[str, str]:
    row = dict.fromkeys(COLUMNS, "")
    row["date"] = report_date.isoformat()
    section = ""
    for line in md.splitlines():
        if line.startswith("## "):
            section = line[3:].strip()
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 2:
            continue
        for (heading, label), column in LABELS.items():
            if section.startswith(heading) and cells[0] == label:
                if column == "pypi_current_version":
                    row[column] = cells[1].removeprefix("v")
                else:
                    row[column] = _number(cells[1])
    return row


def _fetch_daily(url: str, opener=urllib.request.urlopen, pause=time.sleep,
                 attempts: int = 4) -> list[dict]:
    for attempt in range(attempts):
        if attempt:
            pause(30)
        try:
            with opener(url, timeout=60) as response:
                return json.loads(response.read()).get("data") or []
        except (OSError, ValueError):
            continue
    print(f"{url} unavailable; weekly PyPI columns left empty", file=sys.stderr)
    return []


def main(argv: list[str]) -> int:
    reports, csv_path = Path(argv[1]), Path(argv[2])
    rows = read_rows(csv_path)
    existing = {r["date"] for r in rows}
    for path in sorted(reports.glob("20[0-9][0-9]-[0-9][0-9]-[0-9][0-9].md")):
        report_date = date.fromisoformat(path.stem)
        if report_date.isoformat() not in existing:
            rows = upsert_row(rows, parse_report(path.read_text(), report_date))
    fill_pypi_weeks(rows, _fetch_daily(SYSTEM_URL))
    fill_pypi_weeks(rows, _fetch_daily(DEV_URL), DEV_WEEK_COLUMNS)
    fill_pypi_totals(rows)
    write_rows(csv_path, rows)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
