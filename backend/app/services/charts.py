"""Server-side charts (matplotlib, Agg). One rendering pipeline feeds the UI, PNG downloads and the
PDF/DOCX reports so they can never drift apart. Palette = validated colorblind-safe categorical
palette; each label keeps one colour project-wide via ``color_map``."""
import io
import textwrap

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from .datasets import meta_types  # noqa: E402

PALETTE = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
OTHER = "#8a8a8a"
INK, INK2, GRID, SURFACE = "#191919", "#666666", "#e6e6e6", "#ffffff"
MAX_BARS = 25


class ChartError(ValueError):
    pass


def color_for(color_map: dict, label) -> str:
    """Stable colour per label across the whole project (assigned in order of first use)."""
    key = str(label)
    if key not in color_map:
        idx = len(color_map)
        color_map[key] = PALETTE[idx] if idx < len(PALETTE) else OTHER
    return color_map[key]


def suggest(meta, x, y=None):
    t = meta_types(meta)
    if x not in t or (y is not None and y not in t):
        raise ChartError("Unknown variable.")
    tx, ty = t[x], (t[y] if y else None)
    if ty is None:
        return {"categorical": ["bar", "pie"], "numeric": ["histogram"]}.get(tx, [])
    pair = {tx, ty}
    if tx == ty == "categorical":
        return ["bar"]
    if pair == {"categorical", "numeric"}:
        return ["box"]
    if tx == ty == "numeric":
        return ["scatter"]
    if pair == {"date", "numeric"}:
        return ["line"]
    return []


def available_types(meta):
    has_date = any(m["type"] == "date" for m in meta)
    return ["bar", "pie", "histogram", "box", "scatter"] + (["line"] if has_date else [])


def _style(ax):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#bdbdbd")
    ax.tick_params(colors=INK2, labelsize=8, length=3)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def _wrap(label, width=14):
    return "\n".join(textwrap.wrap(str(label), width)) or str(label)


def _png(fig):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, facecolor=SURFACE, bbox_inches="tight")
    plt.close(fig)
    return buf.getvalue()


def _fig(w=6.4, h=4.0):
    fig, ax = plt.subplots(figsize=(w, h), facecolor=SURFACE)
    ax.set_facecolor(SURFACE)
    _style(ax)
    return fig, ax


def _title(ax, text):
    ax.set_title(text, loc="left", fontsize=10.5, color=INK, fontweight="bold", pad=10)


def render(chart_type, df, meta, x, y=None, options=None, color_map=None):
    options = options or {}
    color_map = color_map if color_map is not None else {}
    allowed = suggest(meta, x, y)
    # normalise axis order so categorical is x for box
    t = meta_types(meta)
    if chart_type == "box" and y and t[x] == "numeric":
        x, y = y, x
    if chart_type == "line" and y and t[x] == "numeric":
        x, y = y, x
    if chart_type not in allowed:
        if chart_type == "line" and not any(m["type"] == "date" for m in meta):
            raise ChartError("Line charts need a date/time column; this dataset has none.")
        raise ChartError(f"A {chart_type} chart does not fit the selected variable types. "
                         f"Suggested: {', '.join(allowed) or 'none'}.")
    fn = {"bar": _bar, "pie": _pie, "histogram": _hist, "box": _box, "scatter": _scatter, "line": _line}[chart_type]
    png, title = fn(df, x, y, options, color_map)
    return png, title


