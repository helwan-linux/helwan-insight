import pandas as pd
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (QAbstractItemView, QGridLayout, QGroupBox, QHBoxLayout, QPushButton, QScrollArea, QTextEdit,
                             QVBoxLayout, QWidget)

from core import analysis as A
from core.describe import describe_op
from ui.common import ChartWidget, ScoreRing, fill_table, fmt_value, label, make_card, make_table
from utils.i18n import tr

ICON = {"ok": "✅", "info": "💡", "warn": "⚠️", "bad": "❌"}


class OverviewPage(QScrollArea):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setWidgetResizable(True)
        body = QWidget()
        self.setWidget(body)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 6, 0)
        lay.setSpacing(14)
        lay.addWidget(label(tr("nav_overview"), "h1"))
        lay.addWidget(label(tr("overview_help"), "muted", wrap=True))

        hero = make_card()
        hl = QHBoxLayout(hero)
        hl.setContentsMargins(24, 18, 24, 18)
        hl.setSpacing(22)
        self.ring = ScoreRing()
        hl.addWidget(self.ring)
        col = QVBoxLayout()
        col.addStretch()
        self.title = label(tr("overview_no_data"), "big")
        self.sub = label("", "muted", wrap=True)
        col.addWidget(self.title)
        col.addWidget(self.sub)
        row = QHBoxLayout()
        self.auto_btn = QPushButton("✨  " + tr("btn_auto_clean"))
        self.auto_btn.setObjectName("primary")
        self.auto_btn.clicked.connect(self.auto_clean)
        self.missing_btn = QPushButton("🕳  " + tr("btn_show_missing"))
        self.missing_btn.clicked.connect(lambda: win.show_chart("missing"))
        row.addWidget(self.auto_btn)
        row.addWidget(self.missing_btn)
        row.addStretch()
        col.addLayout(row)
        col.addStretch()
        hl.addLayout(col, 1)
        lay.addWidget(hero)

        grid = QGridLayout()
        grid.setSpacing(12)
        self.stats = {}
        for i, k in enumerate(["rep_rows", "rep_cols", "rep_numeric", "rep_categorical", "rep_missing", "rep_duplicates"]):
            c = make_card()
            cl = QVBoxLayout(c)
            cl.setContentsMargins(16, 12, 16, 12)
            v = label("–", "big")
            self.stats[k] = v
            cl.addWidget(v)
            cl.addWidget(label(tr(k), "muted"))
            grid.addWidget(c, 0, i)
        lay.addLayout(grid)

        self.issues_box = QGroupBox(tr("grp_issues"))
        self.issues_lay = QVBoxLayout(self.issues_box)
        self.issues_lay.setSpacing(8)
        lay.addWidget(self.issues_box)

        cols = QGroupBox(tr("grp_columns"))
        cl = QVBoxLayout(cols)
        self.table = make_table()
        self.table.setMinimumHeight(260)
        self.table.itemSelectionChanged.connect(self.show_detail)
        cl.addWidget(self.table)
        lay.addWidget(cols)

        self.detail = QGroupBox(tr("grp_detail"))
        dl = QHBoxLayout(self.detail)
        self.detail_text = QTextEdit()
        self.detail_text.setReadOnly(True)
        self.detail_text.setMaximumWidth(380)
        self.detail_text.setMinimumHeight(300)
        dl.addWidget(self.detail_text)
        self.chart = ChartWidget(size=(6, 3.6))
        self.chart.setMinimumHeight(300)
        dl.addWidget(self.chart, 1)
        lay.addWidget(self.detail)
        lay.addStretch()
        self.profile = []

    def refresh(self):
        df = self.win.df
        p = self.win.pal()
        has = df is not None
        for w in (self.auto_btn, self.missing_btn):
            w.setEnabled(has)
        self.detail.setVisible(has)
        while self.issues_lay.count():
            w = self.issues_lay.takeAt(0).widget()
            if w:
                w.deleteLater()
        if not has:
            self.ring.set_score(0, p["border"], p["border"], p["muted"])
            self.title.setText(tr("overview_no_data"))
            self.sub.setText(tr("need_data"))
            self.table.setRowCount(0)
            for v in self.stats.values():
                v.setText("–")
            return
        score, issues = A.quality(df)
        color = p["ok"] if score >= 85 else p["warn"] if score >= 60 else p["bad"]
        self.ring.set_score(score, color, p["border"], p["text"])
        self.title.setText(tr("quality_excellent") if score >= 90 else tr("quality_good") if score >= 70 else tr("quality_needs_work"))
        self.sub.setText(tr("quality_hint"))
        nums = [c for c in df.columns if A.is_num(df[c])]
        self.stats["rep_rows"].setText(f"{len(df):,}")
        self.stats["rep_cols"].setText(str(df.shape[1]))
        self.stats["rep_numeric"].setText(str(len(nums)))
        self.stats["rep_categorical"].setText(str(df.shape[1] - len(nums)))
        self.stats["rep_missing"].setText(f"{int(df.isna().sum().sum()):,}")
        self.stats["rep_duplicates"].setText(f"{int(df.duplicated().sum()):,}")
        self.auto_btn.setEnabled(bool(A.auto_clean_plan(df)))
        for it in issues:
            row = QWidget()
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 0, 0, 0)
            rl.addWidget(label(ICON[it["level"]]))
            rl.addWidget(label(tr(it["key"], **{**it["args"], "strategy": tr("strat_" + it["args"]["strategy"]) if "strategy" in it["args"] else ""}),
                               None, wrap=True), 1)
            if it["fix"]:
                b = QPushButton(tr("btn_fix"))
                b.setObjectName("fix")
                b.clicked.connect(lambda _c, fx=it["fix"]: self.win.apply_op(fx))
                rl.addWidget(b)
            self.issues_lay.addWidget(row)
        # column profile
        self.profile = A.profile(df)
        rows = []
        for q in self.profile:
            summary = ""
            if "mean" in q:
                summary = f"{tr('stat_mean')} {fmt_value(q['mean'])} · {tr('stat_std')} {fmt_value(q['std'])} · [{fmt_value(q['min'])} – {fmt_value(q['max'])}]"
            elif q.get("top"):
                summary = ", ".join(f"{k} ({v})" for k, v in q["top"][:3])
            elif "min" in q:
                summary = f"{fmt_value(q['min'])} → {fmt_value(q['max'])}"
            rows.append({tr("col_name"): q["name"], tr("col_kind"): tr("kind_" + q["kind"]), tr("col_type"): q["dtype"],
                         tr("col_missing"): f"{q['missing']} ({q['missing_pct']}%)", tr("col_unique"): q["unique"], tr("col_summary"): summary})
        fill_table(self.table, pd.DataFrame(rows))
        self.table.horizontalHeader().setStretchLastSection(True)
        if rows:
            self.table.selectRow(0)

    def show_detail(self):
        r = self.table.selectionModel().selectedRows()
        df = self.win.df
        if not r or df is None:
            return
        q = self.profile[r[0].row()]
        name = q["name"]
        lines = [f"<h3>{name}</h3>", f"<p>{tr('col_kind')}: <b>{tr('kind_' + q['kind'])}</b> · {q['dtype']}</p>",
                 f"<p>{tr('col_missing')}: <b>{q['missing']}</b> ({q['missing_pct']}%) · {tr('col_unique')}: <b>{q['unique']}</b></p>"]
        if "mean" in q:
            for k in ("mean", "median", "std", "min", "q1", "q3", "max", "skew"):
                lines.append(f"{tr('stat_' + k)}: <b>{fmt_value(q[k])}</b><br>")
            lines.append(f"<br>{tr('stat_zeros')}: <b>{q['zeros']}</b> · {tr('stat_outliers')}: <b>{q['outliers']}</b>")
        elif q.get("top"):
            lines.append("<br>".join(f"{k}: <b>{v}</b>" for k, v in q["top"]))
        self.detail_text.setHtml("".join(lines))
        kind = {"numeric": "histogram", "categorical": "bar", "boolean": "bar", "text": "bar", "datetime": "line"}[q["kind"]]
        params = {"x": name, "kde": True} if kind == "histogram" else {"x": name, "top": 10}
        if kind == "line":
            params = {"x": name}
            kind = "missing" if False else "bar"
            params = {"x": name, "top": 10}
        self.chart.draw_chart(kind, df, params, self.win.theme_name())

    def auto_clean(self):
        df = self.win.df
        plan = A.auto_clean_plan(df)
        if not plan:
            return self.win.toast(tr("nothing_to_clean"), "info")
        steps = "\n".join("• " + describe_op(op, tr) for op in plan)
        if self.win.confirm(tr("btn_auto_clean"), tr("auto_clean_confirm") + "\n\n" + steps):
            self.win.apply_ops(plan)
