"""Runs collect-stats.sh end to end with stubbed gh, curl and date."""

import csv
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).parent / "fixtures" / "inputs"

GH_STUB = r'''#!/usr/bin/env python3
import json, subprocess, sys
args = sys.argv[1:]
jq = args[args.index("--jq") + 1] if "--jq" in args else None
if args[0] == "api":
    endpoint = args[1]
    pages = {
        "repos/homeassistant-ai/ha-mcp": [{"stargazers_count": 10, "forks_count": 2,
            "open_issues_count": 3, "created_at": "2025-09-14T00:00:00Z"}],
        "repos/homeassistant-ai/ha-mcp/traffic/clones": [{"count": 20, "uniques": 5,
            "clones": [{"count": 4, "uniques": 2}]}],
        "repos/homeassistant-ai/ha-mcp/traffic/views": [{"count": 30, "uniques": 6,
            "views": [{"count": 6, "uniques": 3}]}],
        "repos/homeassistant-ai/ha-mcp/traffic/popular/referrers": [[]],
        # Release assets on two pages: gh applies --jq to each page.
        # STUB_RELEASES_DOWN makes the releases request fail.
        "repos/homeassistant-ai/ha-mcp/releases": [
            [{"assets": [{"download_count": 5}]}, {"assets": []}],
            [{"assets": [{"download_count": 7}]}]],
    }[endpoint]
else:
    pages = [[]]
import os
if args[0] == "api" and args[1].endswith("/releases") and os.environ.get("STUB_RELEASES_DOWN"):
    sys.exit(1)
for page in pages:
    text = json.dumps(page)
    if jq is None:
        print(text)
    else:
        sys.stdout.write(subprocess.run(["jq", "-r", jq], input=text, text=True,
                                        capture_output=True, check=True).stdout)
'''

CURL_STUB = r'''#!/usr/bin/env python3
import os, sys
url = [a for a in sys.argv[1:] if a.startswith("http")][-1]
files = {"https://pypi.org/pypi/ha-mcp/json": "pypi.json",
         "https://analytics.home-assistant.io/data.json": "ha_data.json",
         "https://analytics.home-assistant.io/custom_integrations.json": "ha_custom.json",
         "https://analytics.home-assistant.io/addons.json": "ha_addons.json"}
if url.startswith("https://sql-clickhouse.clickhouse.com/"):
    url = "clickpy"
    files["clickpy"] = "clickpy_daily.json"
if url not in files:
    sys.exit(22)  # pypistats rate limited
sys.stdout.write(open(os.path.join(os.environ["STUB_FIXTURES"], files[url])).read())
'''

DATE_STUB = '''#!/bin/sh
if [ "$1" = "+%Y-%m-%d" ]; then echo 2026-12-08; else exec /bin/date "$@"; fi
'''


needs_tools = pytest.mark.skipif(not shutil.which("jq") or not shutil.which("bc"),
                                 reason="needs jq and bc")


def _run_job(tmp_path: Path, **extra_env: str) -> tuple[subprocess.CompletedProcess, Path]:
    job = tmp_path / "job"
    (job / "scripts").mkdir(parents=True)
    for name in ("collect-stats.sh", "stats_csv.py", "chart.py"):
        shutil.copy(ROOT / "scripts" / name, job / "scripts" / name)
    stubs = tmp_path / "bin"
    stubs.mkdir()
    for name, body in (("gh", GH_STUB), ("curl", CURL_STUB), ("date", DATE_STUB)):
        (stubs / name).write_text(body)
        (stubs / name).chmod(0o755)
    # A wrapper, not a symlink: a symlinked venv interpreter loses its venv.
    (stubs / "python3").write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
    (stubs / "python3").chmod(0o755)
    env = {"PATH": f"{stubs}:{os.environ['PATH']}", "HOME": str(tmp_path),
           "STUB_FIXTURES": str(FIXTURES), "STATS_RETRY_DELAY": "0", **extra_env}
    result = subprocess.run(["bash", str(job / "scripts" / "collect-stats.sh")], env=env,
                            capture_output=True, text=True, timeout=120)
    return result, job


def _row(job: Path) -> dict[str, str]:
    with (job / "stats.csv").open() as f:
        (row,) = list(csv.DictReader(f))
    return row


@needs_tools
def test_weekly_job_writes_report_row_and_chart_when_pypistats_is_down(tmp_path):
    # A failed source or a second page of releases must not cost the week's
    # report, its stats.csv row or the chart.
    result, job = _run_job(tmp_path)

    assert result.returncode == 0, result.stdout + result.stderr
    report = (job / "reports" / "2026-12-08.md").read_text()
    assert "| Binary downloads | 12 |" in report
    assert "| pypistats window (last ~180 days) | n/a |" in report
    row = _row(job)
    assert row["binary_downloads"] == "12"
    assert row["stars"] == "10"
    assert row["pypi_downloads_window"] == ""
    assert row["component_total"] == "30777"
    assert row["pypi_week_musl"] == "139813"
    assert (job / "chart.svg").exists()


@needs_tools
def test_failed_release_request_is_not_zero_downloads(tmp_path):
    # A zero would also overwrite a good count on a same-date rerun.
    result, job = _run_job(tmp_path, STUB_RELEASES_DOWN="1")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "| Binary downloads | n/a |" in (job / "reports" / "2026-12-08.md").read_text()
    assert _row(job)["binary_downloads"] == ""
