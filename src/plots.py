"""Static, Cyrillic-friendly figures for the notebook, README and HTML report."""

from __future__ import annotations

from pathlib import Path
import os
os.environ.setdefault("MPLCONFIGDIR", str(Path(__file__).resolve().parents[1] / ".work/matplotlib"))
import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter
import numpy as np
import pandas as pd

from .funnel_analysis import BOUNDARY, STAGES, TRANSITIONS, TRANSITION_LABELS, LABELS, safe_ratio

BLUE = "#245b78"
ORANGE = "#c35c36"
INK = "#243746"
MUTED = "#627384"
GRID = "#e4e9ed"


def style():
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10.5,
                         "axes.spines.top": False, "axes.spines.right": False,
                         "axes.labelcolor": INK, "text.color": INK, "xtick.color": MUTED,
                         "ytick.color": MUTED, "axes.edgecolor": GRID,
                         "figure.facecolor": "white", "axes.facecolor": "white",
                         "savefig.facecolor": "white"})


def save(figure, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(path, dpi=170, bbox_inches="tight", pad_inches=.18)
    plt.close(figure)


def plot_weekly(weekly: pd.DataFrame, output: Path):
    style()
    fig, axes = plt.subplots(1, 2, figsize=(12.7, 4.8))
    for ax, metric, title, limits in zip(axes, ["registration_to_search", "install_to_ride"],
                                       ["Регистрация → поиск", "Установка → первая поездка"], [(0, 100), (0, 40)]):
        ax.axvspan(6.5, 8.5, color=ORANGE, alpha=.075, linewidth=0)
        ax.plot(weekly["week"], weekly[metric] * 100, color=BLUE, linewidth=2.3, marker="o", markersize=6)
        for _, row in weekly.iterrows():
            ax.annotate(f"{row[metric] * 100:.1f}%", (row["week"], row[metric] * 100),
                        xytext=(0, 9), textcoords="offset points", ha="center", fontsize=9.5)
        ax.axvline(6.5, color=ORANGE, linestyle="--", linewidth=1)
        ax.set(xlim=(.5, 8.5), ylim=limits, xticks=range(1, 9), xlabel="Неделя", title=title)
        ax.yaxis.set_major_formatter(PercentFormatter(100, decimals=0))
        ax.grid(axis="y", color=GRID, linewidth=.8)
        ax.set_axisbelow(True)
    fig.suptitle("Снижение начинается на неделе 7 и сохраняется на неделе 8", fontsize=16, fontweight="bold", x=.07, ha="left")
    fig.text(.07, .018, "Отношения недельных сумм; затенение — 17.02–02.03.2025. Граница выбрана описательно, а не по известному релизу.", fontsize=9, color=MUTED)
    fig.subplots_adjust(top=.80, bottom=.19, left=.07, right=.98, wspace=.20)
    save(fig, output)


def plot_transitions(comparison: pd.DataFrame, output: Path):
    style()
    data = comparison.loc[comparison["metric"].isin(TRANSITIONS)].copy()
    fig, ax = plt.subplots(figsize=(12.7, 5.2))
    y = np.arange(len(data))
    for index, (_, row) in enumerate(data.iterrows()):
        ax.plot([row["baseline_ratio"] * 100, row["recent_ratio"] * 100], [index, index], color="#c0cbd2", linewidth=3, zorder=1)
        ax.text(103, index, f"{row['baseline_ratio'] * 100:.2f}% → {row['recent_ratio'] * 100:.2f}%    {row['change_pp']:+.2f} п.п.", va="center", fontsize=10)
    ax.scatter(data["baseline_ratio"] * 100, y, s=65, color=BLUE, label="Недели 1–6", zorder=3)
    ax.scatter(data["recent_ratio"] * 100, y, s=65, color=ORANGE, label="Недели 7–8", zorder=3)
    ax.set(yticks=y, yticklabels=TRANSITION_LABELS, xlim=(0, 151), ylim=(4.6, -.8))
    ax.set_xticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"])
    ax.spines["bottom"].set_bounds(0, 100)
    for value in [0, 25, 50, 75, 100]:
        ax.axvline(value, color=GRID, linewidth=.8, zorder=0)
    ax.legend(loc="lower left", bbox_to_anchor=(-.01, 1.01), ncol=2, frameon=False)
    fig.suptitle("Самый большой перепад — между регистрацией и поиском", fontsize=16, fontweight="bold", x=.025, ha="left")
    fig.text(.025, .02, "Изменения других переходов тоже присутствуют. Рост условного отношения не доказывает улучшение пользовательского опыта.", fontsize=9, color=MUTED)
    fig.subplots_adjust(left=.225, right=.985, bottom=.13, top=.78)
    save(fig, output)


def plot_volumes(volumes: pd.DataFrame, output: Path):
    style()
    fig, ax = plt.subplots(figsize=(12.7, 5.1))
    x = np.arange(len(volumes)); width = .34
    left = ax.bar(x - width / 2, volumes["baseline_per_day"], width, color=BLUE, label="Недели 1–6 · 42 дня")
    right = ax.bar(x + width / 2, volumes["recent_per_day"], width, color=ORANGE, label="Недели 7–8 · 14 дней")
    ax.bar_label(left, fmt="%.1f", padding=4, fontsize=9)
    ax.bar_label(right, fmt="%.1f", padding=4, fontsize=9)
    ax.set(xticks=x, xticklabels=["Установки", "Регистрации", "Поиск", "Просмотр авто", "Бронь", "Первая поездка"],
           ylabel="Среднее число за день", ylim=(0, volumes[["baseline_per_day", "recent_per_day"]].to_numpy().max() * 1.25))
    ax.grid(axis="y", color=GRID); ax.set_axisbelow(True)
    ax.legend(frameon=False, loc="upper right")
    fig.suptitle("Трафик вырос, а поисков и первых поездок в день стало меньше", fontsize=16, fontweight="bold", x=.07, ha="left")
    fig.text(.07, .02, "Периоды разной длины приведены к одному дню. Это сравнение объёмов счётчиков, а не причинная оценка.", fontsize=9, color=MUTED)
    fig.subplots_adjust(left=.07, right=.98, bottom=.16, top=.80)
    save(fig, output)


def plot_daily(daily: pd.DataFrame, output: Path):
    style()
    fig, axes = plt.subplots(2, 1, figsize=(12.7, 7.3), sharex=True)
    for ax, numerator, denominator, title, ylim in zip(axes, ["searches", "first_rides"], ["registrations", "installs"],
                                                     ["Регистрация → поиск", "Установка → первая поездка"], [(0, 100), (0, 40)]):
        daily_ratio = safe_ratio(daily[numerator], daily[denominator])
        pooled = safe_ratio(daily[numerator].rolling(7, min_periods=7).sum(), daily[denominator].rolling(7, min_periods=7).sum())
        ax.plot(daily["date"], daily_ratio * 100, color="#9fb3c1", linewidth=1.1, marker=".", markersize=4, label="Дневное отношение")
        ax.plot(daily["date"], pooled * 100, color=BLUE, linewidth=2.4, label="Отношение сумм за последние 7 дней")
        ax.axvspan(BOUNDARY, daily["date"].max(), color=ORANGE, alpha=.075, linewidth=0)
        ax.axvline(BOUNDARY, color=ORANGE, linestyle="--", linewidth=1)
        ax.set(ylim=ylim, title=title)
        ax.yaxis.set_major_formatter(PercentFormatter(100, decimals=0))
        ax.grid(axis="y", color=GRID); ax.set_axisbelow(True)
    axes[0].legend(frameon=False, loc="lower left", ncol=2, fontsize=9)
    axes[-1].xaxis.set_major_locator(mdates.WeekdayLocator(byweekday=mdates.MO, interval=1))
    axes[-1].xaxis.set_major_formatter(mdates.DateFormatter("%d.%m"))
    axes[-1].set_xlim(daily["date"].min(), daily["date"].max())
    axes[-1].set_xlabel("Дата, 2025 год")
    fig.suptitle("Дневной ряд подтверждает устойчивость наблюдаемого снижения", fontsize=16, fontweight="bold", x=.07, ha="left")
    fig.text(.07, .018, "Сглаживание: сумма числителей / сумма знаменателей, а не среднее дневных процентов. Пользовательских идентификаторов нет.", fontsize=9, color=MUTED)
    fig.subplots_adjust(left=.07, right=.98, top=.87, bottom=.11, hspace=.36)
    save(fig, output)


def build_figures(daily, weekly, transitions, volumes, output_dir: Path):
    plot_weekly(weekly, output_dir / "weekly_ratios.png")
    plot_transitions(transitions, output_dir / "transition_changes.png")
    plot_volumes(volumes, output_dir / "daily_volumes.png")
    plot_daily(daily, output_dir / "daily_ratios.png")
