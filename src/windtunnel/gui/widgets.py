"""Reusable Qt widgets: linked slider/spin boxes, flow-condition inputs, results tables."""
from __future__ import annotations

import html
import math
import re

from cycler import cycler
from PySide6.QtCore import QEvent, QMargins, QRectF, QSize, Qt, Signal, QTimer
from PySide6.QtGui import QPainter, QPalette, QPen
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QFrame, QGroupBox, QHBoxLayout, QHeaderView, QLabel,
    QSizePolicy, QSlider, QSpinBox, QSplitter, QStyle, QStyleOptionGroupBox, QStyledItemDelegate, QTableWidget,
    QTableWidgetItem, QToolButton, QToolTip, QVBoxLayout, QWidget, QScrollArea, QAbstractItemView,
)
import numpy as np
from matplotlib import rcParams
from matplotlib.artist import Artist
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.colors import to_rgb
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.text import Text

from ..graph_info import GRAPH_INFO
from ..physics.atmosphere import Freestream, isa
from .theme import SANS, is_dark
from .motion import SearchExpand, Skeleton, SweepButton, Toggle, keyboard_focus, tab_widget  # noqa: F401  (re-exports)


def blend(t):
    """Colour t of the way from the window background (0) to the window text (1), as #rrggbb."""
    p = QApplication.palette()
    bg, fg = p.color(QPalette.Window).getRgb()[:3], p.color(QPalette.WindowText).getRgb()[:3]
    return "#%02x%02x%02x" % tuple(round(b + (f - b) * t) for b, f in zip(bg, fg))


def match_graphs_to_palette():
    """Draw the graphs in the window's colours, so a dark theme does not get glaring white figures.
    Call once after the QApplication exists."""
    dark = is_dark(QApplication.palette())
    rcParams.update({
        # clear on screen, where the glass panel shows through (Canvas); solid in saved pictures
        "figure.facecolor": "none", "axes.facecolor": "none", "savefig.facecolor": blend(0), "legend.facecolor": blend(0.06),
        "font.family": [SANS, "DejaVu Sans"],  # DejaVu for Greek letters and symbols
        "axes.spines.top": False, "axes.spines.right": False,
        "text.color": blend(0.9), "axes.labelcolor": blend(0.9), "xtick.color": blend(0.7), "ytick.color": blend(0.7),
        "axes.edgecolor": blend(0.3), "grid.color": blend(0.25), "legend.edgecolor": "none",
        **{f"axes3d.{a}axis.panecolor": blend(0.06) for a in "xyz"},
        # one blue for single-series graphs; orange and green only where a graph compares series
        "axes.prop_cycle": cycler(color=["#7fd0f7", "#f7a47e", "#4ade80"] if dark else ["#0b6fa4", "#c2541f", "#1f8a4c"]),
    })


class ValueSlider(QWidget):
    """A slider and a spin box that edit the same floating-point value."""
    valueChanged = Signal(float)

    def __init__(self, minimum, maximum, value, step=0.1, decimals=1, suffix="", parent=None):
        super().__init__(parent)
        self._scale = 10 ** decimals
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(int(round(minimum * self._scale)), int(round(maximum * self._scale)))
        self.spin = QDoubleSpinBox()
        self.spin.setRange(minimum, maximum)
        self.spin.setDecimals(decimals)
        self.spin.setSingleStep(step)
        self.spin.setSuffix(suffix)
        self.spin.setKeyboardTracking(False)
        self.spin.setMinimumWidth(90)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.slider, 1)
        lay.addWidget(self.spin)
        self.slider.valueChanged.connect(self._from_slider)
        self.spin.valueChanged.connect(self._from_spin)
        self.setValue(value)

    def _from_slider(self, v):
        val = v / self._scale
        if abs(val - self.spin.value()) > 0.5 / self._scale:
            self.spin.blockSignals(True)
            self.spin.setValue(val)
            self.spin.blockSignals(False)
            self.valueChanged.emit(val)

    def _from_spin(self, val):
        self.slider.blockSignals(True)
        self.slider.setValue(int(round(val * self._scale)))
        self.slider.blockSignals(False)
        self.valueChanged.emit(val)

    def value(self) -> float:
        return float(self.spin.value())

    def setValue(self, val):
        self.spin.setValue(val)
        self.slider.blockSignals(True)
        self.slider.setValue(int(round(val * self._scale)))
        self.slider.blockSignals(False)


