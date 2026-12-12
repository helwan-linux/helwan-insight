"""Reusable widgets: labels/cards, pandas table model, chart widget, ring, generic form dialog."""
import numpy as np
import pandas as pd
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from PyQt5.QtCore import Qt, QAbstractTableModel, QModelIndex, QRectF, QTimer
from PyQt5.QtGui import QColor, QFont, QPainter, QPen
from PyQt5.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFormLayout, QFrame,
                             QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton,
                             QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from core import charts
from core.data_handler import DataError
from utils.i18n import tr, get_language, tr_lang


def label(text, name=None, wrap=False):
    l = QLabel(text)
    if name:
        l.setObjectName(name)
    l.setWordWrap(wrap)
    return l


def make_card(name="card"):
    f = QFrame()
    f.setObjectName(name)
    return f


def set_prop(widget, key, value):
    widget.setProperty(key, value)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def error_text(e):
    if isinstance(e, DataError):
        return tr(e.key, **e.args_)
    return str(e)


def fmt_value(v, digits=4):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return ""
    if isinstance(v, (float, np.floating)):
        if v == int(v) and abs(v) < 1e12:
            return f"{int(v):,}" if abs(v) >= 10000 else f"{v:g}"
        return f"{v:,.{digits}g}" if abs(v) >= 1e4 or abs(v) < 1e-3 else f"{v:.{digits}f}".rstrip("0").rstrip(".")
    if isinstance(v, (int, np.integer)) and not isinstance(v, bool):
        return f"{int(v):,}" if abs(int(v)) >= 10000 else str(int(v))
    if isinstance(v, pd.Timestamp):
        return v.strftime("%Y-%m-%d %H:%M") if (v.hour or v.minute) else v.strftime("%Y-%m-%d")
    return str(v)


# ----------------------------------------------------------------------------
# virtual table model: handles very large frames, highlights missing cells, view-only sort
# ----------------------------------------------------------------------------
class PandasModel(QAbstractTableModel):
    def __init__(self, df=None, colors=None):
        super().__init__()
        self.df = df if df is not None else pd.DataFrame()
        self.order = None
        self.colors = colors or {}

    def set_frame(self, df, order=None):
        self.beginResetModel()
        self.df, self.order = df if df is not None else pd.DataFrame(), order
        self.endResetModel()

    def set_colors(self, colors):
        self.colors = colors

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.df)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else self.df.shape[1]

    def _row(self, r):
        return int(self.order[r]) if self.order is not None else r

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        v = self.df.iat[self._row(index.row()), index.column()]
        missing = bool(pd.isna(v)) if not isinstance(v, (list, dict, np.ndarray)) else False
        if role == Qt.DisplayRole:
            return "" if missing else fmt_value(v)
        if role == Qt.BackgroundRole and missing:
            return QColor(self.colors.get("missing", "#fee2e2"))
        if role == Qt.TextAlignmentRole:
            return int(Qt.AlignVCenter | (Qt.AlignRight if isinstance(v, (int, float, np.number)) and not isinstance(v, bool) else Qt.AlignLeft))
        if role == Qt.ToolTipRole and missing:
            return tr("tip_missing")
        return None

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole:
            if orientation == Qt.Horizontal:
                return str(self.df.columns[section])
            return str(self._row(section) + 1)
        if role == Qt.ToolTipRole and orientation == Qt.Horizontal:
            return f"{self.df.columns[section]}  ·  {self.df.dtypes.iloc[section]}"
        return None