def _bar(df, x, y, o, cm):
    pct = bool(o.get("percent"))
    if y is None:
        s = df[x].dropna().astype(str)
        if s.empty:
            raise ChartError("No data to plot.")
        vc = s.value_counts().sort_index()
        truncated = len(vc) > MAX_BARS
        vc = vc.sort_values(ascending=False).head(MAX_BARS) if truncated else vc
        vals = 100 * vc / vc.sum() if pct else vc
        fig, ax = _fig(max(6.4, 0.45 * len(vc) + 3))
        bars = ax.bar([_wrap(i) for i in vc.index], vals.values, color=[color_for(cm, i) for i in vc.index],
                      edgecolor=SURFACE, linewidth=1.2, width=0.7)
        for b, v, cnt in zip(bars, vals.values, vc.values):
            label = f"{v:.1f}%" if pct else f"{int(cnt)}"
            ax.annotate(label, (b.get_x() + b.get_width() / 2, b.get_height()), ha="center", va="bottom",
                        fontsize=8, color=INK, xytext=(0, 2), textcoords="offset points")
        ax.set_ylabel("Percentage of cases" if pct else "Frequency", color=INK2, fontsize=9)
        ax.set_xlabel(x, color=INK2, fontsize=9)
        ax.margins(y=0.12)
        title = o.get("title") or f"{x}: {'percentage' if pct else 'frequency'}" + (f" (top {MAX_BARS})" if truncated else "")
        _title(ax, title)
        return _png(fig), title
    ct = pd.crosstab(df[x].dropna().astype(str).where(df[y].notna()).dropna(), df[y].dropna().astype(str))
    if ct.empty:
        raise ChartError("No data to plot.")
    ct = ct.iloc[:MAX_BARS]
    stacked = bool(o.get("stacked"))
    data = ct.div(ct.sum(axis=1), axis=0) * 100 if (pct and stacked) else (100 * ct / ct.values.sum() if pct else ct)
    fig, ax = _fig(max(6.4, 0.7 * len(ct) + 3))
    n_series = len(ct.columns)
    xs = np.arange(len(ct))
    width = 0.75 if stacked else 0.75 / n_series
    bottom = np.zeros(len(ct))
    for i, col in enumerate(ct.columns):
        vals = data[col].values
        color = color_for(cm, col)
        if stacked:
            ax.bar(xs, vals, 0.7, bottom=bottom, label=str(col), color=color, edgecolor=SURFACE, linewidth=1.2)
            bottom += vals
        else:
            ax.bar(xs - 0.375 + width * (i + 0.5), vals, width * 0.92, label=str(col), color=color,
                   edgecolor=SURFACE, linewidth=1.2)
            for xx, v, c in zip(xs - 0.375 + width * (i + 0.5), vals, ct[col].values):
                ax.annotate(f"{v:.0f}%" if pct else f"{int(c)}", (xx, v), ha="center", va="bottom", fontsize=7,
                            color=INK, xytext=(0, 2), textcoords="offset points")
    ax.set_xticks(xs)
    ax.set_xticklabels([_wrap(i) for i in ct.index])
    ax.set_ylabel(("Percentage" + (" within group" if stacked else "")) if pct else "Frequency", color=INK2, fontsize=9)
    ax.set_xlabel(x, color=INK2, fontsize=9)
    ax.legend(title=y, frameon=False, fontsize=8, title_fontsize=8, labelcolor=INK, loc="upper left",
              bbox_to_anchor=(1.01, 1))
    ax.margins(y=0.12)
    title = o.get("title") or f"{x} by {y} ({'stacked' if stacked else 'grouped'})"
    _title(ax, title)
    return _png(fig), title


def _pie(df, x, y, o, cm):
    s = df[x].dropna().astype(str)
    if s.empty:
        raise ChartError("No data to plot.")
    vc = s.value_counts().sort_index()
    if len(vc) > 12:
        raise ChartError("Pie charts support at most 12 categories; use a bar chart instead.")
    fig, ax = plt.subplots(figsize=(6.4, 4.2), facecolor=SURFACE)
    total = vc.sum()
    wedges, _ = ax.pie(vc.values, colors=[color_for(cm, i) for i in vc.index], startangle=90, counterclock=False,
                       wedgeprops={"edgecolor": SURFACE, "linewidth": 2})
    ax.legend(wedges, [f"{k} — {v} ({100 * v / total:.1f}%)" for k, v in vc.items()], title=x, frameon=False,
              fontsize=8, title_fontsize=8, labelcolor=INK, loc="center left", bbox_to_anchor=(1.0, 0.5))
    ax.axis("equal")
    title = o.get("title") or f"{x}: proportions (N = {total})"
    ax.set_title(title, loc="left", fontsize=10.5, color=INK, fontweight="bold")
    return _png(fig), title