def spin(minimum, maximum, value, step=1.0, decimals=2, suffix="") -> QDoubleSpinBox:
    s = QDoubleSpinBox()
    s.setRange(minimum, maximum)
    s.setDecimals(decimals)
    s.setSingleStep(step)
    s.setValue(value)
    s.setSuffix(suffix)
    s.setKeyboardTracking(False)
    return s


def int_spin(minimum, maximum, value) -> QSpinBox:
    s = QSpinBox()
    s.setRange(minimum, maximum)
    s.setValue(value)
    s.setKeyboardTracking(False)
    return s


def combo(items, current=0) -> QComboBox:
    c = QComboBox()
    c.addItems(list(items))
    c.setCurrentIndex(current)
    return c


SPEED_UNITS = ("m/s", "km/h", "knots", "mph", "Mach")
_TO_MS = {"m/s": 1.0, "km/h": 1 / 3.6, "knots": 0.514444, "mph": 0.44704}


def speed_in(ms, unit):
    """(value, unit) for display; Mach has no fixed factor, so it shows in m/s."""
    unit = unit if unit in _TO_MS else "m/s"
    return ms / _TO_MS[unit], unit


class Collapsible(QGroupBox):
    """Group box that folds away to its title: click the title, or Tab to it and press Space."""

    def __init__(self, title, parent=None, folded=False):
        super().__init__(parent)
        self._name, self._folded_away, self._margins = title, [], None
        self._fold_on_show = folded  # callers fill the box after creating it, so fold it once it is complete
        self.setTitle("▾ " + title)
        self.setAccessibleName(title)
        self.setFocusPolicy(Qt.TabFocus)
        self.setMouseTracking(True)

    def is_folded(self):
        return self.title().startswith("▸")

    def set_folded(self, folded):
        if folded == self.is_folded():
            return
        self.setTitle(("▸ " if folded else "▾ ") + self._name)
        if folded:
            self._folded_away = [w for w in self.findChildren(QWidget, options=Qt.FindDirectChildrenOnly)
                                 if not w.isHidden()]
        for w in self._folded_away:
            w.setVisible(not folded)
        # folded, it is just its title: no frame and no empty padding where the rows were
        self.setFlat(folded)
        if self.layout() is not None:
            if folded:
                self._margins = self.layout().contentsMargins()
            self.layout().setContentsMargins(QMargins() if folded else self._margins)

    def showEvent(self, e):
        if self._fold_on_show:
            self._fold_on_show = False
            self.set_folded(True)
        super().showEvent(e)

    def _title_rect(self):
        opt = QStyleOptionGroupBox()
        self.initStyleOption(opt)
        return self.style().subControlRect(QStyle.CC_GroupBox, opt, QStyle.SC_GroupBoxLabel, self)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and e.position().y() <= self._title_rect().bottom() + 3:
            self.set_folded(not self.is_folded())
        else:
            super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if e.position().y() <= self._title_rect().bottom() + 3:
            self.setCursor(Qt.PointingHandCursor)
        else:
            self.unsetCursor()
        super().mouseMoveEvent(e)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            self.set_folded(not self.is_folded())
        else:
            super().keyPressEvent(e)

    def paintEvent(self, e):
        super().paintEvent(e)
        if keyboard_focus(self):
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QPen(self.palette().highlight().color(), 1.5))
            p.drawRoundedRect(QRectF(self._title_rect()).adjusted(-3, -1, 3, 1), 3, 3)


