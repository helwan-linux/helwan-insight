"""Self-contained HTML analysis report (charts embedded as base64 PNG)."""
import base64
import datetime
import html

import pandas as pd
from matplotlib.figure import Figure

from core import analysis as A
from core import charts
from core.data_handler import is_num
from core.describe import describe_op
from utils.i18n import tr_lang


def _img(kind, df, params, lang, theme="light", size=(7.2, 4.2)):
    fig = Figure(figsize=size)
    clang = "en" if (lang == "ar" and not charts.ARABIC_OK) else lang
    try:
        charts.make_chart(fig, kind, df, params, theme, lambda k, **kw: tr_lang(clang, k, **kw))
    except Exception:
        return ""
    b64 = base64.b64encode(charts.fig_to_png(fig, 110)).decode()
    return f'<img alt="" src="data:image/png;base64,{b64}">'


def _fmt(v):
    if isinstance(v, float):
        return f"{v:,.4g}" if abs(v) >= 1e4 or (v != 0 and abs(v) < 1e-3) else f"{v:,.3f}".rstrip("0").rstrip(".")
    return html.escape(str(v))


def _table(df, index=False):
    d = df.reset_index() if index else df
    head = "".join(f"<th>{html.escape(str(c))}</th>" for c in d.columns)
    body = ""
    for row in d.itertuples(index=False):
        body += "<tr>" + "".join(f"<td>{_fmt(v) if pd.notna(v) else ''}</td>" for v in row) + "</tr>"
    return f"<div class='scroll'><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"