# ----------------------------------------------------------------------------
# chart widget
# ----------------------------------------------------------------------------
class ChartWidget(QWidget):
    def __init__(self, parent=None, size=(7, 4.6)):
        super().__init__(parent)
        self.figure = Figure(figsize=size)
        self.canvas = FigureCanvas(self.figure)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.canvas)
        self.theme = "light"
        self.last = None
        self.error = None

    def chart_tr(self):
        lang = get_language()
        if lang == "ar" and not charts.ARABIC_OK:
            lang = "en"  # matplotlib cannot join Arabic letters without arabic_reshaper + python-bidi
        return lambda key, **kw: tr_lang(lang, key, **kw)

    def draw_chart(self, kind, df, params, theme=None):
        """Returns None on success or an error string."""
        self.theme = theme or self.theme
        self.last = (kind, df, params)
        try:
            charts.make_chart(self.figure, kind, df, params, self.theme, self.chart_tr())
            self.error = None
        except DataError as e:
            self.figure.clear()
            self.figure.set_facecolor(charts.THEMES[self.theme]["bg"])
            self.error = error_text(e)
        except Exception as e:  # never crash the UI because of a plotting problem
            self.figure.clear()
            self.figure.set_facecolor(charts.THEMES[self.theme]["bg"])
            self.error = f"{type(e).__name__}: {e}"
        if self.error:
            self.figure.text(.5, .5, charts.shape(self.error), ha="center", va="center",
                             color=charts.THEMES[self.theme]["muted"], fontsize=11, wrap=True)
        self.canvas.draw_idle()
        return self.error

    def save(self, path, dpi=200):
        self.figure.savefig(path, dpi=dpi, facecolor=self.figure.get_facecolor(), bbox_inches="tight")

    def png_bytes(self):
        return charts.fig_to_png(self.figure, 150)


class ScoreRing(QWidget):
    def __init__(self):
        super().__init__()
        self.score = 0
        self.color, self.track, self.text_color = QColor("#16a34a"), QColor("#e3e7ee"), QColor("#1b2433")
        self.setMinimumSize(130, 130)
        self.setMaximumSize(130, 130)

    def set_score(self, score, color, track, text):
        self.score, self.color, self.track, self.text_color = score, QColor(color), QColor(track), QColor(text)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(12, 12, self.width() - 24, self.height() - 24)
        pen = QPen(self.track, 11)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        p.drawArc(rect, 0, 360 * 16)
        pen.setColor(self.color)
        p.setPen(pen)
        p.drawArc(rect, 90 * 16, int(-360 * 16 * self.score / 100))
        p.setPen(self.text_color)
        f = QFont(self.font())
        f.setPointSize(24)
        f.setBold(True)
        p.setFont(f)
        p.drawText(self.rect(), Qt.AlignCenter, str(self.score))


def fill_table(table, df, index_name=None, color_fn=None, translate_index=None):
    """Fill a QTableWidget from a DataFrame (small result tables)."""
    table.clear()
    if df is None or df.empty:
        table.setRowCount(0)
        table.setColumnCount(0)
        return
    d = df.reset_index() if index_name else df
    if index_name:
        d = d.rename(columns={d.columns[0]: index_name})
    table.setRowCount(len(d))
    table.setColumnCount(d.shape[1])
    table.setHorizontalHeaderLabels([str(c) for c in d.columns])
    for i in range(len(d)):
        for j in range(d.shape[1]):
            v = d.iat[i, j]
            text = fmt_value(v)
            if j == 0 and translate_index:
                text = translate_index(v)
            it = QTableWidgetItem(text)
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            if isinstance(v, (int, float, np.number)) and not isinstance(v, bool):
                it.setTextAlignment(int(Qt.AlignVCenter | Qt.AlignRight))
            if color_fn:
                c = color_fn(i, j, v)
                if c:
                    it.setBackground(QColor(c[0]))
                    it.setForeground(QColor(c[1]))
            table.setItem(i, j, it)
    h = table.horizontalHeader()
    h.setSectionResizeMode(QHeaderView.ResizeToContents)
    table.verticalHeader().setVisible(False)


def make_table(selection=QAbstractItemView.SingleSelection):
    t = QTableWidget()
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(selection)
    t.setAlternatingRowColors(True)
    t.setShowGrid(False)
    return t


