"""Colours and the application stylesheet (light / dark)."""
LIGHT = dict(bg="#f4f6fb", card="#ffffff", text="#1b2336", muted="#667085", border="#e2e6f0",
             accent="#4f46e5", accent_h="#4338ca", ok="#16a34a", bad="#dc2626", warn="#d97706", info="#0891b2",
             side="#111633", side_text="#c7cbe6", side_sel="#4f46e5", input="#ffffff", row_alt="#f8f9fd", sel="#e0e7ff",
             missing="#fee2e2")
DARK = dict(bg="#0d1020", card="#161b30", text="#e6e9f5", muted="#8b93b0", border="#272e4a",
            accent="#818cf8", accent_h="#6366f1", ok="#22c55e", bad="#f87171", warn="#fbbf24", info="#22d3ee",
            side="#080a17", side_text="#9aa3c7", side_sel="#4f46e5", input="#111529", row_alt="#12172b", sel="#312e81",
            missing="#4c1d24")


def build_qss(p):
    return f"""
    QWidget {{ font-size: 13px; color: {p['text']}; }}
    QMainWindow, QWidget#root, QWidget#content, QStackedWidget {{ background: {p['bg']}; }}
    QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
    QMenuBar {{ background: {p['card']}; border-bottom: 1px solid {p['border']}; }}
    QMenuBar::item {{ padding: 6px 12px; background: transparent; }}
    QMenuBar::item:selected {{ background: {p['sel']}; border-radius: 6px; }}
    QMenu {{ background: {p['card']}; border: 1px solid {p['border']}; padding: 4px; }}
    QMenu::item {{ padding: 7px 24px; border-radius: 6px; }}
    QMenu::item:selected {{ background: {p['sel']}; }}
    QMenu::item:disabled {{ color: {p['muted']}; }}
    QStatusBar {{ background: {p['card']}; border-top: 1px solid {p['border']}; color: {p['muted']}; }}
    QFrame#sidebar {{ background: {p['side']}; }}
    QLabel#logo {{ color: white; font-size: 19px; font-weight: 800; padding: 6px 4px; }}
    QLabel#version {{ color: {p['side_text']}; font-size: 11px; }}
    QListWidget#nav {{ background: transparent; border: none; outline: none; }}
    QListWidget#nav::item {{ color: {p['side_text']}; padding: 11px 14px; margin: 2px 0; border-radius: 9px; }}
    QListWidget#nav::item:hover {{ background: rgba(255,255,255,0.07); }}
    QListWidget#nav::item:selected {{ background: {p['side_sel']}; color: white; }}
    QLabel#chip {{ border-radius: 12px; padding: 5px 12px; font-weight: 600; background: {p['card']}; border: 1px solid {p['border']}; }}
    QLabel#chip[kind="ok"] {{ color: {p['ok']}; }} QLabel#chip[kind="warn"] {{ color: {p['warn']}; }}
    QLabel#chip[kind="accent"] {{ color: {p['accent']}; }}
    QFrame#card, QFrame#toolcard, QFrame#drop {{ background: {p['card']}; border: 1px solid {p['border']}; border-radius: 14px; }}
    QFrame#toolcard:hover {{ border-color: {p['accent']}; }}
    QFrame#drop {{ border: 2px dashed {p['accent']}; background: {p['card']}; }}
    QFrame#drop[over="true"] {{ background: {p['sel']}; }}
    QLabel {{ background: transparent; }}
    QLabel#h1 {{ font-size: 24px; font-weight: 800; }} QLabel#h2 {{ font-size: 15px; font-weight: 700; }}
    QLabel#big {{ font-size: 28px; font-weight: 800; }} QLabel#hero {{ font-size: 30px; font-weight: 800; }}
    QLabel#emoji {{ font-size: 28px; }} QLabel#muted {{ color: {p['muted']}; }}
    QLabel#badge {{ border-radius: 10px; padding: 3px 10px; font-weight: 700; color: white; }}
    QLabel#badge[kind="ok"] {{ background: {p['ok']}; }} QLabel#badge[kind="bad"] {{ background: {p['bad']}; }}
    QLabel#badge[kind="info"] {{ background: {p['info']}; }}
    QPushButton {{ background: {p['card']}; border: 1px solid {p['border']}; border-radius: 8px; padding: 8px 14px; font-weight: 600; }}
    QPushButton:hover {{ border-color: {p['accent']}; }}
    QPushButton:disabled {{ color: {p['muted']}; background: {p['bg']}; }}
    QPushButton#primary {{ background: {p['accent']}; color: white; border: none; }}
    QPushButton#primary:hover {{ background: {p['accent_h']}; }}
    QPushButton#primary:disabled {{ background: {p['border']}; color: {p['muted']}; }}
    QPushButton#danger {{ background: {p['bad']}; color: white; border: none; }}
    QPushButton#fix {{ background: {p['warn']}; color: #111; border: none; padding: 5px 12px; }}
    QPushButton#tool {{ padding: 7px 12px; }}
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{ background: {p['input']}; border: 1px solid {p['border']}; border-radius: 8px;
                   padding: 7px 9px; selection-background-color: {p['accent']}; }}
    QLineEdit:focus, QComboBox:focus {{ border-color: {p['accent']}; }}
    QTextEdit, QPlainTextEdit {{ background: {p['card']}; border: 1px solid {p['border']}; border-radius: 10px; padding: 8px; }}
    QComboBox QAbstractItemView {{ background: {p['card']}; selection-background-color: {p['sel']}; selection-color: {p['text']};
                   border: 1px solid {p['border']}; }}
    QListWidget {{ background: {p['card']}; border: 1px solid {p['border']}; border-radius: 10px; padding: 4px; }}
    QListWidget::item {{ padding: 6px 8px; border-radius: 6px; }}
    QListWidget::item:selected {{ background: {p['sel']}; color: {p['text']}; }}
    QTableView, QTableWidget {{ background: {p['card']}; alternate-background-color: {p['row_alt']}; border: 1px solid {p['border']};
                   border-radius: 12px; gridline-color: {p['border']}; selection-background-color: {p['sel']}; selection-color: {p['text']}; }}
    QTableView::item, QTableWidget::item {{ padding: 4px 6px; }}
    QHeaderView::section {{ background: {p['bg']}; color: {p['muted']}; border: none; border-bottom: 1px solid {p['border']};
                   border-right: 1px solid {p['border']}; padding: 8px 8px; font-weight: 700; }}
    QTableCornerButton::section {{ background: {p['bg']}; border: none; }}
    QGroupBox {{ background: {p['card']}; border: 1px solid {p['border']}; border-radius: 12px; margin-top: 14px;
                   padding: 16px 12px 10px 12px; font-weight: 700; }}
    QGroupBox::title {{ subcontrol-origin: margin; left: 14px; padding: 0 6px; color: {p['muted']}; }}
    QTabWidget::pane {{ border: 1px solid {p['border']}; border-radius: 12px; background: {p['card']}; top: -1px; }}
    QTabBar::tab {{ background: transparent; padding: 9px 18px; margin: 0 2px; border-radius: 8px; color: {p['muted']}; font-weight: 600; }}
    QTabBar::tab:selected {{ background: {p['sel']}; color: {p['text']}; }}
    QCheckBox {{ spacing: 8px; }}
    QProgressBar {{ border: none; background: {p['border']}; border-radius: 6px; height: 12px; text-align: center; }}
    QProgressBar::chunk {{ background: {p['accent']}; border-radius: 6px; }}
    QLabel#toast {{ border-radius: 10px; padding: 11px 16px; font-weight: 600; color: white; }}
    QLabel#toast[kind="ok"] {{ background: {p['ok']}; }} QLabel#toast[kind="err"] {{ background: {p['bad']}; }}
    QLabel#toast[kind="info"] {{ background: {p['accent']}; }}
    QDialog, QMessageBox, QInputDialog {{ background: {p['bg']}; }}
    QToolTip {{ background: {p['card']}; color: {p['text']}; border: 1px solid {p['border']}; padding: 4px; }}
    QScrollBar:vertical {{ background: transparent; width: 10px; }}
    QScrollBar::handle:vertical {{ background: {p['border']}; border-radius: 5px; min-height: 30px; }}
    QScrollBar:horizontal {{ background: transparent; height: 10px; }}
    QScrollBar::handle:horizontal {{ background: {p['border']}; border-radius: 5px; min-width: 30px; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
    """