def build_report(handler, lang="en"):
    t = lambda k, **kw: tr_lang(lang, k, **kw)
    df = handler.get_dataframe()
    n, m = df.shape
    score, issues = A.quality(df)
    prof = A.profile(df)
    nums = [c for c in df.columns if is_num(df[c])]
    cats = [c for c in df.columns if not is_num(df[c]) and A.column_kind(df[c]) in ("categorical", "boolean")]
    miss, dups = int(df.isna().sum().sum()), int(df.duplicated().sum())
    color = "#16a34a" if score >= 80 else "#d97706" if score >= 55 else "#dc2626"
    esc = html.escape
    parts = []
    rtl = lang == "ar"
    parts.append(f"""<!doctype html><html lang="{lang}" dir="{'rtl' if rtl else 'ltr'}"><head><meta charset="utf-8">
<title>{esc(t('report_title'))}</title><style>
:root{{--bg:#f4f6fb;--card:#fff;--text:#1b2336;--muted:#667085;--line:#e2e6f0;--accent:#4f46e5}}
@media (prefers-color-scheme:dark){{:root{{--bg:#0d1020;--card:#161b30;--text:#e6e9f5;--muted:#8b93b0;--line:#272e4a;--accent:#818cf8}}}}
body{{margin:0;background:var(--bg);color:var(--text);font:15px/1.6 system-ui,'Segoe UI',Tahoma,sans-serif}}
.wrap{{max-width:1050px;margin:0 auto;padding:28px 18px 60px}}
h1{{margin:0 0 4px;font-size:30px}} h2{{margin:34px 0 12px;font-size:20px;border-inline-start:5px solid var(--accent);padding-inline-start:10px}}
.muted{{color:var(--muted)}} .cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:18px 0}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 16px}} .card b{{display:block;font-size:26px}}
.score{{display:flex;align-items:center;gap:18px}} .ring{{width:92px;height:92px;border-radius:50%;display:grid;place-items:center;
font-size:26px;font-weight:800;background:conic-gradient({color} {score * 3.6}deg,var(--line) 0)}} .ring span{{background:var(--card);width:70px;height:70px;border-radius:50%;display:grid;place-items:center}}
table{{border-collapse:collapse;width:100%;font-size:13px;background:var(--card)}} th,td{{padding:7px 10px;border-bottom:1px solid var(--line);text-align:start;white-space:nowrap}}
th{{color:var(--muted);position:sticky;top:0;background:var(--card)}} .scroll{{overflow-x:auto;border:1px solid var(--line);border-radius:12px}}
.issue{{padding:8px 12px;border-radius:10px;margin:6px 0;background:var(--card);border:1px solid var(--line)}}
.bad{{border-inline-start:5px solid #dc2626}} .warn{{border-inline-start:5px solid #d97706}} .info{{border-inline-start:5px solid #0891b2}} .ok{{border-inline-start:5px solid #16a34a}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:14px}} img{{max-width:100%;border-radius:12px;border:1px solid var(--line);background:#fff}}
footer{{margin-top:50px;color:var(--muted);font-size:12px;text-align:center}}
@media print{{body{{background:#fff}} .card,.issue{{break-inside:avoid}}}}
</style></head><body><div class="wrap">""")
    parts.append(f"<h1>📊 {esc(t('report_title'))}</h1><div class='muted'>{esc(handler.load_info.get('file', ''))} · "
                 f"{datetime.datetime.now():%Y-%m-%d %H:%M}</div>")
    parts.append("<div class='cards'>" + "".join(
        f"<div class='card'><span class='muted'>{esc(t(k))}</span><b>{v}</b></div>" for k, v in
        [("rep_rows", f"{n:,}"), ("rep_cols", m), ("rep_numeric", len(nums)), ("rep_categorical", len(cats)),
         ("rep_missing", f"{miss:,}"), ("rep_duplicates", dups)]) + "</div>")

    parts.append(f"<h2>{esc(t('rep_quality'))}</h2><div class='score'><div class='ring'><span>{score}</span></div>"
                 f"<div><b>{esc(t('quality_score'))}</b><div class='muted'>{esc(t('quality_hint'))}</div></div></div>")
    for i in issues:
        parts.append(f"<div class='issue {i['level']}'>{esc(t(i['key'], **i['args']))}</div>")

    if handler.log:
        parts.append(f"<h2>{esc(t('rep_steps'))}</h2><ol>" + "".join(f"<li>{esc(describe_op(op, t))}</li>" for op in handler.log) + "</ol>")

    parts.append(f"<h2>{esc(t('rep_columns'))}</h2>")
    rows = []
    for p in prof:
        rows.append({t("col_name"): p["name"], t("col_kind"): t("kind_" + p["kind"]), t("col_type"): p["dtype"],
                     t("col_missing"): f"{p['missing']} ({p['missing_pct']}%)", t("col_unique"): p["unique"],
                     t("col_summary"): (f"{t('stat_mean')} {_fmt(p['mean'])} · {t('stat_std')} {_fmt(p['std'])} · [{_fmt(p['min'])} – {_fmt(p['max'])}]"
                                        if "mean" in p else (", ".join(f"{k} ({v})" for k, v in p.get("top", []))
                                                             if p.get("top") else ""))})
    parts.append(_table(pd.DataFrame(rows)))

    if nums:
        d = A.descriptive(df, nums[:12])
        d.index = [t("stat_" + i) for i in d.index]
        parts.append(f"<h2>{esc(t('rep_descriptive'))}</h2>" + _table(d, True))

    if miss:
        parts.append(f"<h2>{esc(t('rep_missing_chart'))}</h2>" + _img("missing", df, {}, lang))
    if len(nums) >= 2:
        corr = A.correlation(df, nums)
        parts.append(f"<h2>{esc(t('rep_correlation'))}</h2>" + _img("heatmap", df, {"cols": nums[:14]}, lang, size=(7.4, 5.6)))
        sp = A.strong_pairs(corr, 0.5)
        if sp:
            parts.append("<ul>" + "".join(f"<li><b>{esc(a)}</b> ↔ <b>{esc(b)}</b>: {r:+.2f}</li>" for a, b, r in sp) + "</ul>")
    if nums:
        parts.append(f"<h2>{esc(t('rep_distributions'))}</h2><div class='grid'>" +
                     "".join(_img("histogram", df, {"x": c, "kde": True}, lang) for c in nums[:6]) + "</div>")
    if cats:
        parts.append(f"<h2>{esc(t('rep_categories'))}</h2><div class='grid'>" +
                     "".join(_img("bar", df, {"x": c, "top": 10}, lang) for c in cats[:4]) + "</div>")
    parts.append(f"<h2>{esc(t('rep_preview'))}</h2>" + _table(df.head(15)))
    parts.append(f"<footer>Helwan Insight · {esc(t('rep_generated'))}</footer></div></body></html>")
    return "".join(parts)
