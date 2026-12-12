"""Main window of Helwan Insight: sidebar navigation, menus, undo/redo, drag & drop, toasts."""
import os

from PyQt5.QtCore import Qt, QTimer, QSettings
from PyQt5.QtGui import QIcon, QKeySequence, QPixmap
from PyQt5.QtWidgets import (QAction, QApplication, QFileDialog, QHBoxLayout, QInputDialog, QLabel, QListWidget,
                             QListWidgetItem, QMainWindow, QMessageBox, QPushButton, QStackedWidget, QVBoxLayout,
                             QWidget, QFrame, QMenu)

from core.data_handler import DataHandler, DataError
from core.describe import describe_op
from core.samples import sample_dataset
from ui.common import label, set_prop, error_text
from ui.theme import LIGHT, DARK, build_qss
from ui.pages.home import HomePage
from ui.pages.data import DataPage
from ui.pages.overview import OverviewPage
from ui.pages.clean import CleanPage
from ui.pages.visualize import VisualizePage
from ui.pages.stats import StatsPage
from ui.pages.export import ExportPage
from ui.pages.settings import SettingsPage
from utils.i18n import tr, set_language, is_rtl, get_language

APP_VERSION = "2.0.0"
SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PAGES = [("🏠", "nav_home", HomePage), ("🗃️", "nav_data", DataPage), ("🩺", "nav_overview", OverviewPage),
         ("🧹", "nav_clean", CleanPage), ("📈", "nav_charts", VisualizePage), ("🧮", "nav_stats", StatsPage),
         ("📤", "nav_export", ExportPage), ("⚙️", "nav_settings", SettingsPage)]
PAGE_INDEX = {key: i for i, (_, key, _) in enumerate(PAGES)}
EXCEL = (".xlsx", ".xlsm", ".xls")