class FlowConditions(Collapsible):
    """Free-stream inputs: altitude, temperature offset, speed (any unit or Mach)."""
    changed = Signal()

    def __init__(self, title="Free stream", speed=50.0, altitude=0.0, allow_zero=False, parent=None):
        super().__init__(title, parent)
        form = QFormLayout(self)
        self.altitude = spin(-500, 80000, altitude, 500, 0, " m")
        self.dT = spin(-60, 60, 0.0, 1, 1, " K")
        self.unit = combo(SPEED_UNITS)
        self.speed = spin(0.0 if allow_zero else 0.1, 3000.0, speed, 1.0, 2)
        self._min_speed = 0.0 if allow_zero else 0.1
        row = QHBoxLayout()
        row.addWidget(self.speed, 1)
        row.addWidget(self.unit)
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.info.setObjectName("muted")
        form.addRow("Altitude", self.altitude)
        form.addRow("ISA temperature offset", self.dT)
        form.addRow("Speed", row)
        form.addRow(self.info)
        self._last_unit = "m/s"
        for w in (self.altitude, self.dT, self.speed):
            w.valueChanged.connect(self._emit)
        self.unit.currentTextChanged.connect(self._unit_changed)
        self._update_info()

    def _speed_ms(self, value=None, unit=None):
        value = self.speed.value() if value is None else value
        unit = unit or self.unit.currentText()
        if unit == "Mach":
            return value * self.atmosphere().speed_of_sound
        return value * _TO_MS[unit]

    def _unit_changed(self, unit):
        ms = self._speed_ms(self.speed.value(), self._last_unit)
        self._last_unit = unit
        self.speed.blockSignals(True)
        if unit == "Mach":
            self.speed.setDecimals(3)
            self.speed.setSingleStep(0.01)
            self.speed.setRange(self._min_speed / 340, 8.0)
            self.speed.setValue(ms / self.atmosphere().speed_of_sound)
        else:
            self.speed.setDecimals(2)
            self.speed.setSingleStep(1.0)
            self.speed.setRange(self._min_speed, 3000 / _TO_MS[unit])
            self.speed.setValue(ms / _TO_MS[unit])
        self.speed.blockSignals(False)
        self._emit()

    def atmosphere(self):
        return isa(self.altitude.value(), self.dT.value())

    def freestream(self) -> Freestream:
        return Freestream(self.atmosphere(), self._speed_ms())

    def set_speed(self, ms: float):
        self.unit.setCurrentText("m/s")
        self.speed.setValue(ms)

    def _emit(self, *_):
        self._update_info()
        self.changed.emit()

    def _update_info(self):
        fs = self.freestream()
        a = fs.atmosphere
        self.info.setText(
            f"V = {fs.speed:.1f} m/s ({fs.speed * 3.6:.0f} km/h), M = {fs.mach:.3f}<br>"
            f"T = {a.temperature:.1f} K ({a.temperature - 273.15:.1f} °C), p = {a.pressure / 1000:.2f} kPa<br>"
            f"ρ = {a.density:.4f} kg/m³, a = {a.speed_of_sound:.1f} m/s, "
            f"q = {fs.dynamic_pressure:.0f} Pa")


class _WrapDelegate(QStyledItemDelegate):
    """Measures cells a little narrower than they are: the Windows 11 style pads text when
    painting but not when measuring, so text that 'just fits' was elided instead of wrapped."""

    def sizeHint(self, option, index):
        option.rect.setWidth(option.rect.width() - 12)
        return super().sizeHint(option, index)


