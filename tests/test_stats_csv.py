import json
import shutil
from datetime import date, timedelta
from pathlib import Path

import stats_csv
from stats_csv import (
    COLUMNS,
    DEV_WEEK_COLUMNS,
    age_buckets,
    build_row,
    fill_pypi_totals,
    fill_pypi_weeks,
    last_complete_week_end,
    main,
    read_rows,
    upsert_row,
    weekly_by_os,
    weekly_by_source,
    write_rows,
)

FIXTURES = Path(__file__).parent / "fixtures" / "inputs"


def _daily(start: date, days: int, per_os: dict[str, int]) -> list[dict]:
    rows = []
    for i in range(days):
        d = (start + timedelta(days=i)).isoformat()
        for category, n in per_os.items():
            rows.append({"category": category, "date": d, "downloads": n})
    return rows


def test_week_end_is_previous_sunday():
    # A run on any weekday reports the last full Monday-Sunday week.
    assert last_complete_week_end(date(2026, 12, 8)) == date(2026, 12, 6)
    assert last_complete_week_end(date(2026, 12, 7)) == date(2026, 12, 6)


def test_incomplete_week_is_empty_not_a_false_dip():
    # A week pypistats has only partly would plot as a drop in downloads.
    per_os = {"Linux": 10, "Darwin": 2, "Windows": 1, "null": 3, "other": 1}
    six = _daily(date(2026, 11, 30), 6, per_os)
    assert weekly_by_os(six, date(2026, 12, 6)) is None
    seven = _daily(date(2026, 11, 30), 7, per_os)
    assert weekly_by_os(seven, date(2026, 12, 6)) == {
        "total": 7 * 17, "linux": 70, "macos": 14, "windows": 7,
    }


def test_age_groups_follow_release_age():
    versions = {"9.4.0": 10, "9.2.0": 5, "8.7.0": 3, "1.2.3": 2, "9.5.0": 1}
    released = {
        "9.4.0": date(2026, 12, 3),
        "9.2.0": date(2026, 10, 1),
        "8.7.0": date(2026, 6, 1),
        "1.2.3": date(2025, 12, 1),
    }
    run = date(2026, 12, 8)
    # Component versions before 9.0.0 used other numbers, so they would land
    # in the wrong age group.
    assert age_buckets(versions, released, run, (9, 0, 0)) == (10, 5, 0)
    assert age_buckets(versions, released, run, None) == (10, 5, 5)


def test_row_from_fixture_inputs():
    row = build_row(FIXTURES, date(2026, 12, 8))
    addons = json.loads((FIXTURES / "ha_addons.json").read_text())
    assert set(row) == set(COLUMNS)
    assert row["date"] == "2026-12-08"
    assert row["component_total"] == "30777"
    assert row["app_total"] == str(
        addons["81f33d0f_ha_mcp"]["total"] + addons["a634b1cd_ha_mcp"]["total"]
    )
    assert row["core_mcp_server"] == "62135"
    assert row["stars"] == "8301"
    assert row["ghcr_server"] == "19500000"
    assert int(row["pypi_downloads_window"]) > 0
    assert row["pypi_window_first_day"] == "2026-06-10"
    assert row["pypi_window_last_day"] == "2026-12-07"
    assert int(row["pypi_downloads_week"]) >= int(row["pypi_week_linux"]) > 0
    # ha-mcp-dev is a separate PyPI package; its week is counted on its own.
    assert row["pypi_dev_downloads_week"] == "9764"
    # ClickPy splits the same week into Home Assistant, standalone and other.
    assert row["pypi_week_musl"] == "139813"
    assert row["pypi_week_standalone"] == "26632"
    assert row["pypi_week_other"] == "6180"
    groups = [int(row[f"component_age_{g}"]) for g in ("0_30", "31_90", "over_90")]
    assert 0 < sum(groups) <= int(row["component_total"])


