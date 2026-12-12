"""Matplotlib chart builders (no Qt, no pyplot -> thread safe).  All text goes through an i18n
callback and Arabic text is shaped when `arabic_reshaper` + `python-bidi` are installed."""
import io
import re

import numpy as np
import pandas as pd
from matplotlib.figure import Figure
from scipy import stats as sps

from core.data_handler import DataError, is_num
from core.analysis import column_kind

try:  # optional: proper Arabic letters inside charts
    import arabic_reshaper
    from bidi.algorithm import get_display
    ARABIC_OK = True
except Exception:  # pragma: no cover
    ARABIC_OK = False

_AR = re.compile(r"[\u0600-\u06FF]")
PALETTE = ["#4f46e5", "#06b6d4", "#f59e0b", "#10b981", "#ef4444", "#8b5cf6", "#ec4899", "#84cc16", "#0ea5e9", "#f97316"]
THEMES = {
    "light": dict(bg="#ffffff", fg="#1f2937", grid="#e5e7eb", muted="#6b7280"),
    "dark": dict(bg="#151a26", fg="#e5e7eb", grid="#2b3345", muted="#94a3b8"),
}
CHART_KINDS = ["histogram", "box", "violin", "bar", "pie", "scatter", "line", "heatmap", "pairplot", "qq", "missing"]


def shape(text):
    text = str(text)
    if ARABIC_OK and _AR.search(text):
        return get_display(arabic_reshaper.reshape(text))
    return text


def _setup(fig, theme):
    t = THEMES.get(theme, THEMES["light"])
    fig.clear()
    fig.set_facecolor(t["bg"])
    ax = fig.add_subplot(111)
    _style_ax(ax, t)
    return ax, t


def _style_ax(ax, t):
    ax.set_facecolor(t["bg"])
    for s in ax.spines.values():
        s.set_color(t["grid"])
    ax.tick_params(colors=t["muted"], labelsize=9)
    ax.xaxis.label.set_color(t["fg"])
    ax.yaxis.label.set_color(t["fg"])
    ax.title.set_color(t["fg"])
    ax.grid(True, color=t["grid"], linewidth=0.7, alpha=0.8)
    ax.set_axisbelow(True)


def _legend(ax, t, **kw):
    leg = ax.legend(frameon=True, facecolor=t["bg"], edgecolor=t["grid"], fontsize=9, **kw)
    if leg:
        for tx in leg.get_texts():
            tx.set_color(t["fg"])


def _need(df, col, numeric=False, name=None):
    if not col or col not in df.columns:
        raise DataError("err_chart_need", what=name or "column")
    if numeric and not is_num(df[col]):
        raise DataError("err_not_numeric", column=col)


def _groups(df, num, grp, limit=8):
    d = df[[num, grp]].dropna()
    order = d[grp].value_counts().head(limit).index
    return [(str(g), d.loc[d[grp] == g, num].astype(float).values) for g in order]


