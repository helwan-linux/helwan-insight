import html

import numpy as np
import pandas as pd
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
                             QLineEdit, QListWidget, QListWidgetItem, QPushButton, QTabWidget, QTextEdit, QVBoxLayout, QWidget)

from core import analysis as A
from core.data_handler import DataError, is_num
from ui.common import error_text, fill_table, fmt_value, label, make_table, df_to_text
from utils.i18n import tr

TESTS = ["ttest_ind", "ttest_paired", "anova", "mannwhitney", "kruskal", "chi2", "correlation", "normality"]
TRANSLATED_PREFIXES = ("dir_", "mag_", "method_")


def mix(c1, c2, t):
    c1, c2 = [int(c1[i:i + 2], 16) for i in (1, 3, 5)], [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(a + (b - a) * t) for a, b in zip(c1, c2))


class StatsPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.model = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(label(tr("nav_stats"), "h1"))
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_desc(), "📋  " + tr("tab_descriptive"))
        self.tabs.addTab(self._build_corr(), "🔗  " + tr("tab_correlation"))
        self.tabs.addTab(self._build_tests(), "🧪  " + tr("tab_tests"))
        self.tabs.addTab(self._build_reg(), "📐  " + tr("tab_regression"))
        self.tabs.addTab(self._build_group(), "🧩  " + tr("tab_groups"))
        lay.addWidget(self.tabs, 1)
        self.empty = label(tr("need_data"), "muted")
        self.empty.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.empty)

    # ------------------------------------------------------------------ helpers
    def _cols(self):
        df = self.win.df
        return [] if df is None else list(df.columns)

    def _nums(self):
        df = self.win.df
        return [] if df is None else [c for c in df.columns if is_num(df[c])]

    def _cats(self):
        df = self.win.df
        return [] if df is None else [c for c in df.columns if (not is_num(df[c]) and not pd.api.types.is_datetime64_any_dtype(df[c]))
                                      or A.column_kind(df[c]) in ("categorical", "boolean")]

    @staticmethod
    def _fill_combo(combo, cols):
        cur = combo.currentData()
        combo.clear()
        for c in cols:
            combo.addItem(c, c)
        combo.setCurrentIndex(max(0, combo.findData(cur)))

    @staticmethod
    def _fill_list(lst, cols, selected=None):
        lst.clear()
        for c in cols:
            it = QListWidgetItem(c)
            it.setData(Qt.UserRole, c)
            lst.addItem(it)
            if selected is not None and c in selected:
                it.setSelected(True)

    @staticmethod
    def _selected(lst):
        return [i.data(Qt.UserRole) for i in lst.selectedItems()]

    def _guard(self):
        if self.win.df is None:
            self.win.toast(tr("need_data"), "info")
            return False
        return True

    def refresh(self):
        has = self.win.df is not None
        self.empty.setVisible(not has)
        cols, nums, cats = self._cols(), self._nums(), self._cats()
        self._fill_list(self.d_list, cols, nums[:6])
        self._fill_combo(self.freq_combo, cols)
        self._fill_list(self.c_list, nums, nums[:8])
        self._fill_combo(self.r_y, nums)
        self._fill_list(self.r_x, nums)
        self._fill_combo(self.g_by, cats or cols)
        self._fill_combo(self.g_val, nums)
        self._update_test_form()

    def _copy(self, text):
        QApplication.clipboard().setText(text)
        self.win.toast(tr("copied"), "info")

    # ------------------------------------------------------------------ descriptive
    def _build_desc(self):
        w = QWidget()
        h = QHBoxLayout(w)
        left = QVBoxLayout()
        left.addWidget(label(tr("f_columns"), "h2"))
        self.d_list = QListWidget()
        self.d_list.setSelectionMode(QAbstractItemView.MultiSelection)
        self.d_list.setMaximumWidth(250)
        left.addWidget(self.d_list, 1)
        b1 = QPushButton(tr("btn_select_numeric"))
        b1.clicked.connect(lambda: self._fill_list(self.d_list, self._cols(), self._nums()))
        b2 = QPushButton(tr("btn_select_all"))
        b2.clicked.connect(lambda: self._fill_list(self.d_list, self._cols(), self._cols()))
        run = QPushButton("▶  " + tr("btn_run"))
        run.setObjectName("primary")
        run.clicked.connect(self.run_desc)
        for b in (b1, b2, run):
            left.addWidget(b)
        h.addLayout(left)
        right = QVBoxLayout()
        self.d_table = make_table()
        right.addWidget(self.d_table, 3)
        cp = QPushButton("📋  " + tr("btn_copy_table"))
        cp.clicked.connect(lambda: self._copy(self._desc_text) if getattr(self, "_desc_text", "") else None)
        right.addWidget(cp, 0, Qt.AlignRight)
        box = QGroupBox(tr("grp_frequency"))
        bl = QVBoxLayout(box)
        self.freq_combo = QComboBox()
        self.freq_combo.currentIndexChanged.connect(self.run_freq)
        bl.addWidget(self.freq_combo)
        self.f_table = make_table()
        self.f_table.setMaximumHeight(220)
        bl.addWidget(self.f_table)
        right.addWidget(box, 2)
        h.addLayout(right, 1)
        return w

    def run_desc(self):
        if not self._guard():
            return
        cols = self._selected(self.d_list)
        if not cols:
            return self.win.toast(tr("err_no_columns"), "info")
        try:
            d = A.descriptive(self.win.df, cols)
        except DataError as e:
            return self.win.error(e)
        d.index = [tr("stat_" + i) for i in d.index]
        d = d.astype(object)
        fill_table(self.d_table, d, index_name=tr("col_statistic"))
        self._desc_text = df_to_text(d.reset_index().rename(columns={"index": tr("col_statistic")}))
        self.run_freq()

    def run_freq(self, *_):
        df, col = self.win.df, self.freq_combo.currentData()
        if df is None or not col:
            return
        t = A.value_counts_table(df, col)
        t.columns = [tr("col_value"), tr("col_count"), tr("col_percent")]
        fill_table(self.f_table, t)

    # ------------------------------------------------------------------ correlation
    def _build_corr(self):
        w = QWidget()
        h = QHBoxLayout(w)
        left = QVBoxLayout()
        left.addWidget(label(tr("f_columns"), "h2"))
        self.c_list = QListWidget()
        self.c_list.setSelectionMode(QAbstractItemView.MultiSelection)
        self.c_list.setMaximumWidth(250)
        left.addWidget(self.c_list, 1)
        self.c_method = QComboBox()
        for m in ("pearson", "spearman", "kendall"):
            self.c_method.addItem(tr("method_" + m), m)
        left.addWidget(self.c_method)
        run = QPushButton("▶  " + tr("btn_run"))
        run.setObjectName("primary")
        run.clicked.connect(self.run_corr)
        heat = QPushButton("🔥  " + tr("btn_show_heatmap"))
        heat.clicked.connect(self.show_heatmap)
        left.addWidget(run)
        left.addWidget(heat)
        h.addLayout(left)
        right = QVBoxLayout()
        self.c_table = make_table()
        right.addWidget(self.c_table, 3)
        right.addWidget(label(tr("grp_strong_pairs"), "h2"))
        self.c_pairs = QTextEdit()
        self.c_pairs.setReadOnly(True)
        self.c_pairs.setMaximumHeight(170)
        right.addWidget(self.c_pairs, 1)
        h.addLayout(right, 1)
        return w

    def run_corr(self):
        if not self._guard():
            return
        cols = self._selected(self.c_list) or self._nums()
        try:
            corr = A.correlation(self.win.df, cols, self.c_method.currentData())
        except DataError as e:
            return self.win.error(e)
        p = self.win.pal()
        base = p["card"]

        def color(i, j, v):
            if j == 0 or not isinstance(v, (float, np.floating)) or np.isnan(v):
                return None
            t = min(1.0, abs(v))
            bg = mix(base, "#4f46e5" if v > 0 else "#ef4444", t * 0.85)
            return bg, ("#ffffff" if t > 0.55 else p["text"])
        fill_table(self.c_table, corr.round(3), index_name=tr("col_variable"), color_fn=color)
        pairs = A.strong_pairs(corr, 0.5)
        if not pairs:
            self.c_pairs.setHtml(f"<p>{html.escape(tr('no_strong_pairs'))}</p>")
        else:
            rows = "".join(f"<li><b>{html.escape(a)}</b> ↔ <b>{html.escape(b)}</b> : <b>{r:+.3f}</b> "
                           f"({tr('mag_' + ('large' if abs(r) >= .7 else 'medium'))}, {tr('dir_positive' if r > 0 else 'dir_negative')})</li>"
                           for a, b, r in pairs)
            self.c_pairs.setHtml(f"<ul>{rows}</ul>")

    def show_heatmap(self):
        if self._guard():
            self.win.show_chart("heatmap")

    # ------------------------------------------------------------------ tests
    def _build_tests(self):
        w = QWidget()
        h = QHBoxLayout(w)
        left = QVBoxLayout()
        panel = QWidget()
        panel.setMaximumWidth(320)
        pl = QVBoxLayout(panel)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.addWidget(label(tr("f_test"), "h2"))
        self.t_kind = QComboBox()
        for k in TESTS:
            self.t_kind.addItem(tr("test_" + k), k)
        self.t_kind.currentIndexChanged.connect(self._update_test_form)
        pl.addWidget(self.t_kind)
        self.t_hint = label("", "muted", wrap=True)
        pl.addWidget(self.t_hint)
        self.t_form = QFormLayout()
        self.t_mode = QComboBox()
        self.t_mode.addItem(tr("mode_columns"), "columns")
        self.t_mode.addItem(tr("mode_groups"), "groups")
        self.t_a, self.t_b, self.t_val, self.t_grp = QComboBox(), QComboBox(), QComboBox(), QComboBox()
        self.t_method = QComboBox()
        for m in ("pearson", "spearman", "kendall"):
            self.t_method.addItem(tr("method_" + m), m)
        self.t_alpha = QComboBox()
        for a in (0.01, 0.05, 0.10):
            self.t_alpha.addItem(f"α = {a:.2f}", a)
        self.t_alpha.setCurrentIndex(1)
        self.t_rows = {}
        for key, tk, wd in (("mode", "f_mode", self.t_mode), ("a", "f_col_a", self.t_a), ("b", "f_col_b", self.t_b),
                            ("val", "f_value_col", self.t_val), ("grp", "f_group_col", self.t_grp),
                            ("method", "f_method", self.t_method), ("alpha", "f_alpha", self.t_alpha)):
            lab = label(tr(tk))
            self.t_rows[key] = (lab, wd)
            self.t_form.addRow(lab, wd)
        self.t_mode.currentIndexChanged.connect(self._update_test_form)
        pl.addLayout(self.t_form)
        run = QPushButton("▶  " + tr("btn_run_test"))
        run.setObjectName("primary")
        run.clicked.connect(self.run_test)
        pl.addWidget(run)
        pl.addStretch()
        left.addWidget(panel)
        h.addLayout(left)
        right = QVBoxLayout()
        self.t_out = QTextEdit()
        self.t_out.setReadOnly(True)
        right.addWidget(self.t_out, 1)
        cp = QPushButton("📋  " + tr("btn_copy_result"))
        cp.clicked.connect(lambda: self._copy(self.t_out.toPlainText()))
        right.addWidget(cp, 0, Qt.AlignRight)
        h.addLayout(right, 1)
        return w

    def _update_test_form(self, *_):
        kind = self.t_kind.currentData()
        nums, cats = self._nums(), self._cats()
        two_sample = kind in ("ttest_ind", "mannwhitney")
        groups_mode = two_sample and self.t_mode.currentData() == "groups"
        use = {"ttest_ind": {"mode", "alpha"}, "mannwhitney": {"mode", "alpha"}, "ttest_paired": {"a", "b", "alpha"},
               "anova": {"val", "grp", "alpha"}, "kruskal": {"val", "grp", "alpha"}, "chi2": {"a", "b", "alpha"},
               "correlation": {"a", "b", "method", "alpha"}, "normality": {"a", "alpha"}}[kind]
        use = set(use)
        if two_sample:
            use |= {"val", "grp"} if groups_mode else {"a", "b"}
        a_cols = cats if kind == "chi2" else nums
        self._fill_combo(self.t_a, a_cols)
        self._fill_combo(self.t_b, a_cols)
        if self.t_b.count() > 1 and self.t_b.currentData() == self.t_a.currentData():
            self.t_b.setCurrentIndex(1)
        self._fill_combo(self.t_val, nums)
        self._fill_combo(self.t_grp, cats)
        for key, (lab, wd) in self.t_rows.items():
            lab.setVisible(key in use)
            wd.setVisible(key in use)
        self.t_hint.setText(tr("hint_test_" + kind))

    def run_test(self):
        if not self._guard():
            return
        kind = self.t_kind.currentData()
        p = {"alpha": self.t_alpha.currentData(), "mode": self.t_mode.currentData(), "a": self.t_a.currentData(),
             "b": self.t_b.currentData(), "value": self.t_val.currentData(), "group": self.t_grp.currentData(),
             "method": self.t_method.currentData()}
        try:
            res = A.run_test(self.win.df, kind, **p)
        except DataError as e:
            self.t_out.setHtml(f"<p style='color:{self.win.pal()['bad']}'>⚠ {html.escape(error_text(e))}</p>")
            return
        except Exception as e:  # scipy edge cases (constant data, ...)
            self.t_out.setHtml(f"<p style='color:{self.win.pal()['bad']}'>⚠ {html.escape(str(e))}</p>")
            return
        self.t_out.setHtml(self.result_html(res))

    # ---- html rendering of a test result
    def _html_table(self, df):
        p = self.win.pal()
        head = "".join(f"<th align='left' style='padding:4px 10px;color:{p['muted']}'>{html.escape(str(c))}</th>" for c in df.columns)
        body = "".join("<tr>" + "".join(f"<td style='padding:3px 10px'>{html.escape(fmt_value(v))}</td>" for v in row) + "</tr>"
                       for row in df.itertuples(index=False))
        return f"<table cellspacing='0'><tr>{head}</tr>{body}</table>"

    def result_html(self, res):
        p = self.win.pal()
        sig = res["significant"]
        if res["test"] == "normality":
            badge = (tr("badge_not_normal"), p["warn"]) if sig else (tr("badge_normal"), p["ok"])
        else:
            badge = (tr("badge_significant"), p["ok"]) if sig else (tr("badge_not_significant"), p["muted"])
        out = [f"<h2>{html.escape(tr('test_' + res['test']))}</h2>",
               f"<p><span style='background:{badge[1]};color:white;padding:3px 10px;border-radius:8px'><b>{badge[0]}</b></span> "
               f"&nbsp; p = <b>{res['p']:.4g}</b> &nbsp; (α = {res['alpha']})</p>", "<table cellspacing='0'>"]
        for k, v in res["stats"]:
            out.append(f"<tr><td style='padding:3px 14px 3px 0;color:{p['muted']}'>{html.escape(tr(k))}</td><td><b>{html.escape(fmt_value(v))}</b></td></tr>")
        if res["effect"]:
            e = res["effect"]
            out.append(f"<tr><td style='padding:3px 14px 3px 0;color:{p['muted']}'>{html.escape(tr(e['name']))}</td>"
                       f"<td><b>{e['value']:.3f}</b> &nbsp;({html.escape(tr(e['magnitude']))})</td></tr>")
        out.append("</table>")
        for tk, tbl in res["tables"]:
            out.append(f"<h4>{html.escape(tr(tk))}</h4>" + self._html_table(tbl))
        key, args = res["interp"]
        args = {k: (tr(v) if isinstance(v, str) and v.startswith(TRANSLATED_PREFIXES) else v) for k, v in args.items()}
        out.append(f"<h4>💡 {html.escape(tr('interpretation'))}</h4><p>{html.escape(tr(key, **args))}</p>")
        for w in res["warnings"]:
            out.append(f"<p style='color:{p['warn']}'>⚠ {html.escape(tr(w))}</p>")
        return "".join(out)

    # ------------------------------------------------------------------ regression
    def _build_reg(self):
        w = QWidget()
        h = QHBoxLayout(w)
        left = QVBoxLayout()
        panel = QWidget()
        panel.setMaximumWidth(300)
        pl = QVBoxLayout(panel)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.addWidget(label(tr("f_dependent"), "h2"))
        self.r_y = QComboBox()
        pl.addWidget(self.r_y)
        pl.addWidget(label(tr("f_predictors"), "h2"))
        self.r_x = QListWidget()
        self.r_x.setSelectionMode(QAbstractItemView.MultiSelection)
        pl.addWidget(self.r_x, 1)
        run = QPushButton("▶  " + tr("btn_fit_model"))
        run.setObjectName("primary")
        run.clicked.connect(self.run_reg)
        self.r_chart = QPushButton("📈  " + tr("btn_show_fit"))
        self.r_chart.setEnabled(False)
        self.r_chart.clicked.connect(self.show_fit)
        pl.addWidget(run)
        pl.addWidget(self.r_chart)
        left.addWidget(panel)
        h.addLayout(left)
        right = QVBoxLayout()
        self.r_out = QTextEdit()
        self.r_out.setReadOnly(True)
        right.addWidget(self.r_out, 3)
        box = QGroupBox(tr("grp_predict"))
        self.r_pred_lay = QFormLayout(box)
        self.r_inputs = {}
        self.r_pred_btn = QPushButton(tr("btn_predict"))
        self.r_pred_btn.clicked.connect(self.predict)
        self.r_pred_out = label("", "h2")
        right.addWidget(box, 1)
        h.addLayout(right, 1)
        return w

    def run_reg(self):
        if not self._guard():
            return
        y, xs = self.r_y.currentData(), self._selected(self.r_x)
        try:
            m = A.regression(self.win.df, xs, y)
        except DataError as e:
            self.r_out.setHtml(f"<p style='color:{self.win.pal()['bad']}'>⚠ {html.escape(error_text(e))}</p>")
            return
        except Exception as e:
            self.r_out.setHtml(f"<p style='color:{self.win.pal()['bad']}'>⚠ {html.escape(str(e))}</p>")
            return
        self.model = m
        p = self.win.pal()
        coef = m["coef"].copy()
        coef.columns = [tr("col_term"), tr("col_coef"), tr("col_se"), tr("col_t"), tr("col_p")]
        coef[tr("col_term")] = [tr("term_intercept") if t == "(intercept)" else t for t in coef[tr("col_term")]]
        eq = f"{y} = {m['coef']['coef'].iloc[0]:.4g}" + "".join(
            f" {'+' if c >= 0 else '−'} {abs(c):.4g}·{x}" for x, c in zip(xs, m["coef"]["coef"].iloc[1:]))
        strength = "mag_large" if m["r2"] >= .5 else "mag_medium" if m["r2"] >= .25 else "mag_small"
        sig = tr("badge_significant") if m["p_f"] < 0.05 else tr("badge_not_significant")
        out = [f"<h2>{html.escape(tr('tab_regression'))}</h2><p><code>{html.escape(eq)}</code></p><table cellspacing='0'>"]
        for k, v in (("stat_r2", m["r2"]), ("stat_adj_r2", m["adj_r2"]), ("stat_f", m["f"]), ("stat_p_model", m["p_f"]),
                     ("stat_rmse", m["rmse"]), ("stat_n", m["n"])):
            out.append(f"<tr><td style='padding:3px 14px 3px 0;color:{p['muted']}'>{html.escape(tr(k))}</td><td><b>{fmt_value(v)}</b></td></tr>")
        out.append("</table><h4>" + html.escape(tr("col_coefficients")) + "</h4>" + self._html_table(coef))
        out.append(f"<h4>💡 {html.escape(tr('interpretation'))}</h4><p>{html.escape(tr('interp_reg', y=y, r2=f'{m['r2'] * 100:.1f}', sig=sig, strength=tr(strength)))}</p>")
        self.r_out.setHtml("".join(out))
        self.r_chart.setEnabled(len(xs) == 1)
        while self.r_pred_lay.rowCount():
            self.r_pred_lay.removeRow(0)
        self.r_inputs = {}
        df = self.win.df
        for x in xs:
            le = QLineEdit(fmt_value(float(df[x].mean())))
            self.r_inputs[x] = le
            self.r_pred_lay.addRow(x, le)
        self.r_pred_lay.addRow(self.r_pred_btn)
        self.r_pred_lay.addRow(self.r_pred_out)
        self.r_pred_out.setText("")

    def predict(self):
        if not self.model:
            return
        try:
            vals = {x: float(le.text().replace(",", "")) for x, le in self.r_inputs.items()}
        except ValueError:
            return self.win.toast(tr("err_fill_not_number", column=""), "err")
        self.r_pred_out.setText(f"{self.model['y']} ≈ {A.predict(self.model, vals):.4g}")

    def show_fit(self):
        if self.model and len(self.model["xs"]) == 1:
            self.win.show_chart("scatter", x=self.model["xs"][0], y=self.model["y"], reg=True)

    # ------------------------------------------------------------------ group summary
    def _build_group(self):
        w = QWidget()
        h = QHBoxLayout(w)
        panel = QWidget()
        panel.setMaximumWidth(290)
        pl = QVBoxLayout(panel)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.addWidget(label(tr("f_group_col"), "h2"))
        self.g_by = QComboBox()
        pl.addWidget(self.g_by)
        pl.addWidget(label(tr("f_value_col"), "h2"))
        self.g_val = QComboBox()
        pl.addWidget(self.g_val)
        self.g_funcs = {}
        for f in ("count", "mean", "median", "std", "min", "max", "sum"):
            cb = QCheckBox(tr("agg_" + f))
            cb.setChecked(f in ("count", "mean", "std"))
            self.g_funcs[f] = cb
            pl.addWidget(cb)
        run = QPushButton("▶  " + tr("btn_run"))
        run.setObjectName("primary")
        run.clicked.connect(self.run_group)
        ch = QPushButton("📈  " + tr("btn_show_chart"))
        ch.clicked.connect(self.group_chart)
        pl.addWidget(run)
        pl.addWidget(ch)
        pl.addStretch()
        h.addWidget(panel)
        right = QVBoxLayout()
        self.g_table = make_table()
        right.addWidget(self.g_table, 1)
        cp = QPushButton("📋  " + tr("btn_copy_table"))
        cp.clicked.connect(lambda: self._copy(getattr(self, "_group_text", "")))
        right.addWidget(cp, 0, Qt.AlignRight)
        h.addLayout(right, 1)
        return w

    def run_group(self):
        if not self._guard():
            return
        funcs = [f for f, cb in self.g_funcs.items() if cb.isChecked()]
        try:
            t = A.groupby_summary(self.win.df, self.g_by.currentData(), self.g_val.currentData(), funcs)
        except DataError as e:
            return self.win.error(e)
        t = t.rename(columns={f: tr("agg_" + f) for f in funcs})
        fill_table(self.g_table, t)
        self._group_text = df_to_text(t)

    def group_chart(self):
        if self._guard() and self.g_by.currentData() and self.g_val.currentData():
            self.win.show_chart("bar", x=self.g_by.currentData(), y=self.g_val.currentData(), agg="mean")