def test_unavailable_source_leaves_cells_empty(tmp_path):
    for name in ("github.json", "pypi.json"):
        shutil.copy(FIXTURES / name, tmp_path / name)
    (tmp_path / "ha_custom.json").write_text("<html>maintenance</html>")
    row = build_row(tmp_path, date(2026, 12, 8))
    ha_columns = COLUMNS[COLUMNS.index("component_total"):]
    assert all(row[c] == "" for c in ha_columns)
    assert row["pypi_downloads_week"] == ""
    assert row["stars"] == "8301"


def test_ages_stay_empty_without_release_dates(tmp_path):
    # Without PyPI release dates every install would look "0 days old or
    # unknown"; zeros would overwrite real counts on a same-date rerun.
    for name in ("ha_custom.json", "ha_addons.json"):
        shutil.copy(FIXTURES / name, tmp_path / name)
    (tmp_path / "pypi.json").write_text("{}")
    row = build_row(tmp_path, date(2026, 12, 8))
    assert row["component_total"] == "30777"
    assert row["app_total"] != ""
    assert all(row[c] == "" for c in COLUMNS if "_age_" in c)


def test_same_date_replaces_row():
    # A manual rerun on the scheduled day must not leave two rows for one date,
    # and a source that failed on the rerun must not erase what the first run got.
    old = [{**dict.fromkeys(COLUMNS, ""), "date": d, "stars": "1",
            "pypi_downloads_window": "100"} for d in ("2026-12-02", "2026-12-08")]
    new = {**dict.fromkeys(COLUMNS, ""), "date": "2026-12-08", "stars": "2"}
    rows = upsert_row(old, new)
    assert [r["date"] for r in rows] == ["2026-12-02", "2026-12-08"]
    assert rows[1]["stars"] == "2"
    assert rows[1]["pypi_downloads_window"] == "100"


def test_first_run_writes_header(tmp_path):
    path = tmp_path / "stats.csv"
    row = {**dict.fromkeys(COLUMNS, ""), "date": "2026-12-08", "stars": "5"}
    write_rows(path, [row])
    assert path.read_text().splitlines()[0] == ",".join(COLUMNS)
    assert read_rows(path) == [row]
    assert read_rows(tmp_path / "missing.csv") == []


def _synthetic_history(window_days: int = stats_csv.WINDOW_DAYS, lag: int = 1,
                       record_dates: bool = False):
    first = stats_csv.FIRST_RELEASE
    last_day = date(2026, 12, 7)
    daily = {}
    d = first
    while d <= last_day:
        daily[d] = 100 + (d - first).days * 10
        d += timedelta(days=1)
    rows, truth = [], {}
    run = first + timedelta(days=7)
    while run <= last_day + timedelta(days=1):
        last = run - timedelta(days=lag)
        start = last - timedelta(days=window_days - 1)
        window = sum(n for day, n in daily.items() if start <= day <= last)
        row = {**dict.fromkeys(COLUMNS, ""), "date": run.isoformat(),
               "pypi_downloads_window": str(window)}
        if record_dates:
            row["pypi_window_first_day"] = start.isoformat()
            row["pypi_window_last_day"] = last.isoformat()
        rows.append(row)
        truth[run.isoformat()] = sum(n for day, n in daily.items() if day <= last)
        run += timedelta(days=7)
    return rows, truth


def test_totals_recover_all_time_downloads_from_window_counts():
    # pypistats keeps only a rolling window, so summing it under-counts the
    # all-time total once the package is older than the window.
    rows, truth = _synthetic_history()
    fill_pypi_totals(rows)
    for row in rows:
        assert abs(int(row["pypi_downloads_total"]) - truth[row["date"]]) \
            <= truth[row["date"]] * 0.005, row["date"]
    first_pass = [r["pypi_downloads_total"] for r in rows]
    fill_pypi_totals(rows)
    assert [r["pypi_downloads_total"] for r in rows] == first_pass


