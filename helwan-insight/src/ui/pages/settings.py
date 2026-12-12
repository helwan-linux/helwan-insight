from PyQt5.QtWidgets import QComboBox, QFormLayout, QGroupBox, QLabel, QScrollArea, QVBoxLayout, QWidget

from core import charts
from ui.common import label
from utils.i18n import tr, LANGUAGES, get_language


class SettingsPage(QScrollArea):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setWidgetResizable(True)
        body = QWidget()
        self.setWidget(body)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 6, 0)
        lay.setSpacing(16)
        lay.addWidget(label(tr("nav_settings"), "h1"))
        look = QGroupBox(tr("grp_appearance"))
        form = QFormLayout(look)
        form.setSpacing(10)
        self.lang = QComboBox()
        for code, name in LANGUAGES.items():
            self.lang.addItem(name, code)
        self.lang.setCurrentIndex(max(0, self.lang.findData(get_language())))
        self.lang.activated.connect(lambda _i: win.set_language_code(self.lang.currentData()))
        form.addRow(tr("f_language"), self.lang)
        self.theme = QComboBox()
        for k in ("auto", "light", "dark"):
            self.theme.addItem(tr("theme_" + k), k)
        self.theme.setCurrentIndex(max(0, self.theme.findData(win.settings.value("theme", "auto"))))
        self.theme.activated.connect(lambda _i: win.set_theme(self.theme.currentData()))
        form.addRow(tr("f_theme"), self.theme)
        lay.addWidget(look)

        if get_language() == "ar" and not charts.ARABIC_OK:
            note = label("ℹ️ " + tr("note_arabic_charts"), "muted", wrap=True)
            lay.addWidget(note)

        about = QGroupBox(tr("grp_about"))
        al = QVBoxLayout(about)
        al.addWidget(label(tr("about_text", version="2.0.0").replace("\n", "<br>"), None, wrap=True))
        lay.addWidget(about)
        lay.addStretch()

    def refresh(self):
        pass
