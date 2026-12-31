"""Look of the desktop app: glass panels over a picture of smoke lines round an airfoil, dark or light with the
system. The browser version has the same colours in web/style.css."""
from __future__ import annotations

from pathlib import Path

from matplotlib import font_manager
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPainter, QPalette, QPixmap

ASSETS = Path(__file__).resolve().parent.parent / "assets"
SANS, SERIF = "Geist", "Instrument Serif"

DARK = dict(window="#05090d", base="#10171d", text="#ffffff", muted="#97a3ae", accent="#7fd0f7", on_accent="#00131d",
            glass="rgba(255, 255, 255, 15)", edge="rgba(255, 255, 255, 30)", soft="rgba(255, 255, 255, 16)",
            hover="rgba(255, 255, 255, 30)", warn="rgba(247, 164, 126, 40)")
LIGHT = dict(window="#ecf2f7", base="#f8fafc", text="#0c1620", muted="#526273", accent="#0b6fa4", on_accent="#ffffff",
             glass="rgba(255, 255, 255, 185)", edge="rgba(255, 255, 255, 230)", soft="rgba(12, 22, 32, 14)",
             hover="rgba(12, 22, 32, 26)", warn="rgba(255, 205, 100, 110)")

QSS = """
QWidget { font-family: "Geist"; }
QFrame#card { background: %(glass)s; border: 1px solid %(edge)s; border-radius: 16px; }
QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; border: none; }
FigureCanvasQTAgg, QSplitter::handle, QStatusBar { background: transparent; border: none; }
QStatusBar { color: %(muted)s; }
QLabel#brand { font-size: 14pt; padding: 0 18px; }
QLabel#headline { font-family: "Instrument Serif"; font-style: italic; font-size: 23pt; color: %(accent)s; }
QLabel#muted, QGroupBox QLabel { color: %(muted)s; }
QLabel#warnings { background: %(warn)s; border-radius: 10px; padding: 8px 10px; }

QGroupBox { border: none; margin-top: 24px; padding: 0; font-weight: 600; }
QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top left; padding: 2px 0 6px 0; }
QGroupBox QWidget { font-weight: 400; }

QAbstractSpinBox, QComboBox, QLineEdit { background: %(soft)s; border: 1px solid transparent; border-radius: 8px;
    padding: 4px 8px; min-height: 18px; selection-background-color: %(accent)s; selection-color: %(on_accent)s; }
QAbstractSpinBox QLineEdit { background: transparent; border: none; padding: 0 0 0 6px; min-height: 0; }
QAbstractSpinBox:hover, QComboBox:hover, QLineEdit:hover { background: %(hover)s; }
QAbstractSpinBox:focus, QComboBox:focus, QLineEdit:focus { border-color: %(accent)s; }
QAbstractSpinBox:disabled, QComboBox:disabled { color: %(muted)s; }
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button { border: none; width: 18px; background: transparent; }
QAbstractSpinBox::up-button:hover, QAbstractSpinBox::down-button:hover { background: %(hover)s; border-radius: 4px; }
QAbstractSpinBox::up-arrow { image: url("%(assets)s/chevron-up.svg"); width: 10px; height: 10px; }
QAbstractSpinBox::down-arrow, QComboBox::down-arrow { image: url("%(assets)s/chevron-down.svg"); width: 10px; height: 10px; }
QComboBox::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView, QMenu { background: %(base)s; border: 1px solid %(edge)s; padding: 4px;
    selection-background-color: %(hover)s; selection-color: %(text)s; outline: none; }
QMenu::item { padding: 6px 18px; border-radius: 6px; }
QMenu::item:selected { background: %(hover)s; }
QMenuBar { background: transparent; padding: 4px 10px 0 0; }
QMenuBar::item { padding: 7px 12px; border-radius: 14px; color: %(muted)s; background: transparent; }
QMenuBar::item:selected { background: %(hover)s; color: %(text)s; }

QPushButton { background: %(soft)s; border: 1px solid %(edge)s; border-radius: 14px; padding: 5px 16px; min-height: 16px; }
QPushButton:hover { background: %(hover)s; }
QPushButton:focus { border-color: %(accent)s; }
/* clear, but still the window's colour: Matplotlib picks black or white icons by it */
QToolBar { background: %(clear)s; border: none; }
QToolBar::separator { background: %(hover)s; width: 1px; margin: 6px; }
QToolButton { background: transparent; border: none; border-radius: 8px; padding: 5px; }
QToolButton:hover, QToolButton:checked { background: %(hover)s; }
QToolButton#display { background: %(soft)s; border: 1px solid %(edge)s; border-radius: 14px; padding: 5px 14px; }
QToolButton#display:hover { background: %(hover)s; }

QSlider::groove:horizontal { height: 4px; border-radius: 2px; background: %(hover)s; }
QSlider::handle:horizontal { width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; background: %(accent)s; }
QSlider::handle:horizontal:focus { border: 2px solid %(text)s; margin: -7px 0; border-radius: 9px; }

QTableView { background: transparent; border: none; }
QListView { background: %(soft)s; border: none; border-radius: 10px; padding: 4px; outline: none; }
QListView::item { padding: 4px 6px; border-radius: 6px; }
QListView::item:selected { background: %(accent)s; color: %(on_accent)s; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 0; }
QScrollBar::handle:vertical { background: %(hover)s; border-radius: 4px; min-height: 28px; }
QScrollBar:horizontal { background: transparent; height: 8px; margin: 0; }
QScrollBar::handle:horizontal { background: %(hover)s; border-radius: 4px; min-width: 28px; }
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page { background: none; width: 0; height: 0; }
QToolTip { background: %(base)s; color: %(text)s; border: 1px solid %(muted)s; padding: 6px; }
"""


