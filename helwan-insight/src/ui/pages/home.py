from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QGridLayout, QHBoxLayout, QListWidget, QListWidgetItem, QPushButton, QScrollArea, QVBoxLayout, QWidget
import os

from ui.common import label, make_card
from utils.i18n import tr


class HomePage(QScrollArea):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setWidgetResizable(True)
        body = QWidget()
        self.setWidget(body)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 6, 0)
        lay.setSpacing(16)

        hero = make_card()
        hl = QVBoxLayout(hero)
        hl.setContentsMargins(28, 24, 28, 24)
        hl.addWidget(label("📊 Helwan Insight", "hero"))
        hl.addWidget(label(tr("home_tagline"), "muted", wrap=True))
        lay.addWidget(hero)

        drop = make_card("drop")
        dl = QVBoxLayout(drop)
        dl.setContentsMargins(24, 26, 24, 26)
        dl.setSpacing(10)
        icon = label("📥", "emoji")
        icon.setAlignment(Qt.AlignCenter)
        dl.addWidget(icon)
        t = label(tr("drop_title"), "h2")
        t.setAlignment(Qt.AlignCenter)
        dl.addWidget(t)
        s = label(tr("drop_sub"), "muted", wrap=True)
        s.setAlignment(Qt.AlignCenter)
        dl.addWidget(s)
        row = QHBoxLayout()
        row.addStretch()
        b = QPushButton("📂  " + tr("btn_open"))
        b.setObjectName("primary")
        b.clicked.connect(win.open_dialog)
        b1 = QPushButton("🎓  " + tr("sample_students"))
        b1.clicked.connect(lambda: win.load_sample("students"))
        b2 = QPushButton("🛒  " + tr("sample_sales"))
        b2.clicked.connect(lambda: win.load_sample("sales"))
        for w in (b, b1, b2):
            row.addWidget(w)
        row.addStretch()
        dl.addLayout(row)
        lay.addWidget(drop)

        feats = [("🩺", "feat_quality", "feat_quality_text"), ("🧹", "feat_clean", "feat_clean_text"),
                 ("📈", "feat_charts", "feat_charts_text"), ("🧮", "feat_stats", "feat_stats_text"),
                 ("📤", "feat_report", "feat_report_text"), ("↶", "feat_undo", "feat_undo_text")]
        grid = QGridLayout()
        grid.setSpacing(14)
        for i, (e, k, d) in enumerate(feats):
            c = make_card()
            cl = QVBoxLayout(c)
            cl.setContentsMargins(16, 14, 16, 14)
            cl.addWidget(label(e, "emoji"))
            cl.addWidget(label(tr(k), "h2"))
            cl.addWidget(label(tr(d), "muted", wrap=True))
            grid.addWidget(c, i // 3, i % 3)
        lay.addLayout(grid)

        self.recent_box = make_card()
        rl = QVBoxLayout(self.recent_box)
        rl.setContentsMargins(16, 14, 16, 14)
        rl.addWidget(label(tr("recent_files"), "h2"))
        self.recent = QListWidget()
        self.recent.setMaximumHeight(170)
        self.recent.itemActivated.connect(lambda it: win.open_file(it.data(Qt.UserRole)))
        rl.addWidget(self.recent)
        lay.addWidget(self.recent_box)
        lay.addStretch()

    def refresh(self):
        self.recent.clear()
        files = self.win.recent_files()
        for f in files:
            it = QListWidgetItem(f"📄  {os.path.basename(f)}    —    {os.path.dirname(f)}")
            it.setData(Qt.UserRole, f)
            self.recent.addItem(it)
        self.recent_box.setVisible(bool(files))
