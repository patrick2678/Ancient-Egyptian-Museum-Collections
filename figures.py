"""Six pandas plots, each with a finding calculated from the plotted series."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import FuncFormatter, MaxNLocator

from common import P, md, read

TEAL, OCHRE, NAVY = "#006D70", "#C36A26", "#173350"


def year_label(x, pos=None):
    return f"{abs(int(x)):,} BCE" if x < 0 else (f"{int(x):,} CE" if x > 0 else "")


def figures(data):
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 10,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.edgecolor": "#9CAFB4",
            "text.color": NAVY,
            "axes.labelcolor": NAVY,
            "xtick.color": NAVY,
            "ytick.color": NAVY,
        }
    )
    objects = data["objects"]
    notes = []

    def canvas():
        return plt.subplots(figsize=(9.5, 5.2), layout="constrained")[1]

    def save(ax, name, title, xlabel, ylabel, note, horizontal=False):
        ax.set_title(title, loc="left", weight="bold", fontsize=16, pad=18)
        ax.set_xlabel(xlabel, labelpad=10)
        ax.set_ylabel(ylabel, labelpad=10)
        axis = "x" if horizontal else "y"
        ax.grid(axis=axis, color="#E1E9E9")
        ax.set_axisbelow(True)
        if "%" not in xlabel:
            getattr(ax, axis + "axis").set_major_locator(MaxNLocator(integer=True, nbins=7))
        ax.figure.savefig(P["figures"] / f"{name}.png", dpi=160, bbox_inches="tight")
        plt.close(ax.figure)
        notes.append((name, title, note))

    by = objects.dynasty.value_counts().sort_index()
    ax = canvas()
    if len(by):
        by.plot.bar(ax=ax, color=TEAL, rot=0, width=0.78)
        note = f"Dynasty {by.idxmax()} has the largest assigned count ({by.max():,} objects)."
    else:
        ax.text(0.5, 0.5, "No contained intervals", ha="center", transform=ax.transAxes)
        note = "No objects have an unambiguous dynasty assignment."
    note += f" {objects.dynasty.isna().sum():,} objects remain unassigned."
    save(ax, "01_dynasty", "Objects by dynasty", "Dynasty number", "Objects (count)", note)

    top = data["object_material"].material.value_counts().sort_index().nlargest(10).sort_values()
    ax = canvas()
    if len(top):
        top.plot.barh(ax=ax, color=TEAL, width=0.7)
        note = (
            f"{top.idxmax().capitalize()} appears on {top.max():,} objects, the highest tagged count."
        )
    else:
        note = "No recognized material terms were present."
    save(ax, "02_materials", "Ten most frequent materials", "Objects (count)", "Material", note, True)

    years = objects.start_year.dropna().astype(int)
    raw = read("interim", "raw_objects").api_start.dropna().astype(int)
    both = pd.concat([years, raw])
    bins = np.histogram_bin_edges(both, bins=18)
    ax = canvas()
    years.plot.hist(ax=ax, bins=bins, color=TEAL, edgecolor="white")
    ax.xaxis.set_major_locator(MaxNLocator(integer=True, nbins=6))
    ax.xaxis.set_major_formatter(FuncFormatter(year_label))
    save(
        ax,
        "03_start_year",
        "When the objects date from",
        "Start year (BCE / CE)",
        "Objects (count)",
        f"{(years < 0).sum():,} of {len(years):,} dated objects start in BCE. "
        f"The most frequent start year is {year_label(years.mode().iloc[0])} ({years.value_counts().max()} objects).",
    )
    miss = read("interim", "missingness").set_index("column").sort_values(["Before", "After"])
    ax = canvas()
    miss.plot.barh(ax=ax, color=[OCHRE, TEAL], width=0.72)
    ax.set_xlim(0, 100)
    ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(1, 1))
    diff = miss.Before - miss.After
    save(
        ax,
        "04_missing",
        "Missing catalogue values",
        "Missing observations (%)",
        "Catalogue field",
        f"For {diff.abs().idxmax()}, the missing share went from {miss.Before[diff.abs().idxmax()]:.1f}% "
        f"to {miss.After[diff.abs().idxmax()]:.1f}%.",
        True,
    )
    ax = canvas()
    for series, name, color in [(raw, "Before", OCHRE), (years, "After", TEAL)]:
        series.plot.hist(
            ax=ax,
            bins=bins,
            histtype="step",
            linewidth=2.3,
            color=color,
            label=name,
            linestyle="--" if name == "Before" else "-",
        )
    ax.legend(frameon=False)
    ax.xaxis.set_major_locator(MaxNLocator(integer=True, nbins=6))
    ax.xaxis.set_major_formatter(FuncFormatter(year_label))
    save(
        ax,
        "05_before_after",
        "Start years before and after cleaning",
        "Start year (BCE / CE)",
        "Objects (count)",
        f"The raw API median is {raw.median():g} and the cleaned median is {years.median():g} in signed years.",
    )
    matches = read("interim", "merge_counts").set_index("status").rows.sort_values(ascending=False)
    ax = canvas()
    matches.plot.bar(
        ax=ax,
        rot=0,
        color=[TEAL if k == "Matched objects" else OCHRE for k in matches.index],
        width=0.6,
    )
    ax.bar_label(ax.containers[0], padding=4)
    ax.set_ylim(0, max(matches) * 1.18)
    save(
        ax,
        "06_merge",
        "Coverage of dynasty ranges",
        "Outer join status",
        "Rows (count)",
        f"{matches['Matched objects']:,} objects matched and {matches['Museum only']:,} did not. "
        f"{matches['Dynasty only']:,} reference ranges had no assigned objects.",
    )
    md(
        "visualization_notes",
        "# Visualization notes\n\n"
        + "\n\n".join(
            f"## {title}\n\n![{title}](figures/{name}.png)\n\n{note}" for name, title, note in notes
        ),
    )
    return notes