def is_dark(palette) -> bool:
    return palette.color(QPalette.Window).lightness() < 128


def apply_theme(app):
    """Give the application the system's dark or light version of the look. Call once, before making any window."""
    c = DARK if is_dark(app.palette()) else LIGHT
    for path in ASSETS.glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(path))
        font_manager.fontManager.addfont(path)
    app.setStyle("Fusion")  # the native Windows and macOS styles draw their own frames over a style sheet
    pal = QPalette(QColor(c["window"]))
    for role, name in ((QPalette.Window, "window"), (QPalette.Base, "base"), (QPalette.AlternateBase, "base"),
                       (QPalette.Button, "base"), (QPalette.WindowText, "text"), (QPalette.Text, "text"),
                       (QPalette.ButtonText, "text"), (QPalette.PlaceholderText, "muted"), (QPalette.Highlight, "accent"),
                       (QPalette.HighlightedText, "on_accent"), (QPalette.Link, "accent"), (QPalette.Mid, "muted")):
        pal.setColor(role, QColor(c[name]))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        pal.setColor(QPalette.Disabled, role, QColor(c["muted"]))
    app.setPalette(pal)
    app.setFont(QFont(SANS, app.font().pointSize()))
    clear = "rgba(%d, %d, %d, 0)" % QColor(c["window"]).getRgb()[:3]
    app.setStyleSheet(QSS % {**c, "clear": clear, "assets": ASSETS.as_posix()})


class Backdrop:
    """The picture behind the panels, scaled once per window size."""

    def __init__(self, palette):
        self.dark = is_dark(palette)
        self._picture = QPixmap(str(ASSETS / f"backdrop-{'dark' if self.dark else 'light'}.jpg"))
        self._scaled = QPixmap()

    def paint(self, widget, bar: QRectF):
        """Fill widget with the picture and draw the top bar's glass pill at ``bar``."""
        ratio = widget.devicePixelRatioF()
        size = widget.size() * ratio
        if self._scaled.isNull() or self._size != size:
            self._size = size
            self._scaled = self._picture.scaled(size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            self._scaled.setDevicePixelRatio(ratio)
        p = QPainter(widget)
        p.setRenderHint(QPainter.Antialiasing)
        p.drawPixmap(0, 0, self._scaled)
        p.setPen(QColor(255, 255, 255, 30 if self.dark else 230))
        p.setBrush(QColor(255, 255, 255, 15 if self.dark else 185))
        p.drawRoundedRect(bar.adjusted(0.5, 0.5, -0.5, -0.5), bar.height() / 2, bar.height() / 2)