def make_chart(fig, kind, df, p, theme="light", tt=lambda k, **kw: k):
    """Draw `kind` into `fig`. `p` = dict(x, y, hue, bins, kde, reg, agg, top, cols). Raises DataError."""
    if df is None or df.empty:
        raise DataError("err_no_data")
    ax, t = _setup(fig, theme)
    x, y, hue = p.get("x"), p.get("y"), p.get("hue")
    X, Y = shape(x or ""), shape(y or "")

    if kind == "histogram":
        _need(df, x, True, "x")
        bins = int(p.get("bins", 20))
        if hue and hue in df.columns and hue != x:
            for i, (g, v) in enumerate(_groups(df, x, hue, 6)):
                ax.hist(v, bins=bins, alpha=.55, label=shape(g), color=PALETTE[i % len(PALETTE)], density=bool(p.get("kde")))
            _legend(ax, t)
        else:
            v = df[x].dropna().astype(float)
            ax.hist(v, bins=bins, color=PALETTE[0], alpha=.85, edgecolor=t["bg"], density=bool(p.get("kde")))
            if p.get("kde") and v.nunique() > 1:
                xs = np.linspace(v.min(), v.max(), 200)
                ax.plot(xs, sps.gaussian_kde(v)(xs), color=PALETTE[2], linewidth=2.2)
            ax.axvline(v.mean(), color=PALETTE[4], linestyle="--", linewidth=1.4, label=f"{tt('stat_mean')}: {v.mean():.2f}")
            ax.axvline(v.median(), color=PALETTE[3], linestyle=":", linewidth=1.6, label=f"{tt('stat_median')}: {v.median():.2f}")
            _legend(ax, t)
        ax.set_title(shape(tt("c_hist_title", column=x)))
        ax.set_xlabel(X)
        ax.set_ylabel(shape(tt("c_density") if p.get("kde") else tt("c_frequency")))

    elif kind in ("box", "violin"):
        _need(df, x, True, "x")
        if hue and hue in df.columns and hue != x:
            gs = _groups(df, x, hue, 12)
            data, labels = [v for _, v in gs], [shape(g) for g, _ in gs]
        else:
            data, labels = [df[x].dropna().astype(float).values], [X]
        if kind == "box":
            kw = dict(patch_artist=True, showmeans=True, medianprops=dict(color=t["fg"], linewidth=1.8),
                      flierprops=dict(markerfacecolor=PALETTE[4], markeredgecolor=PALETTE[4], markersize=4))
            try:
                bp = ax.boxplot(data, tick_labels=labels, **kw)  # matplotlib >= 3.9
            except TypeError:
                bp = ax.boxplot(data, labels=labels, **kw)
        else:
            bp = ax.violinplot([d for d in data if len(d) > 1] or data, showmedians=True, showextrema=True)
            ax.set_xticks(range(1, len(labels) + 1))
            ax.set_xticklabels(labels)
        if kind == "box":
            for i, patch in enumerate(bp["boxes"]):
                patch.set_facecolor(PALETTE[i % len(PALETTE)])
                patch.set_alpha(.7)
        else:
            for i, body in enumerate(bp["bodies"]):
                body.set_facecolor(PALETTE[i % len(PALETTE)])
                body.set_alpha(.7)
            for k in ("cmedians", "cmins", "cmaxes", "cbars"):
                if k in bp:
                    bp[k].set_color(t["muted"])
        ax.set_title(shape(tt("c_box_title" if kind == "box" else "c_violin_title", column=x)))
        ax.set_ylabel(X)
        if len(labels) > 5:
            fig.autofmt_xdate(rotation=30)

    elif kind == "bar":
        _need(df, x, False, "x")
        top = int(p.get("top", 10))
        if y and y in df.columns and is_num(df[y]) and y != x:
            agg = p.get("agg", "mean")
            g = df.groupby(x, dropna=True, observed=True)[y].agg(agg).sort_values(ascending=False).head(top)
            ylab = shape(tt("c_agg_of", agg=tt("agg_" + agg), column=y))
            title = tt("c_bar_agg_title", agg=tt("agg_" + agg), column=y, by=x)
        else:
            g = df[x].value_counts().head(top)
            ylab, title = shape(tt("c_count")), tt("c_bar_title", column=x)
        labels = [shape(str(i)) for i in g.index]
        bars = ax.bar(labels, g.values, color=[PALETTE[i % len(PALETTE)] for i in range(len(g))], alpha=.9)
        for b, v in zip(bars, g.values):
            ax.annotate(f"{v:,.1f}" if isinstance(v, (float, np.floating)) else f"{v:,}", (b.get_x() + b.get_width() / 2, b.get_height()),
                        ha="center", va="bottom", fontsize=8, color=t["muted"])
        ax.set_title(shape(title))
        ax.set_xlabel(X)
        ax.set_ylabel(ylab)
        ax.grid(False, axis="x")
        if len(labels) > 5:
            fig.autofmt_xdate(rotation=35)

    elif kind == "pie":
        _need(df, x, False, "x")
        vc = df[x].value_counts()
        if len(vc) > 8:
            vc = pd.concat([vc.head(7), pd.Series({tt("c_other"): int(vc.iloc[7:].sum())})])
        ax.grid(False)
        wedges, texts, autos = ax.pie(vc.values, labels=[shape(str(i)) for i in vc.index], autopct="%1.1f%%", startangle=90,
                                      colors=PALETTE[:len(vc)], wedgeprops=dict(edgecolor=t["bg"], linewidth=2), pctdistance=.78)
        for tx in texts:
            tx.set_color(t["fg"])
        for a in autos:
            a.set_color("white")
            a.set_fontsize(9)
        ax.axis("equal")
        ax.set_title(shape(tt("c_pie_title", column=x)))

    elif kind == "scatter":
        _need(df, x, True, "x")
        _need(df, y, True, "y")
        d = df[[c for c in {x, y, hue} if c]].dropna() if hue and hue in df.columns else df[[x, y]].dropna()
        if hue and hue in df.columns and hue not in (x, y):
            if is_num(df[hue]) and column_kind(df[hue]) == "numeric":
                sc = ax.scatter(d[x], d[y], c=d[hue], cmap="viridis", s=26, alpha=.8)
                cb = fig.colorbar(sc, ax=ax)
                cb.set_label(shape(hue), color=t["fg"])
                cb.ax.tick_params(colors=t["muted"])
            else:
                for i, g in enumerate(d[hue].value_counts().head(8).index):
                    s = d[d[hue] == g]
                    ax.scatter(s[x], s[y], s=26, alpha=.8, label=shape(str(g)), color=PALETTE[i % len(PALETTE)])
                _legend(ax, t, title=shape(hue))
        else:
            ax.scatter(d[x], d[y], s=26, alpha=.75, color=PALETTE[0])
        if p.get("reg") and len(d) > 2 and d[x].nunique() > 1:
            r = sps.linregress(d[x].astype(float), d[y].astype(float))
            xs = np.linspace(d[x].min(), d[x].max(), 100)
            ax.plot(xs, r.intercept + r.slope * xs, color=PALETTE[4], linewidth=2.2,
                    label=f"y = {r.slope:.3g}x + {r.intercept:.3g}   (R² = {r.rvalue ** 2:.3f})")
            _legend(ax, t, loc="best")
        ax.set_title(shape(tt("c_scatter_title", x=x, y=y)))
        ax.set_xlabel(X)
        ax.set_ylabel(Y)

    elif kind == "line":
        _need(df, x, False, "x")
        if y and y in df.columns and is_num(df[y]):
            d = df[[x, y]].dropna().sort_values(x)
            if d[x].duplicated().any():
                d = d.groupby(x, observed=True)[y].mean().reset_index()
            ax.plot(d[x], d[y], color=PALETTE[0], linewidth=2, marker="o" if len(d) < 60 else None, markersize=4)
            ax.set_xlabel(X)
            ax.set_ylabel(Y)
            ax.set_title(shape(tt("c_line_title", y=y, x=x)))
        else:
            _need(df, x, True, "x")
            ax.plot(df.index, df[x], color=PALETTE[0], linewidth=2)
            ax.set_xlabel(shape(tt("c_index")))
            ax.set_ylabel(X)
            ax.set_title(shape(tt("c_line_index_title", column=x)))
        fig.autofmt_xdate()

    elif kind == "heatmap":
        cols = [c for c in (p.get("cols") or df.columns) if c in df.columns and is_num(df[c])][:25]
        if len(cols) < 2:
            raise DataError("err_need_two_numeric")
        corr = df[cols].astype(float).corr(method=p.get("method", "pearson"))
        ax.grid(False)
        im = ax.imshow(corr.values, cmap="RdBu_r", vmin=-1, vmax=1)
        ax.set_xticks(range(len(cols)))
        ax.set_yticks(range(len(cols)))
        ax.set_xticklabels([shape(c) for c in cols], rotation=40, ha="right")
        ax.set_yticklabels([shape(c) for c in cols])
        if len(cols) <= 14:
            for i in range(len(cols)):
                for j in range(len(cols)):
                    v = corr.values[i, j]
                    ax.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=8, color="white" if abs(v) > .55 else "#111827")
        cb = fig.colorbar(im, ax=ax)
        cb.ax.tick_params(colors=t["muted"])
        ax.set_title(shape(tt("c_heatmap_title")))

    elif kind == "pairplot":
        fig.clear()
        fig.set_facecolor(t["bg"])
        cols = [c for c in (p.get("cols") or df.columns) if c in df.columns and is_num(df[c])][:6]
        if len(cols) < 2:
            raise DataError("err_need_two_numeric")
        n = len(cols)
        d = df[cols].dropna()
        if len(d) > 1500:
            d = d.sample(1500, random_state=1)
        axes = fig.subplots(n, n)
        for i, ci in enumerate(cols):
            for j, cj in enumerate(cols):
                a = axes[i][j]
                _style_ax(a, t)
                a.grid(False)
                if i == j:
                    a.hist(d[ci], bins=15, color=PALETTE[0], alpha=.85)
                else:
                    a.scatter(d[cj], d[ci], s=5, alpha=.5, color=PALETTE[1])
                if i == n - 1:
                    a.set_xlabel(shape(cj), fontsize=8)
                else:
                    a.set_xticklabels([])
                if j == 0:
                    a.set_ylabel(shape(ci), fontsize=8)
                else:
                    a.set_yticklabels([])
        fig.suptitle(shape(tt("c_pair_title")), color=t["fg"])

    elif kind == "qq":
        _need(df, x, True, "x")
        v = df[x].dropna().astype(float)
        if len(v) < 5:
            raise DataError("err_not_enough_data")
        (osm, osr), (slope, intercept, r) = sps.probplot(v, dist="norm")
        ax.scatter(osm, osr, s=22, color=PALETTE[0], alpha=.8)
        ax.plot(osm, intercept + slope * np.asarray(osm), color=PALETTE[4], linewidth=2)
        ax.set_title(shape(tt("c_qq_title", column=x)))
        ax.set_xlabel(shape(tt("c_theoretical")))
        ax.set_ylabel(shape(tt("c_sample")))

    elif kind == "missing":
        m = df.isna().sum()
        m = m[m > 0].sort_values(ascending=False)
        if m.empty:
            ax.grid(False)
            ax.text(.5, .5, shape(tt("c_no_missing")), ha="center", va="center", color=t["fg"], fontsize=14, transform=ax.transAxes)
            ax.set_xticks([])
            ax.set_yticks([])
        else:
            pct = m / len(df) * 100
            bars = ax.barh([shape(c) for c in m.index][::-1], pct.values[::-1], color=PALETTE[2])
            for b, v, c in zip(bars, pct.values[::-1], m.values[::-1]):
                ax.annotate(f"{v:.1f}%  ({c})", (b.get_width(), b.get_y() + b.get_height() / 2), va="center", fontsize=8,
                            color=t["muted"], xytext=(4, 0), textcoords="offset points")
            ax.set_xlabel(shape(tt("c_missing_pct")))
            ax.set_xlim(0, max(pct.max() * 1.25, 5))
            ax.grid(False, axis="y")
        ax.set_title(shape(tt("c_missing_title")))
    else:
        raise DataError("err_unknown_chart", kind=str(kind))
    try:
        if kind != "pairplot":
            fig.tight_layout()
    except Exception:
        pass
    return fig


def fig_to_png(fig, dpi=130):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, facecolor=fig.get_facecolor(), bbox_inches="tight")
    return buf.getvalue()


def suggest_chart(df, x=None, y=None):
    """A sensible default chart for the chosen columns."""
    if x is None:
        return "missing"
    kx = column_kind(df[x])
    ky = column_kind(df[y]) if y and y in df.columns else None
    if kx == "numeric" and ky == "numeric":
        return "scatter"
    if kx in ("categorical", "boolean", "text"):
        return "bar"
    if kx == "datetime":
        return "line"
    return "histogram"
