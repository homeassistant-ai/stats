from datetime import date
from pathlib import Path

import urllib.error

from backfill import _fetch_daily, parse_report
from stats_csv import COLUMNS

REPORTS = Path(__file__).parent / "fixtures" / "reports"


def _parse(name: str) -> dict[str, str]:
    return parse_report((REPORTS / f"{name}.md").read_text(), date.fromisoformat(name))


class _Response:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return b'{"data": [{"date": "2026-12-01", "downloads": 3}]}'


def test_rate_limited_request_is_retried():
    # One 429 from pypistats must not leave a year of weekly columns empty.
    calls = []

    def opener(url, timeout):
        calls.append(url)
        if len(calls) < 3:
            raise urllib.error.HTTPError(url, 429, "Too Many Requests", None, None)
        return _Response()

    assert _fetch_daily("u", opener=opener, pause=lambda s: None) == [
        {"date": "2026-12-01", "downloads": 3}]
    assert len(calls) == 3

    def always_down(url, timeout):
        raise urllib.error.URLError("down")

    assert _fetch_daily("u", opener=always_down, pause=lambda s: None) == []


def test_k_suffix_is_thousands():
    # Hand-entered GHCR counts such as "128k" would otherwise read as 128.
    row = _parse("2026-01-17")
    assert row["ghcr_server"] == "128000"
    assert row["ghcr_app_amd64"] == "6190"


def test_prose_cell_is_empty():
    # A rate-limited week recorded a sentence instead of a number.
    assert _parse("2026-04-14")["pypi_downloads_window"] == ""


def test_comma_numbers_and_approximate_values():
    row = _parse("2025-12-08")
    assert row["ghcr_server"] == "7970"
    assert row["clones_14d"] == "6957"
    assert row["pypi_current_version"] == "4.19.0"
    # "~26,000" came from another source than pypistats' window.
    assert row["pypi_downloads_window"] == ""


def test_current_layout_maps_every_recorded_value():
    row = _parse("2026-12-08")
    assert set(row) == set(COLUMNS)
    assert row["date"] == "2026-12-08"
    assert row["stars"] == "8352"
    assert row["unique_visitors_14d"] == "17325"
    assert row["pypi_downloads_window"] == "2493888"
    assert row["ghcr_server"] == "20500000"
    assert row["component_total"] == "30777"
    assert row["app_total"] == "21539"
    assert row["app_dev"] == "275"
    assert row["proxy"] == "10103"
    assert row["proxy_dev"] == "152"
    assert row["core_mcp_server"] == "62135"
    assert row["ha_reporting_installs"] == "599203"
    never_recorded = ["pypi_downloads_total", "pypi_downloads_week",
                      "component_age_0_30", "app_age_over_90"]
    assert all(row[c] == "" for c in never_recorded)
