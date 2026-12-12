from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QImage, QPixmap
from PyQt5.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QPushButton,
                             QSpinBox, QVBoxLayout, QWidget)

from core import analysis as A
from core import charts
from ui.common import ChartWidget, label, make_card
from utils.i18n import tr, get_language

# which controls each chart uses
FIELDS = {
    "histogram": {"x", "hue", "bins", "kde"}, "box": {"x", "hue"}, "violin": {"x", "hue"},
    "bar": {"x", "y", "agg", "top"}, "pie": {"x"}, "scatter": {"x", "y", "hue", "reg"}, "line": {"x", "y"},
    "heatmap": {"method"}, "pairplot": set(), "qq": {"x"}, "missing": set(),
}
ICONS = {"histogram": "📊", "box": "📦", "violin": "🎻", "bar": "📶", "pie": "🥧", "scatter": "✴️", "line": "📈",
         "heatmap": "🔥", "pairplot": "🔲", "qq": "📐", "missing": "🕳️"}


class VisualizePage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self._loading = False
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.redraw)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(16)

        panel = make_card()
        panel.setFixedWidth(290)
        pl = QVBoxLayout(panel)
        pl.setContentsMargins(16, 14, 16, 14)
        pl.setSpacing(8)
        pl.addWidget(label(tr("nav_charts"), "h2"))
        self.kind = QComboBox()
        for k in charts.CHART_KINDS:
            self.kind.addItem(f"{ICONS[k]}  {tr('chart_' + k)}", k)
        pl.addWidget(self.kind)
        self.hint = label("", "muted", wrap=True)
        pl.addWidget(self.hint)

        self.form = QFormLayout()
        self.form.setSpacing(8)
        self.combos = {}
        for key in ("x", "y", "hue"):
            c = QComboBox()
            self.combos[key] = c
        self.rows = {}
        for key, tk in (("x", "f_var_x"), ("y", "f_var_y"), ("hue", "f_var_hue")):
            lab = label(tr(tk))
            self.rows[key] = (lab, self.combos[key])
            self.form.addRow(lab, self.combos[key])
        self.bins = QSpinBox()
        self.bins.setRange(3, 200)
        self.bins.setValue(20)
        self.top = QSpinBox()
        self.top.setRange(3, 50)
        self.top.setValue(10)
        self.agg = QComboBox()
        for a in ("mean", "median", "sum", "min", "max", "count"):
            self.agg.addItem(tr("agg_" + a), a)
        self.method = QComboBox()
        for m in ("pearson", "spearman", "kendall"):
            self.method.addItem(tr("method_" + m), m)
        self.kde = QCheckBox(tr("opt_kde"))
        self.reg = QCheckBox(tr("opt_reg"))
        self.reg.setChecked(True)
        for key, tk, w in (("bins", "f_bins", self.bins), ("top", "f_top", self.top), ("agg", "f_agg", self.agg),
                           ("method", "f_method", self.method)):
            lab = label(tr(tk))
            self.rows[key] = (lab, w)
            self.form.addRow(lab, w)
        for key, w in (("kde", self.kde), ("reg", self.reg)):
            self.rows[key] = (None, w)
            self.form.addRow("", w)
        pl.addLayout(self.form)
        smart = QPushButton("✨  " + tr("btn_smart_chart"))
        smart.clicked.connect(self.smart)
        pl.addWidget(smart)
        pl.addStretch()
        b1 = QPushButton("💾  " + tr("btn_save_image"))
        b1.clicked.connect(self.save_image)
        b2 = QPushButton("📋  " + tr("btn_copy_image"))
        b2.clicked.connect(self.copy_image)
        pl.addWidget(b1)
        pl.addWidget(b2)
        lay.addWidget(panel)

        right = QVBoxLayout()
        self.title = label(tr("chart_histogram"), "h1")
        right.addWidget(self.title)
        card = make_card()
        cl = QVBoxLayout(card)
        cl.setContentsMargins(10, 10, 10, 10)
        self.chart = ChartWidget()
        cl.addWidget(self.chart)
        right.addWidget(card, 1)
        self.note = label("", "muted", wrap=True)
        right.addWidget(self.note)
        lay.addLayout(right, 1)

        self.kind.currentIndexChanged.connect(self.on_kind)
        for c in self.combos.values():
            c.currentIndexChanged.connect(self.schedule)
        for w in (self.bins, self.top):
            w.valueChanged.connect(self.schedule)
        for w in (self.agg, self.method):
            w.currentIndexChanged.connect(self.schedule)
        for w in (self.kde, self.reg):
            w.toggled.connect(self.schedule)
        self.on_kind()

    # ------------------------------------------------------------------ state
    def refresh(self):
        df = self.win.df
        self._loading = True
        keep = {k: c.currentData() for k, c in self.combos.items()}
        for key, c in self.combos.items():
            c.clear()
            if key != "x":
                c.addItem("—", None)
            if df is not None:
                for col in df.columns:
                    c.addItem(col, col)
            idx = c.findData(keep.get(key))
            c.setCurrentIndex(idx if idx >= 0 else 0)
        if df is not None and self.combos["x"].currentData() is None and df.shape[1]:
            nums = [c for c in df.columns if A.is_num(df[c])]
            self.combos["x"].setCurrentIndex(self.combos["x"].findData((nums or list(df.columns))[0]))
        self._loading = False
        self.redraw()

    def on_kind(self):
        kind = self.kind.currentData()
        use = FIELDS[kind]
        for key, (lab, w) in self.rows.items():
            on = key in use
            if lab:
                lab.setVisible(on)
            w.setVisible(on)
        self.hint.setText(tr("hint_" + kind))
        self.title.setText(tr("chart_" + kind))
        self.schedule()

    def schedule(self, *_):
        if not self._loading:
            self.timer.start(120)

    def params(self):
        return {"x": self.combos["x"].currentData(), "y": self.combos["y"].currentData(), "hue": self.combos["hue"].currentData(),
                "bins": self.bins.value(), "top": self.top.value(), "agg": self.agg.currentData(),
                "method": self.method.currentData(), "kde": self.kde.isChecked(), "reg": self.reg.isChecked()}

    def redraw(self):
        df = self.win.df
        theme = self.win.theme_name()
        if df is None:
            self.chart.draw_chart("missing", None, {}, theme)  # shows the "no data" message
            self.note.setText("")
            return
        self.chart.draw_chart(self.kind.currentData(), df, self.params(), theme)
        english_only = get_language() == "ar" and not charts.ARABIC_OK
        self.note.setText(tr("note_chart_english") if english_only else "")

    def set_chart(self, kind, **params):
        self._loading = True
        i = self.kind.findData(kind)
        if i >= 0:
            self.kind.setCurrentIndex(i)
        for key in ("x", "y", "hue"):
            if key in params:
                self.combos[key].setCurrentIndex(max(0, self.combos[key].findData(params[key])))
        if "reg" in params:
            self.reg.setChecked(bool(params["reg"]))
        if "agg" in params:
            self.agg.setCurrentIndex(max(0, self.agg.findData(params["agg"])))
        self._loading = False
        self.on_kind()
        self.redraw()

    def smart(self):
        df = self.win.df
        if df is None:
            return self.win.toast(tr("need_data"), "info")
        x, y = self.combos["x"].currentData(), self.combos["y"].currentData()
        if x:
            kind = charts.suggest_chart(df, x, y)
            self.set_chart(kind, x=x, y=y)

    # ------------------------------------------------------------------ export
    def save_image(self):
        if self.win.df is None:
            return self.win.toast(tr("need_data"), "info")
        path, _ = QFileDialog.getSaveFileName(self, tr("btn_save_image"), "chart.png", tr("filter_image"))
        if path:
            try:
                self.chart.save(path)
                self.win.toast(tr("saved_ok", path=path), "ok")
            except Exception as e:
                self.win.toast(str(e), "err")

    def copy_image(self):
        if self.win.df is None:
            return self.win.toast(tr("need_data"), "info")
        img = QImage.fromData(self.chart.png_bytes())
        QApplication.clipboard().setPixmap(QPixmap.fromImage(img))
        self.win.toast(tr("copied"), "info")
