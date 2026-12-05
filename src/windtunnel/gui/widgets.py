"""Reusable Qt widgets: linked slider/spin boxes, flow-condition inputs, results tables."""
from __future__ import annotations

import math

from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel,
    QSizePolicy, QSlider, QSpinBox, QPushButton, QStyledItemDelegate, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QScrollArea,
    QAbstractItemView,
)
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.colors import to_rgb
from matplotlib.figure import Figure

from ..physics.atmosphere import Freestream, isa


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


class FlowConditions(QGroupBox):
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
        self.info.setStyleSheet("color: palette(mid); font-size: 11px;")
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
    """Two-column table of named results; rows can be grouped with header rows."""

    def __init__(self, parent=None):
        super().__init__(0, 2, parent)
        self.setHorizontalHeaderLabels(["Quantity", "Value"])
        self.verticalHeader().setVisible(False)
        self.verticalHeader().setMinimumSectionSize(1)  # lets the section gap rows be short
        self.setItemDelegate(_WrapDelegate(self))
        self.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        # wrapped rows need new heights whenever a column's width changes
        self.horizontalHeader().sectionResized.connect(lambda *_: self._fit_rows())
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setSelectionMode(QAbstractItemView.NoSelection)
        self.setAlternatingRowColors(True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_rows(self, rows):
        """rows: list of (name, value_str) or (header_str,) tuples."""
        # a blank row before every header after the first separates the sections
        rows = [r for k, row in enumerate(rows) for r in ([()] if len(row) == 1 and k else []) + [row]]
        self.setRowCount(len(rows))
        gaps = []
        for i, row in enumerate(rows):
            if not row:
                for col in (0, 1):
                    item = QTableWidgetItem("")
                    item.setBackground(self.palette().base())  # no alternating stripe in the gap
                    self.setItem(i, col, item)
                gaps.append(i)
            elif len(row) == 1:
                item = QTableWidgetItem(row[0])
                f = item.font()
                f.setBold(True)
                item.setFont(f)
                self.setItem(i, 0, item)
                self.setItem(i, 1, QTableWidgetItem(""))
            else:
                self.setItem(i, 0, QTableWidgetItem(row[0]))
                self.setItem(i, 1, QTableWidgetItem(row[1]))
        # cap the name column so long section titles wrap onto a second line
        self.setColumnWidth(0, min(self.sizeHintForColumn(0) + 12, self.fontMetrics().averageCharWidth() * 26))
        self._gaps = gaps
        self._fit_rows()

    def _fit_rows(self):
        self.resizeRowsToContents()
        for i in getattr(self, "_gaps", []):
            self.setRowHeight(i, self.fontMetrics().height() // 2)


class WarningsLabel(QLabel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWordWrap(True)
        self.setTextFormat(Qt.RichText)
        self.setStyleSheet("QLabel { background: rgba(230, 160, 0, 40); border-radius: 4px; padding: 6px; }")
        self.hide()

    def set_warnings(self, items):
        if not items:
            self.hide()
            return
        self.setText("<br>".join(f"⚠ {w}" for w in items))
        self.show()


class PlotCanvas(QWidget):
    """Matplotlib figure with a navigation toolbar."""

    def __init__(self, nrows=1, ncols=1, projection=None, toolbar=True, parent=None, figsize=(6, 4)):
        super().__init__(parent)
        self.figure = Figure(figsize=figsize, layout="constrained")
        self.canvas = FigureCanvasQTAgg(self.figure)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        if toolbar:
            self.toolbar = NavigationToolbar2QT(self.canvas, self)
            lay.addWidget(self.toolbar)
        lay.addWidget(self.canvas, 1)
        self.pinnable = True  # clicking a dot pins its value box
        self.reset(nrows, ncols, projection)
        self.canvas.mpl_connect("motion_notify_event", self._hover_point)
        self.canvas.mpl_connect("button_press_event", self._pin_point)
        scroll_zoom(self.canvas)

    def reset(self, nrows=1, ncols=1, projection=None):
        self.figure.clear()
        self._hover = None  # (key, annotation) of the point under the cursor
        self._pins = {}  # key -> (annotation, dark dot) for clicked points
        kw = {"projection": projection} if projection else {}
        self.axes = [self.figure.add_subplot(nrows, ncols, i + 1, **kw) for i in range(nrows * ncols)]
        return self.axes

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
            fontsize=8, zorder=20 if pinned else 21,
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


def scroll_panel(widget: QWidget, width=330, spread=True) -> QScrollArea:
    lay = widget.layout()
    if spread:
        for i in range(lay.count() - 1, 0, -1):  # equal stretch between boxes spaces them evenly
            lay.insertStretch(i, 1)
    else:
        lay.addStretch(1)  # keep the boxes together at the top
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
    c = QCheckBox(text)
    c.setChecked(checked)
    return c


class SweepButton(QPushButton):
    """Prominent accent-blue button for the 'Compute ...' sweeps. Once a sweep has run, a settings
    change relabels it 'Update graphs' until it is run again."""

    def __init__(self, text):
        super().__init__(text)
        self._text, self._ran = text, False
        self.setStyleSheet(
            "QPushButton { background: palette(highlight); color: palette(highlighted-text); font-weight: bold;"
            " border: 1px solid palette(highlight); border-radius: 4px; padding: 6px 12px; }"
            " QPushButton:hover { border-color: palette(text); }"
            " QPushButton:pressed { background: palette(dark); color: palette(text); }"
            " QPushButton:disabled { background: palette(mid); border-color: palette(mid); }")

    def ran(self):
        self._ran = True
        self.setText(self._text)

    def settings_changed(self):
        if self._ran:
            self.setText("Update graphs")


def scroll_zoom(canvas, step=1.25):
    """Mouse-wheel zoom on 2-D axes, centred on the cursor (log axes zoom in log space)."""
    def on_scroll(event):
        ax = event.inaxes
        if ax is None or ax.name == "3d" or event.xdata is None:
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
