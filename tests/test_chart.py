from matplotlib.collections import PolyCollection

from chart import _pypi_segments, draw
from stats_csv import COLUMNS


def _row(day: str, week: str = "", **values: str) -> dict[str, str]:
    row = {**dict.fromkeys(COLUMNS, ""), "date": day, **values}
    if week:
        row.update(pypi_downloads_week=week, pypi_week_linux=week,
                   pypi_week_macos="0", pypi_week_windows="0")
    return row


ROWS = [
    _row("2026-11-03", "100", stars="10"),
    _row("2026-11-10", "120", stars="12"),
    _row("2026-11-17", stars="13"),
    _row("2026-11-24", "90", stars="15"),
    _row("2026-12-01", "95", stars="16"),
    _row("2026-12-08", "", stars="17", component_total="300", app_total="200",
         proxy="100", core_mcp_server="600"),
]


def test_chart_draws_with_one_install_point_and_pypi_gaps(tmp_path):
    # The install counts start with one snapshot; the chart must still draw.
    out = tmp_path / "chart.svg"
    draw(ROWS, out)
    svg = out.read_text()
    for title in ("Installs per method", "PyPI downloads per week", "GitHub stars"):
        assert title in svg


def test_gap_week_is_not_bridged(tmp_path):
    # A week pypistats missed must show as a gap, not as a band drawn across it.
    runs = _pypi_segments(ROWS)
    assert [[r["date"] for r in run] for run in runs] == [
        ["2026-11-03", "2026-11-10"], ["2026-11-24", "2026-12-01"]]
    fig = draw(ROWS, tmp_path / "chart.svg")
    pypi_axes = fig.axes[1]
    areas = [c for c in pypi_axes.collections if isinstance(c, PolyCollection)]
    assert len(areas) == 3 * len(runs)