class MainWindow(QMainWindow):
    def __init__(self, demo_file=None):
        super().__init__()
        self.settings = QSettings("Helwan", "Insight")
        set_language(self.settings.value("lang", "en"))
        self.dh = None
        self.pages, self.dirty = {}, set()
        self.setAcceptDrops(True)
        icon = os.path.join(SRC_DIR, "logo", "helwan-insight.png")
        if os.path.exists(icon):
            self.setWindowIcon(QIcon(icon))
        self.resize(1320, 840)
        self.toast_timer = QTimer(self)
        self.toast_timer.setSingleShot(True)
        self.toast_timer.timeout.connect(lambda: self.toast_lbl.hide())
        self.build_ui()
        if demo_file:
            QTimer.singleShot(100, lambda: self.open_file(demo_file))

    # ------------------------------------------------------------------ state helpers
    @property
    def df(self):
        return self.dh.df if self.dh else None

    def theme_name(self):
        mode = self.settings.value("theme", "auto")
        if mode in ("light", "dark"):
            return mode
        return "dark" if QApplication.palette().window().color().lightness() < 128 else "light"

    def pal(self):
        return DARK if self.theme_name() == "dark" else LIGHT

    def has_data(self, toast=True):
        if self.dh is None or self.dh.df is None:
            if toast:
                self.toast(tr("need_data"), "info")
            return False
        return True

    # ------------------------------------------------------------------ build
    def build_ui(self):
        self.setWindowTitle("Helwan Insight — " + tr("app_subtitle"))
        self.setLayoutDirection(Qt.RightToLeft if is_rtl() else Qt.LeftToRight)
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)

        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(214)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(14, 18, 14, 14)
        brand = QHBoxLayout()
        brand.setSpacing(9)
        logo_label = QLabel()
        logo_path = os.path.join(SRC_DIR, "logo", "helwan-insight_256.png")
        if os.path.isfile(logo_path):
            logo_label.setPixmap(QPixmap(logo_path).scaled(36, 36, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        brand.addWidget(logo_label)
        brand.addWidget(label("Insight", "logo"))
        brand.addStretch()
        sl.addLayout(brand)
        sl.addSpacing(8)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setFocusPolicy(Qt.NoFocus)
        for icon, key, _ in PAGES:
            QListWidgetItem(f"{icon}   {tr(key)}", self.nav)
        sl.addWidget(self.nav, 1)
        ver = label(f"v{APP_VERSION}", "version")
        ver.setAlignment(Qt.AlignCenter)
        sl.addWidget(ver)
        h.addWidget(side)

        right = QVBoxLayout()
        right.setContentsMargins(22, 14, 22, 12)
        right.setSpacing(10)
        top = QHBoxLayout()
        self.chip = label(tr("chip_no_data"), "chip")
        top.addWidget(self.chip)
        top.addStretch()
        self.btn_open = QPushButton("📂  " + tr("btn_open"))
        self.btn_open.setObjectName("primary")
        self.btn_open.clicked.connect(self.open_dialog)
        self.btn_undo = QPushButton("↶  " + tr("btn_undo"))
        self.btn_redo = QPushButton("↷  " + tr("btn_redo"))
        self.btn_undo.clicked.connect(self.undo)
        self.btn_redo.clicked.connect(self.redo)
        self.btn_save = QPushButton("💾  " + tr("btn_save"))
        self.btn_save.clicked.connect(self.save_dialog)
        for b in (self.btn_open, self.btn_undo, self.btn_redo, self.btn_save):
            top.addWidget(b)
        right.addLayout(top)
        self.stack = QStackedWidget()
        self.pages = {}
        for _, key, cls in PAGES:
            page = cls(self)
            self.pages[key] = page
            self.stack.addWidget(page)
        right.addWidget(self.stack, 1)
        self.toast_lbl = label("", "toast", wrap=True)
        self.toast_lbl.hide()
        right.addWidget(self.toast_lbl)
        h.addLayout(right, 1)

        self.build_menu()
        self.statusBar().showMessage(tr("status_ready"))
        self.setStyleSheet(build_qss(self.pal()))
        self.nav.currentRowChanged.connect(self.on_nav)
        self.dirty = set(self.pages)
        self.nav.setCurrentRow(0)
        self.update_state()

    def build_menu(self):
        mb = self.menuBar()
        mb.clear()
        m = mb.addMenu(tr("menu_file"))
        self._act(m, tr("act_open"), self.open_dialog, "Ctrl+O")
        sm = m.addMenu(tr("act_samples"))
        self._act(sm, tr("sample_students"), lambda: self.load_sample("students"))
        self._act(sm, tr("sample_sales"), lambda: self.load_sample("sales"))
        self.recent_menu = m.addMenu(tr("act_recent"))
        self.refresh_recent_menu()
        m.addSeparator()
        self.act_save = self._act(m, tr("act_save"), self.save_dialog, "Ctrl+S")
        self._act(m, tr("act_export_report"), lambda: self.pages["nav_export"].export_report(), "Ctrl+Shift+R")
        m.addSeparator()
        self._act(m, tr("act_exit"), self.close, "Ctrl+Q")
        e = mb.addMenu(tr("menu_edit"))
        self.act_undo = self._act(e, tr("btn_undo"), self.undo, "Ctrl+Z")
        self.act_redo = self._act(e, tr("btn_redo"), self.redo, "Ctrl+Y")
        e.addSeparator()
        self.act_reset = self._act(e, tr("act_reset"), lambda: self.pages["nav_clean"].reset_all())
        v = mb.addMenu(tr("menu_view"))
        for i, (icon, key, _) in enumerate(PAGES):
            self._act(v, f"{icon} {tr(key)}", lambda _c=False, i=i: self.nav.setCurrentRow(i), f"Ctrl+{i + 1}")
        hm = mb.addMenu(tr("menu_help"))
        self._act(hm, tr("act_about"), self.about)

    def _act(self, menu, text, fn, shortcut=None):
        a = QAction(text, self)
        if shortcut:
            a.setShortcut(shortcut)
        a.triggered.connect(lambda _c=False: fn())
        menu.addAction(a)
        return a

    def refresh_recent_menu(self):
        self.recent_menu.clear()
        files = self.recent_files()
        if not files:
            a = self.recent_menu.addAction(tr("recent_none"))
            a.setEnabled(False)
        for f in files:
            self._act(self.recent_menu, os.path.basename(f), lambda p=f: self.open_file(p))

    # ------------------------------------------------------------------ navigation / refresh
    def on_nav(self, row):
        self.stack.setCurrentIndex(row)
        self.refresh_page(PAGES[row][1])

    def go(self, key):
        self.nav.setCurrentRow(PAGE_INDEX[key])

    def refresh_page(self, key):
        if key in self.dirty:
            self.dirty.discard(key)
            self.pages[key].refresh()

    def on_data_changed(self):
        self.dirty = set(self.pages)
        self.refresh_page(PAGES[self.nav.currentRow()][1] if self.nav.currentRow() >= 0 else "nav_home")
        self.update_state()

    def update_state(self):
        has = self.dh is not None and self.dh.df is not None
        if has:
            r, c = self.dh.df.shape
            name = self.dh.load_info.get("file", "")
            self.chip.setText(f"📄 {name}  ·  {r:,} × {c}")
            set_prop(self.chip, "kind", "accent")
            self.statusBar().showMessage(tr("status_shape", rows=r, cols=c))
        else:
            self.chip.setText(tr("chip_no_data"))
            set_prop(self.chip, "kind", "warn")
        for w, on in ((self.btn_save, has), (self.act_save, has), (self.act_reset, has),
                      (self.btn_undo, has and self.dh.can_undo), (self.act_undo, has and self.dh.can_undo),
                      (self.btn_redo, has and self.dh.can_redo), (self.act_redo, has and self.dh.can_redo)):
            w.setEnabled(bool(on))

    def toast(self, text, kind="ok"):
        set_prop(self.toast_lbl, "kind", kind)
        self.toast_lbl.setText(text)
        self.toast_lbl.show()
        self.toast_timer.start(6500 if kind == "err" else 3800)

    def confirm(self, title, text, danger=False):
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning if danger else QMessageBox.Question)
        box.setWindowTitle(title)
        box.setText(text)
        yes = box.addButton(tr("btn_yes"), QMessageBox.AcceptRole)
        box.addButton(tr("btn_cancel"), QMessageBox.RejectRole)
        box.setDefaultButton(box.buttons()[-1])
        box.exec_()
        return box.clickedButton() is yes

    def error(self, e):
        text = error_text(e)
        self.toast(text.split("\n")[0], "err")
        QMessageBox.warning(self, tr("err_title"), text)

    # ------------------------------------------------------------------ files
    def recent_files(self):
        v = self.settings.value("recent", [])
        if isinstance(v, str):
            v = [v] if v else []
        return [f for f in (v or []) if os.path.exists(f)][:8]

    def _remember(self, path):
        files = [path] + [f for f in self.recent_files() if f != path]
        self.settings.setValue("recent", files[:8])
        self.refresh_recent_menu()

    def open_dialog(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("dlg_open"), "", tr("filter_data"))
        if path:
            self.open_file(path)

    def open_file(self, path):
        sheet = None
        try:
            if path.lower().endswith(EXCEL):
                sheets = DataHandler.list_sheets(path)
                if len(sheets) > 1:
                    sheet, ok = QInputDialog.getItem(self, tr("dlg_sheet"), tr("dlg_sheet_text"), sheets, 0, False)
                    if not ok:
                        return
            dh = DataHandler(path)
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                dh.load_data(sheet=sheet)
            finally:
                QApplication.restoreOverrideCursor()
        except DataError as e:
            self.error(e)
            return
        self.dh = dh
        self._remember(path)
        info = dh.load_info
        msg = tr("loaded_ok", rows=info["rows"], cols=info["cols"])
        if info["converted"]:
            msg += "  " + tr("loaded_converted", n=len(info["converted"]))
        self.on_data_changed()
        self.go("nav_data")
        self.toast(msg, "ok")

    def load_sample(self, name):
        self.dh = DataHandler.from_frame(sample_dataset(name), f"{name}_sample")
        self.on_data_changed()
        self.go("nav_data")
        self.toast(tr("sample_loaded"), "ok")

    def save_dialog(self):
        if not self.has_data():
            return
        base = os.path.splitext(self.dh.load_info.get("file", "data"))[0]
        path, _ = QFileDialog.getSaveFileName(self, tr("dlg_save"), f"{base}_cleaned.csv", tr("filter_save"))
        if not path:
            return
        try:
            self.dh.save_data(path)
            self.toast(tr("saved_ok", path=path), "ok")
        except DataError as e:
            self.error(e)

    # ------------------------------------------------------------------ operations
    def op_summary(self, ops, results):
        affected = sum(r.get("affected", 0) for r in results)
        last = results[-1]
        desc = describe_op(ops[0], tr) if len(ops) == 1 else tr("batch_ops", n=len(ops))
        msg = tr("op_done", desc=desc, affected=affected, rb=last["rows_before"] if len(results) == 1 else results[0]["rows_before"],
                 ra=last["rows_after"])
        skipped = [c for r in results for c in r.get("skipped", [])]
        if skipped:
            msg += "  " + tr("op_skipped", columns=", ".join(skipped[:4]))
        return msg

    def apply_op(self, op):
        return self.apply_ops([op])

    def apply_ops(self, ops):
        if not self.has_data():
            return None
        try:
            results = self.dh.apply_batch(ops) if len(ops) > 1 else [self.dh.apply(ops[0])]
        except DataError as e:
            self.error(e)
            return None
        self.on_data_changed()
        self.toast(self.op_summary(ops, results), "ok")
        return results

    def undo(self):
        if self.dh and self.dh.undo() is not None:
            self.on_data_changed()
            self.toast(tr("undone"), "info")

    def redo(self):
        if self.dh and self.dh.redo() is not None:
            self.on_data_changed()
            self.toast(tr("redone"), "info")

    def show_chart(self, kind, **params):
        self.go("nav_charts")
        self.pages["nav_charts"].set_chart(kind, **params)

    # ------------------------------------------------------------------ settings
    def set_language_code(self, code):
        self.settings.setValue("lang", code)
        set_language(code)
        cur = self.nav.currentRow()
        self.build_ui()
        self.nav.setCurrentRow(PAGE_INDEX["nav_settings"] if cur < 0 else cur)

    def set_theme(self, mode):
        self.settings.setValue("theme", mode)
        self.setStyleSheet(build_qss(self.pal()))
        self.dirty = set(self.pages)
        self.refresh_page(PAGES[self.nav.currentRow()][1])

    def about(self):
        QMessageBox.about(self, tr("act_about"), tr("about_text", version=APP_VERSION))

    # ------------------------------------------------------------------ drag & drop
    def dragEnterEvent(self, ev):
        if ev.mimeData().hasUrls():
            ev.acceptProposedAction()

    def dropEvent(self, ev):
        for url in ev.mimeData().urls():
            path = url.toLocalFile()
            if path:
                self.open_file(path)
                break