class ResultsTable(QTableWidget):
    """Two-column table of named results; header rows split it into sections that fold away on a click.
    ``open_sections``: names (or starts of names) of the sections that are open at first; None opens all."""
    rows_changed = Signal(object)

    def __init__(self, open_sections=None, parent=None):
        super().__init__(0, 2, parent)
        self._open_names, self._closed, self._query = open_sections, None, ""
        self._meta = []  # per row: (section number, "gap" | "head" | "row")
        self.cellClicked.connect(lambda row, _col: self._toggle(row))
        self.setHorizontalHeaderLabels(["Quantity", "Value"])  # for screen readers; the rows speak for themselves
        self.horizontalHeader().setVisible(False)
        self.setShowGrid(False)
        self.verticalHeader().setVisible(False)
        self.verticalHeader().setMinimumSectionSize(1)  # lets the section gap rows be short
        self.setItemDelegate(_WrapDelegate(self))
        self.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        # wrapped rows need new heights whenever a column's width changes
        self.horizontalHeader().sectionResized.connect(lambda *_: self._fit_rows())
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setSelectionMode(QAbstractItemView.NoSelection)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_rows(self, rows):
        """rows: list of (name, value_str) or (header_str,) tuples."""
        self.rows_changed.emit(rows)
        # a blank row before every header after the first separates the sections
        rows = [r for k, row in enumerate(rows) for r in ([()] if len(row) == 1 and k else []) + [row]]
        if self._closed is None:  # sections are remembered by number, as some titles carry live values
            heads = [row[0] for row in rows if len(row) == 1]
            self._closed = set() if self._open_names is None else {
                k for k, h in enumerate(heads) if not any(h.startswith(name) for name in self._open_names)}
        self.setRowCount(len(rows))
        gaps, self._meta, sec = [], [], -1
        for i, row in enumerate(rows):
            if not row:
                for col in (0, 1):
                    self.setItem(i, col, QTableWidgetItem(""))
                gaps.append(i)
                self._meta.append((sec + 1, "gap"))
            elif len(row) == 1:
                sec += 1
                item = QTableWidgetItem(("▸ " if sec in self._closed else "▾ ") + row[0])
                f = item.font()
                f.setBold(True)
                item.setFont(f)
                item.setToolTip("Click to show or hide these rows")
                self.setItem(i, 0, item)
                self.setItem(i, 1, QTableWidgetItem(""))
                self._meta.append((sec, "head"))
            else:
                name, value = QTableWidgetItem(row[0]), QTableWidgetItem(row[1])
                name.setForeground(self.palette().placeholderText())
                value.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.setItem(i, 0, name)
                self.setItem(i, 1, value)
                self._meta.append((sec, "row"))
        # cap the name column so long section titles wrap onto a second line
        self.setColumnWidth(0, min(self.sizeHintForColumn(0) + 12, self.fontMetrics().averageCharWidth() * 26))
        self._gaps = gaps
        self._fit_rows()
        self._apply()

    def _toggle(self, row):
        if row >= len(self._meta) or self._meta[row][1] != "head":
            return
        sec = self._meta[row][0]
        self._closed ^= {sec}
        item = self.item(row, 0)
        item.setText(("▸ " if sec in self._closed else "▾ ") + item.text()[2:])
        self._apply()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter) and self.currentRow() >= 0:
            self._toggle(self.currentRow())
        else:
            super().keyPressEvent(e)

    def filter(self, text):
        """Show only the rows whose name or value contains text (all of a section whose title does);
        empty text goes back to the open sections."""
        self._query = text.strip().lower()
        self._apply()

    def _apply(self):
        q = self._query

        def hit(i):
            return q in f"{self.item(i, 0).text()[2 if self._meta[i][1] == 'head' else 0:]} {self.item(i, 1).text()}".lower()

        heads = {s for i, (s, kind) in enumerate(self._meta) if q and kind == "head" and hit(i)}
        found = heads | {s for i, (s, kind) in enumerate(self._meta) if q and kind == "row" and hit(i)}
        for i, (s, kind) in enumerate(self._meta):
            if q:
                show = s in found and (kind != "row" or s in heads or hit(i))
            else:
                show = kind != "row" or s not in self._closed
            self.setRowHidden(i, not show)


    def _fit_rows(self):
        self.resizeRowsToContents()
        for i in getattr(self, "_gaps", []):
            self.setRowHeight(i, self.fontMetrics().height() // 2)


class ResultsPanel(QWidget):
    """Results table under a title and a search field, with warnings above it and a skeleton over it until the
    first results arrive. ``open_sections``: see ResultsTable. ``headline``: {label: row name} of the results
    shown large above the table."""

    def __init__(self, open_sections=None, headline=None, parent=None):
        super().__init__(parent)
        self.table = ResultsTable(open_sections)
        self.warn = WarningsLabel()
        self.search = SearchExpand("Find a result")
        self.search.textChanged.connect(self.table.filter)
        head = QHBoxLayout()
        head.addWidget(QLabel("<b>Results</b>"))
        head.addStretch(1)
        head.addWidget(self.search)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.headline = {}  # row name -> its large label
        big = QHBoxLayout()
        for label, row in (headline or {}).items():
            col = QVBoxLayout()
            col.setSpacing(0)
            self.headline[row] = value = QLabel("–")
            value.setObjectName("headline")
            caption = QLabel(label)
            caption.setObjectName("muted")
            col.addWidget(value)
            col.addWidget(caption)
            big.addLayout(col)
            big.addStretch(1)
        self.table.rows_changed.connect(self._fill_headline)
        lay.addLayout(head)
        lay.addLayout(big)
        lay.addWidget(self.warn)
        lay.addWidget(self.table, 1)
        self.skeleton = Skeleton(self.table)

    def _fill_headline(self, rows):
        for row in rows:
            if len(row) == 2 and row[0] in self.headline:
                num, _, unit = row[1].partition(" ")
                if re.fullmatch(r"-?\d{1,2}\.\d+", num):
                    num = f"{float(num):#.3g}"  # the table has every digit
                self.headline[row[0]].setText(f'{num}<span style="font-family: {SANS}; font-style: normal; font-size: 9pt">'
                                              f" {unit}</span>" if unit else num)


class WarningsLabel(QLabel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWordWrap(True)
        self.setTextFormat(Qt.RichText)
        self.setObjectName("warnings")
        self.hide()

    def set_warnings(self, items):
        if not items:
            self.hide()
            return
        self.setText("<br>".join(f"⚠ {w}" for w in items))
        self.show()


class ViewGizmo(Artist):
    """X/Y/Z triad in the figure's bottom-right corner that turns with a 3-D axes.
    Click an axis end to look along that axis, the centre dot to go back to the first view."""

    # axis end -> (elev, azim) that looks at the model from that side
    VIEWS = {("x", 1): (0, 0), ("x", -1): (0, 180), ("y", 1): (0, 90), ("y", -1): (0, -90),
             ("z", 1): (90, -90), ("z", -1): (-90, -90)}
    # view menu entries; flight is toward -x and z is up in every 3-D tab
    MENU = [("Default", None), ("Top (+Z)", ("z", 1)), ("Bottom (−Z)", ("z", -1)), ("Front (−X)", ("x", -1)),
            ("Back (+X)", ("x", 1)), ("Right (+Y)", ("y", 1)), ("Left (−Y)", ("y", -1))]
    COLORS = {"x": "#d03030", "y": "#2a9d3a", "z": "#1f6fd1"}

    def __init__(self, ax3d):
        super().__init__()
        self.ax3d = ax3d
        self.inset = ax3d.figure.add_axes((0.80, 0.01, 0.19, 0.19), zorder=10)
        self.inset.set_aspect("equal")
        self.inset.set_anchor("SE")
        self.inset.set_xlim(-1.45, 1.45)
        self.inset.set_ylim(-1.45, 1.45)
        self.inset.set_axis_off()
        self.inset.set_navigate(False)  # toolbar pan/zoom and wheel zoom leave it alone
        self.inset.add_artist(self)
        self.home = None
        self._targets = []  # (display x, display y, view) of every clickable spot, from the last draw

    def draw(self, renderer):
        ax = self.ax3d
        if self.home is None:
            self.home = (ax.elev, ax.azim)
        a, e, r = np.radians([ax.azim, ax.elev, ax.roll or 0])
        # screen right/up/toward-viewer vectors of matplotlib's view_init(elev, azim, roll)
        right = np.array([-np.sin(a), np.cos(a), 0])
        up = np.array([-np.sin(e) * np.cos(a), -np.sin(e) * np.sin(a), np.cos(e)])
        toward = np.array([np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e)])
        right, up = np.cos(r) * right - np.sin(r) * up, np.cos(r) * up + np.sin(r) * right
        ends = [(name, s, s * right[i], s * up[i], s * toward[i])
                for i, name in enumerate("xyz") for s in (1, -1)]
        to_px = self.inset.transData.transform
        self._targets = [(*to_px((0, 0)), self.home)]
        arts = [Line2D([0], [0], marker="o", ms=7, mfc="white", mec="0.35", zorder=0.5)]
        t = np.linspace(0, np.pi / 2, 24)[:, None]
        for i, j in ((0, 1), (1, 2), (2, 0)):  # quarter circles joining the X, Y and Z tips
            arc = np.cos(t) * np.eye(3)[i] + np.sin(t) * np.eye(3)[j]
            arts.append(Line2D(arc @ right, arc @ up, color="0.55", lw=1.2, alpha=0.7, zorder=-2))
        for name, s, x, y, depth in ends:
            c, alpha, z = self.COLORS[name], (1.0 if depth >= -0.05 else 0.55), depth
            if s > 0:
                arts.append(Line2D([0, x], [0, y], color=c, lw=2, alpha=alpha, zorder=z))
                arts.append(Text(1.22 * x, 1.22 * y, name.upper(), color=c, alpha=alpha, zorder=z,
                                 ha="center", va="center", fontsize=9))
                arts.append(Line2D([x], [y], marker="o", ms=5, color=c, alpha=alpha, zorder=z))
            else:
                arts.append(Line2D([x], [y], marker="o", ms=5, mfc="white", mec=c, alpha=alpha, zorder=z))
            self._targets.append((*to_px((1.1 * x if s > 0 else x, 1.1 * y if s > 0 else y)), self.VIEWS[name, s]))
        for art in sorted(arts, key=lambda art: art.get_zorder()):  # back ends first
            art.set_figure(self.figure)
            art.set_transform(self.inset.transData)
            art.draw(renderer)

    def click(self, px, py, radius=10):
        """Turn the 3-D axes to the view under (px, py); True if something was hit."""
        hits = [(math.hypot(x - px, y - py), view) for x, y, view in self._targets]
        d, view = min(hits, default=(radius, None), key=lambda h: h[0])
        if view is None or d >= radius:
            return False
        self.ax3d.view_init(elev=view[0], azim=view[1], roll=0)
        return True

    def show(self, key):
        """Turn the 3-D axes to a MENU entry's view (None = the first view)."""
        view = self.VIEWS[key] if key else (self.home or (self.ax3d.elev, self.ax3d.azim))
        self.ax3d.view_init(elev=view[0], azim=view[1], roll=0)

    DRAG_DEG_PER_PX = 0.5

    def drag(self, dx, dy):
        """Turn the 3-D axes by a mouse drag of (dx, dy) pixels over the gizmo, in the same directions as
        dragging on the plot itself."""
        deg_per_px = self.DRAG_DEG_PER_PX
        ax = self.ax3d
        ax.view_init(elev=ax.elev - dy * deg_per_px, azim=ax.azim - dx * deg_per_px, roll=ax.roll)


class InfoButton(QToolButton):
    """Small round "i" that tells what a graph shows, on hover, click or Space."""

    def __init__(self, key, parent):
        super().__init__(parent)
        self.setText("i")
        self.setFixedSize(18, 18)
        self.setCursor(Qt.WhatsThisCursor)
        self.setAccessibleName("About this graph")
        self.setToolTip("<br>".join(html.escape(line) for line in GRAPH_INFO[key]["desktop"].split("\n")))
        self.setStyleSheet(  # the figure behind it uses the window colours, see match_graphs_to_palette
            f"QToolButton {{ background: {blend(0)}; color: {blend(0.6)}; border: 1px solid {blend(0.4)};"
            " border-radius: 9px; font: 600 12px; padding: 0; }"
            f" QToolButton:hover, QToolButton:focus {{ color: {blend(0.95)}; border-color: {blend(0.95)}; }}")
        self.clicked.connect(self._show)

    def event(self, e):
        if e.type() in (QEvent.Enter, QEvent.ToolTip):  # at once, without the usual tooltip delay
            self._show()
        return e.type() == QEvent.ToolTip or super().event(e)

    def _show(self):
        if not QToolTip.isVisible() or QToolTip.text() != self.toolTip():
            QToolTip.showText(self.mapToGlobal(self.rect().center()), self.toolTip(), self)


def add_graph_info(canvas, keys):
    """Give the figure's first len(keys) plots an InfoButton, in the empty corner left of and below the axes.
    The buttons float over the canvas, so saved pictures do not contain them."""
    buttons = [InfoButton(key, canvas) for key in keys]

    def place(_event=None):
        for b, ax in zip(buttons, canvas.figure.axes):
            if ax.name == "3d":
                x, y = 6, canvas.height()
            else:  # 20 px clear of the axes, which leaves room for a tick label centred on the corner
                box = ax.get_position()
                x, y = box.x0 * canvas.width() - 38, (1 - box.y0) * canvas.height() + 36
            b.move(max(2, round(x)), round(min(y, canvas.height() - 4)) - b.height())
    canvas.mpl_connect("draw_event", place)
    place()


class Canvas(FigureCanvasQTAgg):
    """Figure canvas that lets the panel behind it show through where the figure is clear."""

    def __init__(self, figure):
        super().__init__(figure)
        self.setAttribute(Qt.WA_OpaquePaintEvent, False)


class Toolbar(NavigationToolbar2QT):
    """Matplotlib's toolbar without its two dialogs for margins and line styles."""
    toolitems = [t for t in NavigationToolbar2QT.toolitems if t[0] not in ("Subplots", "Customize")]

    def __init__(self, canvas, parent):
        super().__init__(canvas, parent)
        self.setIconSize(QSize(16, 16))


class PlotCanvas(QWidget):
    """Matplotlib figure with a navigation toolbar. ``info``: the GRAPH_INFO key of each subplot."""

    def __init__(self, nrows=1, ncols=1, projection=None, toolbar=True, parent=None, figsize=(6, 4), *, info):
        super().__init__(parent)
        self.figure = Figure(figsize=figsize, layout="constrained")
        self.canvas = Canvas(self.figure)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        if toolbar:
            self.toolbar = Toolbar(self.canvas, self)
            lay.addWidget(self.toolbar)
        lay.addWidget(self.canvas, 1)
        self.pinnable = True  # clicking a dot pins its value box
        # preset-view menu floating in the canvas' top-right corner, shown on 3-D plots only
        self.view_menu = QComboBox(self.canvas)
        self.view_menu.addItems(["View…"] + [name for name, _ in ViewGizmo.MENU])
        self.view_menu.setToolTip("Look at the model from a preset side")
        self.view_menu.activated.connect(self._pick_view)
        self.canvas.mpl_connect("resize_event", lambda e: self._place_view_menu())
        self.reset(nrows, ncols, projection)
        self.canvas.mpl_connect("motion_notify_event", self._hover_point)
        self.canvas.mpl_connect("button_press_event", self._pin_point)
        self._gizmo_drag = None  # last cursor position while dragging the view gizmo
        self.canvas.mpl_connect("button_press_event", self._gizmo_press)
        self.canvas.mpl_connect("motion_notify_event", self._gizmo_move)
        self.canvas.mpl_connect("button_release_event", lambda e: setattr(self, "_gizmo_drag", None))
        scroll_zoom(self.canvas)
        add_graph_info(self.canvas, info)

    def reset(self, nrows=1, ncols=1, projection=None):
        self.figure.clear()
        self._hover = None  # (key, annotation) of the point under the cursor
        self._pins = {}  # key -> (annotation, dark dot) for clicked points
        kw = {"projection": projection} if projection else {}
        self.axes = [self.figure.add_subplot(nrows, ncols, i + 1, **kw) for i in range(nrows * ncols)]
        self._gizmo = ViewGizmo(self.axes[0]) if projection == "3d" else None
        self.view_menu.setVisible(self._gizmo is not None)
        self._place_view_menu()
        return self.axes

    def _place_view_menu(self):
        self.view_menu.adjustSize()
        self.view_menu.move(self.canvas.width() - self.view_menu.width() - 6, 6)

    def _pick_view(self, index):
        self.view_menu.setCurrentIndex(0)  # back to "View…": after a drag no preset would be true anyway
        if index > 0 and self._gizmo:
            self._gizmo.show(ViewGizmo.MENU[index - 1][1])
            self.canvas.draw_idle()

    def _gizmo_press(self, event):
        g = self._gizmo
        if not g or event.button != 1 or event.inaxes is not g.inset:
            return
        if g.click(event.x, event.y):
            self.canvas.draw_idle()
        else:
            self._gizmo_drag = (event.x, event.y)  # grabbed the triad: dragging turns the view

    def _gizmo_move(self, event):
        if self._gizmo_drag and self._gizmo:
            x0, y0 = self._gizmo_drag
            self._gizmo.drag(event.x - x0, event.y - y0)
            self._gizmo_drag = (event.x, event.y)
            self.canvas.draw_idle()

    def _point_at(self, event, radius=8):
        """(line, index) of the plotted dot nearest the cursor, within radius pixels, or None."""
        best, best_d = None, radius ** 2
        for ax in self.figure.axes:
            if ax.name == "3d":
                continue
            for line in ax.get_lines():
                if line.get_marker() in (None, "", "None", " ") or not line.get_visible() or line.get_label() == "_pin":
                    continue
                xy = ax.transData.transform(line.get_xydata())
                d = (xy[:, 0] - event.x) ** 2 + (xy[:, 1] - event.y) ** 2
                if len(d) and d.min() < best_d:
                    best, best_d = (line, int(d.argmin())), d.min()
        return best

    def _label(self, line, i, pinned):
        ax, (x, y) = line.axes, line.get_xydata()[i]
        name = line.get_label()
        text = f"{ax.get_xlabel() or 'x'} = {x:.4g}\n{ax.get_ylabel() or 'y'} = {y:.4g}"
        if name and not name.startswith("_"):
            text = f"{name}\n{text}"
        fx, fy = ax.transAxes.inverted().transform(ax.transData.transform((x, y)))
        return ax.annotate(  # flip the box toward the middle so it stays inside the plot
            text, (x, y), xytext=(-10 if fx > 0.6 else 10, -10 if fy > 0.6 else 10), textcoords="offset points",
            ha="right" if fx > 0.6 else "left", va="top" if fy > 0.6 else "bottom", multialignment="left",
            fontsize=8, zorder=20 if pinned else 21, color="#141a24",  # dark text on the white box in any theme
            annotation_clip=False,
            bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="0.2" if pinned else "0.6", alpha=0.95))

    def _hover_point(self, event):
        hit = self._point_at(event) if event.x is not None else None
        key = hit and (id(hit[0]), hit[1])
        if (self._hover and self._hover[0]) == key:
            return
        if self._hover:
            self._hover[1].remove()
        self._hover = (key, self._label(*hit, pinned=False)) if hit and key not in self._pins else None
        self.canvas.draw_idle()

    def _pin_point(self, event):
        if not self.pinnable or event.button != 1 or getattr(getattr(self, "toolbar", None), "mode", ""):
            return  # leave clicks alone while panning or zooming
        hit = self._point_at(event)
        if not hit:
            return
        line, i = hit
        key = (id(line), i)
        if self._hover:
            self._hover[1].remove()
            self._hover = None
        if key in self._pins:
            for art in self._pins.pop(key):
                art.remove()
        else:
            dark = tuple(0.45 * c for c in to_rgb(line.get_color()))
            (dot,) = line.axes.plot(*line.get_xydata()[i], "o", color=dark, ms=line.get_markersize() * 1.5,
                                    zorder=19, label="_pin")
            self._pins[key] = (self._label(line, i, pinned=True), dot)
        self.canvas.draw_idle()

    def add_toolbar_widget(self, widget):
        """Put widget at the right end of the toolbar, with the cursor coordinates centred in the gap."""
        self.toolbar.addWidget(widget)
        self.toolbar.locLabel.setAlignment(Qt.AlignCenter)

    def draw(self):
        self.canvas.draw_idle()


