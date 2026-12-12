#!/usr/bin/env python3
"""Helwan Insight — data analysis for students."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def main():
    args = sys.argv[1:]
    if "--version" in args:
        print("Helwan Insight 2.0.0")
        return 0
    from PyQt5.QtCore import Qt, QCoreApplication
    from PyQt5.QtWidgets import QApplication
    from PyQt5.QtGui import QIcon
    QCoreApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QCoreApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    app.setApplicationName("Helwan Insight")
    app.setOrganizationName("Helwan")
    app.setWindowIcon(QIcon(os.path.join(HERE, "logo", "helwan-insight_256.png")))
    # Match the installed .desktop file so Cinnamon can associate the window
    # with its launcher and show the correct taskbar icon.
    if hasattr(app, "setDesktopFileName"):
        app.setDesktopFileName("hel-insight")
    from ui.main_window import MainWindow
    files = [a for a in args if not a.startswith("-") and os.path.exists(a)]
    win = MainWindow(demo_file=files[0] if files else None)
    win.show()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