def test_totals_use_the_window_dates_pypistats_reports():
    # pypistats may lag or change how many days it keeps; the recorded window
    # dates must win over the assumed 181 days ending the day before the run.
    rows, truth = _synthetic_history(window_days=170, lag=3, record_dates=True)
    fill_pypi_totals(rows)
    for row in rows:
        assert abs(int(row["pypi_downloads_total"]) - truth[row["date"]]) \
            <= truth[row["date"]] * 0.005, row["date"]


def test_total_skips_rows_without_window_value():
    rows, truth = _synthetic_history()
    rows[30]["pypi_downloads_window"] = ""
    fill_pypi_totals(rows)
    assert rows[30]["pypi_downloads_total"] == ""
    assert all(r["pypi_downloads_total"] for r in rows[31:])


def test_failed_run_is_repaired_by_next_daily_data():
    # A run that hit a pypistats rate limit is filled in by the next run.
    blank = dict.fromkeys(COLUMNS, "")
    rows = [{**blank, "date": "2026-11-24"}, {**blank, "date": "2026-12-01"},
            {**blank, "date": "2026-12-08"}]
    daily = _daily(date(2026, 11, 23), 14, {"Linux": 5, "Darwin": 1, "Windows": 1})
    assert fill_pypi_weeks(rows, daily) == 2
    assert rows[0]["pypi_downloads_week"] == ""
    assert rows[1]["pypi_downloads_week"] == "49"
    assert rows[1]["pypi_week_macos"] == "7"
    assert rows[2]["pypi_downloads_week"] == "49"
    dev_daily = _daily(date(2026, 11, 23), 14, {"without_mirrors": 2})
    assert fill_pypi_weeks(rows, dev_daily, DEV_WEEK_COLUMNS) == 2
    assert rows[1]["pypi_dev_downloads_week"] == "14"


def _source_daily(start: date, days: int, entries: list[tuple[str, str, str, int]]) -> list[dict]:
    return [{"date": (start + timedelta(days=i)).isoformat(), "system": system,
             "libc": libc, "ci": ci, "downloads": n}
            for i in range(days) for system, libc, ci, n in entries]


def test_ci_and_unknown_systems_are_not_counted_as_users():
    # CI runners, mirrors and downloads with no system must not inflate the
    # Home Assistant or standalone layers.
    daily = _source_daily(date(2026, 11, 30), 7, [
        ("Linux", "musl", "false", 10),    # Home Assistant
        ("Linux", "glibc", "false", 3),    # standalone Linux
        ("Darwin", "", "false", 2),        # standalone macOS
        ("Windows", "", "unknown", 1),     # standalone Windows, older data
        ("Linux", "musl", "true", 5),      # CI
        ("Linux", "", "false", 4),         # Linux, no libc reported
        ("", "", "false", 6),              # no system reported
    ])
    assert weekly_by_source(daily, date(2026, 12, 6)) == {
        "musl": 70, "standalone": 42, "other": 105}
    assert weekly_by_source(daily[7:], date(2026, 12, 6)) is None


def test_source_weeks_fill_rows_older_than_the_pypistats_window(tmp_path):
    # ClickPy keeps the full history, so rows from before pypistats' 180 days
    # get the Home Assistant and standalone columns too.
    blank = dict.fromkeys(COLUMNS, "")
    csv_path = tmp_path / "stats.csv"
    write_rows(csv_path, [{**blank, "date": "2025-12-08"}])
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    daily = _source_daily(date(2025, 12, 1), 7, [("Linux", "musl", "false", 1),
                                                  ("Darwin", "", "false", 2)])
    (inputs / "clickpy_daily.json").write_text(json.dumps({"data": daily}))
    assert main(["stats_csv.py", str(inputs), str(csv_path), "2026-12-08"]) == 0
    old = read_rows(csv_path)[0]
    assert (old["pypi_week_musl"], old["pypi_week_standalone"], old["pypi_week_other"]) == (
        "7", "14", "0")