def scroll_panel(widget: QWidget, width=330) -> QScrollArea:
    widget.layout().addStretch(1)  # keep the boxes together at the top, as folding them changes their height
    area = QScrollArea()
    area.setWidget(widget)
    area.setWidgetResizable(True)
    # wide enough for the boxes plus the scroll bar, so their right edges never get clipped
    width = max(width, widget.minimumSizeHint().width() + area.verticalScrollBar().sizeHint().width()
                + 2 * area.frameWidth())
    area.setMinimumWidth(width)
    area.setMaximumWidth(width + 80)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    return area


def card(widget: QWidget) -> QFrame:
    """Widget on a glass panel."""
    frame = QFrame()
    frame.setObjectName("card")
    lay = QVBoxLayout(frame)
    lay.setContentsMargins(12, 10, 12, 10)
    lay.addWidget(widget)
    frame.setVisible(not widget.isHidden())
    return frame


def tab_layout(owner: QWidget, controls: QWidget, middle: QWidget, results: QWidget, below: QWidget):
    """Controls, the middle view and the results side by side on top, with ``below`` running the full width
    underneath. The side panels scroll when it leaves them short: the controls in a scroll area, the table itself."""
    split = QSplitter(Qt.Horizontal)
    controls.layout().setContentsMargins(0, 0, 6, 0)
    for w in (scroll_panel(controls), middle, results):
        split.addWidget(card(w))
    split.setHandleWidth(10)
    split.setStretchFactor(1, 1)
    split.setSizes([340, 900, 330])
    outer = QSplitter(Qt.Vertical)
    outer.addWidget(split)
    outer.addWidget(card(below))
    outer.setHandleWidth(10)
    outer.setStretchFactor(0, 3)
    outer.setStretchFactor(1, 2)
    lay = QHBoxLayout(owner)
    lay.setContentsMargins(0, 10, 0, 0)
    lay.addWidget(outer)


