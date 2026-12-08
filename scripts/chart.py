"""Draw the README trend chart from stats.csv.

Usage: python3 scripts/chart.py <csv_path> <svg_path>
"""

import sys
from datetime import date, timedelta
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
# Fixed element ids, so an unchanged chart gives an unchanged file.
matplotlib.rcParams["svg.hashsalt"] = "ha-mcp-stats"
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402

from stats_csv import last_complete_week_end, read_rows  # noqa: E402

TEXT, TEXT_2, GRID, SURFACE = "#191919", "#666666", "#e6e6e6", "#ffffff"
BLUE, ORANGE, AQUA, VIOLET = "#257de0", "#f47230", "#00b894", "#6a4ce2"

INSTALLS = [
    ("core_mcp_server", "Home Assistant's built-in MCP server", VIOLET),
    ("component_total", "Marketplace integration (server or File & YAML Tools)", ORANGE),
    ("app_total", "MCP Server app (add-on)", BLUE),
    ("proxy", "Webhook Proxy app (remote access to the app)", AQUA),
]
PYPI_SOURCES = [
    ("pypi_week_musl", "Home Assistant (Linux musl)", ORANGE),
    ("pypi_week_standalone", "Standalone uvx/pip (macOS, Windows, Linux glibc)", AQUA),
]


def _week_end(row: dict[str, str]) -> date:
    return last_complete_week_end(date.fromisoformat(row["date"]))


def _pypi_segments(
    rows: list[dict[str, str]], column: str = "pypi_week_musl"
) -> list[list[dict]]:
    """Runs of rows with the PyPI column filled. A row whose cell is empty
    (the data was unavailable) ends a run; a week with no row does not."""
    runs: list[list[dict]] = []
    previous: date | None = None
    for row in sorted(rows, key=lambda r: r["date"]):
        week_end = _week_end(row)
        if week_end == previous:
            continue
        if not row[column]:
            previous = None
            continue
        if previous is not None:
            runs[-1].append(row)
        else:
            runs.append([row])
        previous = week_end
    return runs


def _series(rows: list[dict[str, str]], column: str) -> tuple[list[date], list[int]]:
    points = [(date.fromisoformat(r["date"]), int(r[column])) for r in rows if r[column]]
    return [p[0] for p in points], [p[1] for p in points]


def _style(ax, title: str, subtitle: str) -> None:
    ax.set_title(title, loc="left", color=TEXT, fontsize=11, fontweight="bold", pad=18)
    ax.text(0, 1.02, subtitle, transform=ax.transAxes, color=TEXT_2, fontsize=8.5)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=TEXT_2, labelsize=8)
    ax.grid(axis="both", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.yaxis.set_major_formatter(
        plt.FuncFormatter(lambda v, _: f"{v / 1000:g}k" if v else "0"))
    ax.set_ylim(bottom=0)


def _end_label(ax, x, y, text: str) -> None:
    ax.annotate(text, (x, y), xytext=(8, 0), textcoords="offset points",
                va="center", fontsize=8, color=TEXT)


def _draw_installs(ax, rows: list[dict[str, str]]) -> None:
    for column, name, color in INSTALLS:
        xs, ys = _series(rows, column)
        if not xs:
            continue
        ax.plot(xs, ys, "-o", color=color, linewidth=2, markersize=6,
                markeredgecolor=SURFACE, markeredgewidth=2)
        _end_label(ax, xs[-1], ys[-1], f"{name}  {ys[-1]:,}")
    _style(ax, "Installs per method",
           "Opted-in Home Assistant installs; standalone Docker and uvx installs are "
           "not counted; the Webhook Proxy app is not a separate method")


def _draw_pypi(ax, rows: list[dict[str, str]]) -> None:
    for run in _pypi_segments(rows):
        xs = [_week_end(r) for r in run]
        layers = [[int(r[column]) for r in run] for column, _, _ in PYPI_SOURCES]
        colors = [color for _, _, color in PYPI_SOURCES]
        if len(run) == 1:
            bottom = 0
            for values, color in zip(layers, colors):
                ax.bar(xs, values, bottom=bottom, width=5, color=color,
                       edgecolor=SURFACE, linewidth=1)
                bottom += values[0]
        else:
            ax.stackplot(xs, layers, colors=colors, edgecolor=SURFACE, linewidth=1)
    dev_runs = _pypi_segments(rows, "pypi_dev_downloads_week")
    for run in dev_runs:
        ax.plot([_week_end(r) for r in run],
                [int(r["pypi_dev_downloads_week"]) for r in run],
                linestyle="--", color=VIOLET, linewidth=2,
                marker="o" if len(run) == 1 else None)
    if dev_runs:
        last_dev = dev_runs[-1][-1]
        _end_label(ax, _week_end(last_dev), int(last_dev["pypi_dev_downloads_week"]),
                   f"Dev channel  {int(last_dev['pypi_dev_downloads_week']):,}")
    handles = [plt.Rectangle((0, 0), 1, 1, color=color) for _, _, color in PYPI_SOURCES]
    labels = [name for _, name, _ in PYPI_SOURCES]
    if dev_runs:
        handles.append(plt.Line2D([], [], color=VIOLET, linestyle="--", linewidth=2))
        labels.append("Dev channel (ha-mcp-dev)")
    ax.legend(handles, labels, loc="upper left", frameon=False, fontsize=8, ncols=3)
    runs = _pypi_segments(rows)
    if runs:
        last = runs[-1][-1]
        musl, standalone = int(last["pypi_week_musl"]), int(last["pypi_week_standalone"])
        _end_label(ax, _week_end(last), musl / 2, f"{musl:,}")
        _end_label(ax, _week_end(last), musl + standalone / 2, f"{standalone:,}")
    _style(ax, "PyPI downloads per week",
           "Stable package by who downloads it, Monday to Sunday, from ClickPy; CI, mirrors and "
           "unknown systems not shown; dev builds release several times a day")


def _draw_stars(ax, rows: list[dict[str, str]]) -> None:
    xs, ys = _series(rows, "stars")
    if xs:
        ax.plot(xs, ys, color=BLUE, linewidth=2)
        _end_label(ax, xs[-1], ys[-1], f"{ys[-1]:,}")
    _style(ax, "GitHub stars", "homeassistant-ai/ha-mcp")


def draw(rows: list[dict[str, str]], out: Path) -> Figure:
    rows = sorted(rows, key=lambda r: r["date"])
    fig, axes = plt.subplots(3, 1, figsize=(10, 10.5), sharex=True)
    _draw_installs(axes[0], rows)
    _draw_pypi(axes[1], rows)
    _draw_stars(axes[2], rows)

    first = date.fromisoformat(rows[0]["date"]) - timedelta(days=10)
    last = date.fromisoformat(rows[-1]["date"])
    axes[2].set_xlim(first, last + timedelta(days=45))
    axes[2].xaxis.set_major_locator(mdates.MonthLocator())
    axes[2].xaxis.set_major_formatter(mdates.DateFormatter("%b\n%Y"))
    for ax in axes:
        ax.tick_params(axis="x", labelbottom=True)
    fig.text(0.01, 0.005, f"Updated {last.isoformat()} from stats.csv",
             color=TEXT_2, fontsize=7.5)
    fig.tight_layout(rect=(0, 0.015, 1, 1), h_pad=2.2)
    fig.savefig(out, format="svg", metadata={"Date": None})
    plt.close(fig)
    return fig


def main(argv: list[str]) -> int:
    rows = read_rows(Path(argv[1]))
    if not rows:
        print("stats.csv has no rows; chart not drawn", file=sys.stderr)
        return 1
    draw(rows, Path(argv[2]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