def _hist(df, x, y, o, cm):
    v = df[x].dropna().astype(float)
    if len(v) < 2:
        raise ChartError("Need at least 2 numeric values for a histogram.")
    bins = o.get("bins")
    edges = np.histogram_bin_edges(v, bins=int(bins) if bins else "auto")
    fig, ax = _fig()
    ax.hist(v, bins=edges, color=PALETTE[0], edgecolor=SURFACE, linewidth=1.0)
    ax.set_xlabel(x, color=INK2, fontsize=9)
    ax.set_ylabel("Frequency", color=INK2, fontsize=9)
    title = o.get("title") or f"Distribution of {x} (n = {len(v)})"
    _title(ax, title)
    return _png(fig), title


def _box(df, x, y, o, cm):
    if y is None:
        raise ChartError("Select a numeric variable and a categorical grouping variable.")
    sub = df[[x, y]].dropna()
    groups = {str(k): g[y].astype(float).values for k, g in sub.groupby(x, sort=True)}
    if len(groups) < 2:
        raise ChartError("Box plots need at least 2 groups.")
    if len(groups) > 12:
        raise ChartError("Too many groups for a box plot (maximum 12).")
    fig, ax = _fig(max(6.4, 0.9 * len(groups) + 3))
    bp = ax.boxplot(list(groups.values()), patch_artist=True, widths=0.55,
                    tick_labels=[f"{_wrap(k, 12)}\n(n={len(v)})" for k, v in groups.items()],
                    medianprops={"color": INK, "linewidth": 1.8},
                    whiskerprops={"color": INK2}, capprops={"color": INK2},
                    flierprops={"marker": "o", "markersize": 4, "markerfacecolor": "none", "markeredgecolor": INK2})
    for patch, k in zip(bp["boxes"], groups):
        patch.set_facecolor(color_for(cm, k))
        patch.set_edgecolor(INK2)
        patch.set_alpha(0.9)
    ax.set_ylabel(y, color=INK2, fontsize=9)
    ax.set_xlabel(x, color=INK2, fontsize=9)
    title = o.get("title") or f"{y} by {x}"
    _title(ax, title)
    return _png(fig), title


def _scatter(df, x, y, o, cm):
    if y is None:
        raise ChartError("Select two numeric variables.")
    sub = df[[x, y]].dropna().astype(float)
    if len(sub) < 2:
        raise ChartError("Need at least 2 complete observations for a scatter plot.")
    fig, ax = _fig()
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.scatter(sub[x], sub[y], s=22, color=PALETTE[0], alpha=0.75, edgecolors=SURFACE, linewidths=0.6)
    ax.set_xlabel(x, color=INK2, fontsize=9)
    ax.set_ylabel(y, color=INK2, fontsize=9)
    title = o.get("title") or f"{y} vs {x} (n = {len(sub)})"
    _title(ax, title)
    return _png(fig), title


def _line(df, x, y, o, cm):
    if y is None:
        raise ChartError("Select a date column and a numeric variable.")
    agg = o.get("agg", "mean")
    if agg not in ("mean", "sum", "count"):
        raise ChartError("agg must be mean, sum or count.")
    sub = df[[x, y]].dropna()
    if len(sub) < 2:
        raise ChartError("Need at least 2 observations for a line chart.")
    g = sub.groupby(x)[y].agg(agg).sort_index()
    fig, ax = _fig()
    ax.plot(g.index, g.values, color=PALETTE[0], linewidth=2, marker="o" if len(g) <= 40 else None, markersize=4)
    fig.autofmt_xdate()
    ax.set_xlabel(x, color=INK2, fontsize=9)
    ax.set_ylabel(f"{agg} of {y}" if agg != "count" else f"count of {y}", color=INK2, fontsize=9)
    title = o.get("title") or f"{y} over time ({agg})"
    _title(ax, title)
    return _png(fig), title