class Debouncer:
    """Collapse bursts of change signals into one call after a short delay."""

    def __init__(self, callback, delay_ms=120):
        self.timer = QTimer()
        self.timer.setSingleShot(True)
        self.timer.setInterval(delay_ms)
        self.timer.timeout.connect(callback)

    def __call__(self, *_):
        self.timer.start()


def fmt(value, unit="", digits=4):
    """Format a number with sensible significant figures."""
    if value is None:
        return "—"
    try:
        v = float(value)
    except (TypeError, ValueError):
        return str(value)
    if math.isnan(v):
        return "—"
    if math.isinf(v):
        return "∞"
    a = abs(v)
    if a != 0 and (a >= 1e6 or a < 1e-3):
        s = f"{v:.{digits - 1}e}"
    else:
        dec = max(0, digits - 1 - (int(math.floor(math.log10(a))) if a > 0 else 0))
        s = f"{v:.{dec}f}"
    return f"{s} {unit}".strip()


def check(text, checked=True) -> QCheckBox:
    c = Toggle(text)
    c.setChecked(checked)
    return c


def scroll_zoom(canvas, step=1.25):
    """Mouse-wheel zoom on 2-D axes, centred on the cursor (log axes zoom in log space)."""
    def on_scroll(event):
        ax = event.inaxes
        if ax is None or ax.name == "3d" or not ax.get_navigate() or event.xdata is None:
            return
        if canvas.toolbar is not None:
            canvas.toolbar.push_current()  # so Back / Home undo the zoom
        f = 1 / step if event.button == "up" else step
        for lim, setlim, c, scale in ((ax.get_xlim(), ax.set_xlim, event.xdata, ax.get_xscale()),
                                      (ax.get_ylim(), ax.set_ylim, event.ydata, ax.get_yscale())):
            fwd, inv = (math.log10, lambda v: 10 ** v) if scale == "log" else (float, float)
            lo, hi, c = fwd(lim[0]), fwd(lim[1]), fwd(c)
            setlim(inv(c - (c - lo) * f), inv(c + (hi - c) * f))
        canvas.draw_idle()
    canvas.mpl_connect("scroll_event", on_scroll)
