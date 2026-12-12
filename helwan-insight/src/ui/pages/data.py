import numpy as np
import pandas as pd
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import QAbstractItemView, QHBoxLayout, QHeaderView, QLineEdit, QMenu, QTableView, QVBoxLayout, QWidget

from ui.common import PandasModel, label
from utils.i18n import tr


class DataPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.sort_col, self.sort_asc = None, True
        self.query = ""
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(label(tr("nav_data"), "h1"))
        bar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("🔎  " + tr("ph_search_data"))
        self.search.setClearButtonEnabled(True)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.apply_filter)
        self.search.textChanged.connect(lambda: self.timer.start(300))
        bar.addWidget(self.search, 1)
        self.info = label("", "muted")
        bar.addWidget(self.info)
        lay.addLayout(bar)

        self.model = PandasModel()
        self.view = QTableView()
        self.view.setModel(self.model)
        self.view.setAlternatingRowColors(True)
        self.view.setSelectionBehavior(QAbstractItemView.SelectItems)
        self.view.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.view.setShowGrid(True)
        self.view.verticalHeader().setDefaultSectionSize(28)
        hh = self.view.horizontalHeader()
        hh.setSectionsClickable(True)
        hh.setSortIndicatorShown(True)
        hh.setDefaultSectionSize(120)
        hh.setMinimumSectionSize(60)
        hh.setContextMenuPolicy(Qt.CustomContextMenu)
        hh.customContextMenuRequested.connect(self.header_menu)
        hh.sectionClicked.connect(self.toggle_sort)
        lay.addWidget(self.view, 1)
        self.empty = label(tr("data_empty"), "muted", wrap=True)
        self.empty.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.empty)

    def refresh(self):
        df = self.win.df
        self.model.set_colors(self.win.pal())
        has = df is not None
        self.view.setVisible(has)
        self.empty.setVisible(not has)
        self.search.setEnabled(has)
        if not has:
            self.model.set_frame(None)
            self.info.setText("")
            return
        self.sort_col = self.sort_col if self.sort_col in df.columns else None
        self.apply_filter()

    def apply_filter(self):
        df = self.win.df
        if df is None:
            return
        q = self.search.text().strip()
        view = df
        if q:
            mask = np.zeros(len(df), dtype=bool)
            for c in df.columns:
                try:
                    mask |= df[c].astype("string").str.contains(q, case=False, regex=False, na=False).to_numpy(dtype=bool)
                except Exception:
                    continue
            view = df[mask]
        order = None
        if self.sort_col is not None and len(view):
            s = view[self.sort_col].reset_index(drop=True)
            order = s.sort_values(ascending=self.sort_asc, kind="stable", na_position="last").index.to_numpy()
        self.model.set_frame(view, order)
        miss = int(view.isna().sum().sum())
        self.info.setText(tr("data_info", shown=len(view), total=len(df), cols=df.shape[1], missing=miss))

    def toggle_sort(self, col):
        df = self.win.df
        if df is None:
            return
        name = df.columns[col]
        if self.sort_col == name:
            self.sort_asc = not self.sort_asc
        else:
            self.sort_col, self.sort_asc = name, True
        self.view.horizontalHeader().setSortIndicator(col, Qt.AscendingOrder if self.sort_asc else Qt.DescendingOrder)
        self.apply_filter()

    def header_menu(self, pos):
        df = self.win.df
        if df is None:
            return
        col = self.view.horizontalHeader().logicalIndexAt(pos)
        if col < 0:
            return
        name = df.columns[col]
        clean = self.win.pages["nav_clean"]
        m = QMenu(self)
        m.addAction("⬆  " + tr("sort_asc"), lambda: self._sort_to(col, True))
        m.addAction("⬇  " + tr("sort_desc"), lambda: self._sort_to(col, False))
        m.addSeparator()
        m.addAction("✏️  " + tr("act_rename"), lambda: clean.rename(name))
        m.addAction("🔁  " + tr("act_change_type"), lambda: clean.change_type(name))
        if df[name].isna().any():
            m.addAction("🩹  " + tr("act_fill_missing"), lambda: clean.fill_missing([name]))
        m.addAction("🗑  " + tr("act_drop_column"), lambda: clean.drop_columns([name]))
        m.addSeparator()
        m.addAction("📈  " + tr("act_chart_column"), lambda: self.win.show_chart("histogram", x=name))
        m.exec_(self.view.horizontalHeader().mapToGlobal(pos))

    def _sort_to(self, col, asc):
        self.sort_col, self.sort_asc = self.win.df.columns[col], asc
        self.apply_filter()