def df_to_text(df, index_label=None):
    d = df.reset_index() if index_label else df
    lines = ["\t".join(str(c) for c in d.columns)]
    for row in d.itertuples(index=False):
        lines.append("\t".join(fmt_value(v) for v in row))
    return "\n".join(lines)


# ----------------------------------------------------------------------------
# generic form dialog driven by a field list
# ----------------------------------------------------------------------------
class FormDialog(QDialog):
    """fields: list of dict(key, label, kind: combo|multi|text|check|number, items=[(text,data)], default, placeholder,
    visible=callable(values)->bool, minimum, maximum, decimals)"""

    def __init__(self, parent, title, fields, help_text=None, ok_key="btn_apply"):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(480)
        self.fields, self.widgets, self.rows = fields, {}, {}
        lay = QVBoxLayout(self)
        lay.setSpacing(12)
        lay.addWidget(label(title, "h2"))
        if help_text:
            lay.addWidget(label(help_text, "muted", wrap=True))
        self.form = QFormLayout()
        self.form.setSpacing(10)
        for f in fields:
            w = self._make(f)
            self.widgets[f["key"]] = w
            lab = label(f.get("label", ""))
            self.rows[f["key"]] = (lab, w)
            self.form.addRow(lab, w) if f["kind"] != "check" else self.form.addRow("", w)
        lay.addLayout(self.form)
        self.err = label("", None, wrap=True)
        lay.addWidget(self.err)
        row = QHBoxLayout()
        row.addStretch()
        cancel = QPushButton(tr("btn_cancel"))
        cancel.clicked.connect(self.reject)
        self.ok = QPushButton(tr(ok_key))
        self.ok.setObjectName("primary")
        self.ok.clicked.connect(self.accept)
        row.addWidget(cancel)
        row.addWidget(self.ok)
        lay.addLayout(row)
        for f in fields:
            w = self.widgets[f["key"]]
            for sig in ("currentIndexChanged", "textChanged", "toggled", "itemSelectionChanged", "valueChanged"):
                if hasattr(w, sig):
                    getattr(w, sig).connect(self._refresh)
        self._refresh()

    def _make(self, f):
        k = f["kind"]
        if k == "combo":
            w = QComboBox()
            for text, data in f["items"]:
                w.addItem(text, data)
            if f.get("default") is not None:
                w.setCurrentIndex(max(0, w.findData(f["default"])))
        elif k == "multi":
            w = QListWidget()
            w.setSelectionMode(QAbstractItemView.MultiSelection)
            w.setMinimumHeight(130)
            for text, data in f["items"]:
                it = QListWidgetItem(text)
                it.setData(Qt.UserRole, data)
                w.addItem(it)
                if f.get("default") and data in f["default"]:
                    it.setSelected(True)
        elif k == "check":
            w = QCheckBox(f["label"])
            w.setChecked(bool(f.get("default")))
        elif k == "number":
            w = QDoubleSpinBox()
            w.setRange(f.get("minimum", 0), f.get("maximum", 1e9))
            w.setDecimals(f.get("decimals", 2))
            w.setValue(f.get("default", 0))
        else:
            w = QLineEdit(f.get("default") or "")
            w.setPlaceholderText(f.get("placeholder", ""))
        return w

    def value_of(self, key):
        w = self.widgets[key]
        if isinstance(w, QComboBox):
            return w.currentData()
        if isinstance(w, QListWidget):
            return [i.data(Qt.UserRole) for i in w.selectedItems()]
        if isinstance(w, QCheckBox):
            return w.isChecked()
        if isinstance(w, QDoubleSpinBox):
            return w.value()
        return w.text()

    def values(self):
        return {f["key"]: self.value_of(f["key"]) for f in self.fields}

    def _refresh(self, *_):
        vals = self.values()
        for f in self.fields:
            vis = f.get("visible")
            show = True if vis is None else bool(vis(vals))
            lab, w = self.rows[f["key"]]
            lab.setVisible(show and f["kind"] != "check")
            w.setVisible(show)
