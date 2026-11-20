"""Shared chart style for the project's figures, each saved in a light and a dark version.

The style follows one small spec so every chart looks like part of the same report:
  - series colors come in a fixed order from a colorblind-checked palette
    (blue first, orange second); a chart with one series uses blue only
  - thin bars (about 18 px) with a 4 px rounded end at the data value, square at the axis
  - solid hairline gridlines and axis in quiet grays
  - all text in neutral ink - text is never colored like the data
  - never a second y-axis (two scales on one plot invent correlations)
The README shows the version that matches the reader's light/dark theme.
"""
import matplotlib

matplotlib.use("Agg")  # write image files only; no window needed
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle

import config as cfg

FIGURES_DIR = cfg.PROJECT_ROOT / "reports" / "figures"
DPI = 100        # layout is planned in pixels at 100 per inch ...
SAVE_SCALE = 2   # ... and saved at twice that for sharp images

THEMES = {
    "light": {"surface": "#fcfcfb", "ink": "#0b0b0b", "ink2": "#52514e", "muted": "#898781",
              "grid": "#e1e0d9", "axis": "#c3c2b7", "series": ["#2a78d6", "#eb6834"]},
    "dark": {"surface": "#1a1a19", "ink": "#f0efec", "ink2": "#c3c2b7", "muted": "#898781",
             "grid": "#2c2c2a", "axis": "#383835", "series": ["#3987e5", "#d95926"]},
}
plt.rcParams["font.family"] = ["Segoe UI", "DejaVu Sans"]


def new_figure(theme, width_px, height_px, margins):
    """A blank figure in the theme's colors. margins = (left, right, bottom, top) in pixels."""
    fig, ax = plt.subplots(figsize=(width_px / DPI, height_px / DPI), dpi=DPI)
    left, right, bottom, top = margins
    fig.subplots_adjust(left=left / width_px, right=1 - right / width_px,
                        bottom=bottom / height_px, top=1 - top / height_px)
    fig.patch.set_facecolor(theme["surface"])
    ax.set_facecolor(theme["surface"])
    for side in ["top", "right", "left", "bottom"]:
        ax.spines[side].set_visible(False)
    ax.tick_params(length=0, colors=theme["ink2"], labelsize=9.5)
    return fig, ax


def titles(fig, theme, title, subtitle, left_px, width_px, height_px):
    """Title and subtitle at the top left, in primary and secondary ink."""
    x = left_px / width_px
    fig.text(x, 1 - 14 / height_px, title, ha="left", va="top", fontsize=12.5,
             fontweight="bold", color=theme["ink"])
    fig.text(x, 1 - 38 / height_px, subtitle, ha="left", va="top", fontsize=9.5, color=theme["ink2"])


def gridlines(ax, theme, axis):
    """Solid hairline gridlines behind the bars, on the value axis only."""
    ax.grid(axis=axis, color=theme["grid"], linewidth=0.8, linestyle="-")
    ax.set_axisbelow(True)


def pixel_scale(ax):
    """Data units covered by one pixel along x and along y (call after limits are set)."""
    ax.figure.canvas.draw()
    box = ax.get_window_extent()
    (x0, x1), (y0, y1) = ax.get_xlim(), ax.get_ylim()
    return abs(x1 - x0) / box.width, abs(y1 - y0) / box.height


def hbar(ax, y, value, color, scale, thickness_px=18, radius_px=4):
    """Horizontal bar from 0 to `value`: rounded at the value end, square at the axis."""
    x_per_px, y_per_px = scale
    height = thickness_px * y_per_px
    r_px = min(radius_px, value / x_per_px / 2)
    ax.add_patch(FancyBboxPatch((0, y - height / 2), value, height, linewidth=0, facecolor=color,
                                boxstyle=f"round,pad=0,rounding_size={r_px * x_per_px}",
                                mutation_aspect=y_per_px / x_per_px))
    ax.add_patch(Rectangle((0, y - height / 2), value - r_px * x_per_px, height, linewidth=0,
                           facecolor=color))


def vbar(ax, x, value, color, scale, thickness_px=18, radius_px=4):
    """Vertical bar from 0 up to `value`: rounded at the top, square at the axis."""
    x_per_px, y_per_px = scale
    width = thickness_px * x_per_px
    r_px = min(radius_px, value / y_per_px / 2)
    ax.add_patch(FancyBboxPatch((x - width / 2, 0), width, value, linewidth=0, facecolor=color,
                                boxstyle=f"round,pad=0,rounding_size={r_px * x_per_px}",
                                mutation_aspect=y_per_px / x_per_px))
    ax.add_patch(Rectangle((x - width / 2, 0), width, value - r_px * y_per_px, linewidth=0,
                           facecolor=color))


def save(fig, name, theme_name):
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    path = FIGURES_DIR / f"{name}_{theme_name}.png"
    fig.savefig(path, dpi=DPI * SAVE_SCALE, facecolor=fig.get_facecolor())
    plt.close(fig)
    return path
