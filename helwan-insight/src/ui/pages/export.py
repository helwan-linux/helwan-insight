import os
import webbrowser

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QFileDialog, QGridLayout, QPushButton, QScrollArea, QVBoxLayout, QWidget, QApplication

from core.data_handler import DataError
from core.report import build_report
from ui.common import label, make_card
from utils.i18n import tr, get_language


class ExportPage(QScrollArea):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setWidgetResizable(True)
        body = QWidget()
        self.setWidget(body)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 6, 0)
        lay.setSpacing(14)
        lay.addWidget(label(tr("nav_export"), "h1"))
        lay.addWidget(label(tr("export_help"), "muted", wrap=True))
        cards = [("📄", "exp_report", "exp_report_text", "btn_export_report", self.export_report, True),
                 ("💾", "exp_data", "exp_data_text", "btn_save", self.win.save_dialog, False),
                 ("🐍", "exp_script", "exp_script_text", "btn_export_script", self.export_script, False),
                 ("🗂️", "exp_profile", "exp_profile_text", "btn_export_profile", self.export_profile, False)]
        grid = QGridLayout()
        grid.setSpacing(14)
        for i, (emoji, tk, dk, bk, fn, primary) in enumerate(cards):
            c = make_card("toolcard")
            cl = QVBoxLayout(c)
            cl.setContentsMargins(18, 16, 18, 16)
            cl.addWidget(label(emoji, "emoji"))
            cl.addWidget(label(tr(tk), "h2"))
            cl.addWidget(label(tr(dk), "muted", wrap=True), 1)
            b = QPushButton(tr(bk))
            if primary:
                b.setObjectName("primary")
            b.clicked.connect(lambda _c=False, fn=fn: fn())
            cl.addWidget(b)
            grid.addWidget(c, i // 2, i % 2)
        lay.addLayout(grid)
        self.open_after = None
        lay.addStretch()

    def refresh(self):
        pass

    def _base(self):
        return os.path.splitext(self.win.dh.load_info.get("file", "data"))[0]

    def export_report(self):
        if not self.win.has_data():
            return
        path, _ = QFileDialog.getSaveFileName(self.win, tr("btn_export_report"), f"{self._base()}_report.html", tr("filter_html"))
        if not path:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            html = build_report(self.win.dh, get_language())
            with open(path, "w", encoding="utf-8") as f:
                f.write(html)
        except Exception as e:
            QApplication.restoreOverrideCursor()
            self.win.toast(str(e), "err")
            return
        QApplication.restoreOverrideCursor()
        self.win.toast(tr("saved_ok", path=path), "ok")
        try:
            webbrowser.open("file://" + os.path.abspath(path))
        except Exception:
            pass

    def export_script(self):
        if not self.win.has_data():
            return
        if not self.win.dh.log:
            return self.win.toast(tr("script_no_steps"), "info")
        path, _ = QFileDialog.getSaveFileName(self.win, tr("btn_export_script"), f"{self._base()}_cleaning.py", tr("filter_py"))
        if path:
            try:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(self.win.dh.to_python_script(self.win.dh.file_path))
                self.win.toast(tr("saved_ok", path=path), "ok")
            except OSError as e:
                self.win.toast(str(e), "err")

    def export_profile(self):
        if not self.win.has_data():
            return
        import pandas as pd
        from core import analysis as A
        path, _ = QFileDialog.getSaveFileName(self.win, tr("btn_export_profile"), f"{self._base()}_profile.csv", tr("filter_csv"))
        if path:
            try:
                rows = [{tr("col_name"): p["name"], tr("col_kind"): tr("kind_" + p["kind"]), tr("col_type"): p["dtype"],
                         tr("col_missing"): p["missing"], tr("col_unique"): p["unique"], tr("stat_mean"): p.get("mean"),
                         tr("stat_median"): p.get("median"), tr("stat_std"): p.get("std"), tr("stat_min"): p.get("min"),
                         tr("stat_max"): p.get("max")} for p in A.profile(self.win.df)]
                pd.DataFrame(rows).to_csv(path, index=False, encoding="utf-8-sig")
                self.win.toast(tr("saved_ok", path=path), "ok")
            except OSError as e:
                self.win.toast(str(e), "err")
