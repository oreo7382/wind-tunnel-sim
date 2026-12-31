"""Flow-field view with streamlines and a draggable probe, plus the probe readout panel.

The probe sits on a streamline. Drag it (or click anywhere) to move it; it snaps
to the nearest streamline so you can follow a fluid particle from the free
stream to the body and watch the local speed, pressure, Mach number,
temperature and density change. The "Along streamline" plot shows the whole
history of the selected streamline with the probe position marked.
"""
from __future__ import annotations

import numpy as np
from matplotlib import colormaps, rcParams
from matplotlib.collections import LineCollection
from matplotlib.figure import Figure
from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import QFormLayout, QHBoxLayout, QLabel, QStackedWidget, QToolButton, QVBoxLayout, QWidget

from ..physics.flowfield import trace_streamlines
from .motion import OriginMenu, Toggle, tab_widget
from .widgets import Canvas, PlotCanvas, ResultsTable, Toolbar, add_graph_info, blend, combo, fmt, int_spin, scroll_zoom, speed_in

BACKGROUNDS = ("None", "Pressure coefficient Cp", "Speed V/V∞", "Local Mach number")
_BG_KEY = {"Pressure coefficient Cp": "cp", "Speed V/V∞": "speed_ratio", "Local Mach number": "mach"}
_BG_CMAP = {"cp": "RdBu_r", "speed_ratio": "viridis", "mach": "plasma"}
CROSSING_SECONDS = 5  # time that air at V∞ takes to cross the picture, whatever the real airspeed
ALONG = (("Speed V/V∞", "speed_ratio", ""), ("Speed", "speed", "m/s"), ("Local Mach", "mach", ""),
         ("Pressure coefficient Cp", "cp", ""), ("Static pressure", "pressure", "kPa"),
         ("Temperature", "temperature", "K"), ("Density", "density", "kg/m³"))


def travel_times(line, speed_ratio):
    """Time the air needs to reach each point of a streamline, in lengths travelled at V∞."""
    v = np.nan_to_num(np.maximum(speed_ratio, 0.05), nan=0.05)  # air near a stagnation point would never get past it
    return np.concatenate([[0.0], np.cumsum(2 * np.hypot(*np.diff(line, axis=0).T) / (v[:-1] + v[1:]))])


class _Reversed:
    """Wrap a flow field with reversed velocity (to trace streamlines upstream)."""

    def __init__(self, field):
        self.f = field
        self.bounds = field.bounds

    def velocity(self, x, y):
        u, v = self.f.velocity(x, y)
        return -u, -v

    def inside(self, x, y):
        return self.f.inside(x, y)


class FlowView(QWidget):
    probeMoved = Signal()

    def __init__(self, parent=None, length_label="x/c", y_label="y/c", *, info):
        super().__init__(parent)
        self.figure = Figure(figsize=(7, 4.5), layout="constrained")
        self.canvas = Canvas(self.figure)
        self.ax = self.figure.add_subplot(111)
        self.cax = None
        self.toolbar = Toolbar(self.canvas, self)
        self.length_label, self.y_label = length_label, y_label

        self.background = combo(BACKGROUNDS, 1)
        self.n_lines = int_spin(5, 120, 34)
        self.color_lines = Toggle("Colour by speed")
        self.snap = Toggle("Probe follows streamlines")
        self.snap.setChecked(True)
        self.moving_air = Toggle("Moving air")
        self.moving_air.setToolTip("Streaks travel along the streamlines at the local speed: "
                                   "V∞ always crosses the picture in the same time.")
        self.moving_air.setChecked(True)
        # the picture's display settings live in a menu at the end of the toolbar, out of the way until wanted
        self.display_button = QToolButton()
        self.display_button.setText("Display  ▾")
        self.display_button.setObjectName("display")
        self.display_button.setToolTip("Background colours, streamlines, moving air and the probe")
        self.display_menu = OriginMenu(self.display_button)
        form = QFormLayout(self.display_menu)
        form.setContentsMargins(16, 14, 16, 14)
        form.setVerticalSpacing(10)
        form.addRow("Background", self.background)
        form.addRow("Streamlines", self.n_lines)
        form.addRow(self.color_lines)
        form.addRow(self.snap)
        form.addRow(self.moving_air)
        self.toolbar.addWidget(self.display_button)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.toolbar)
        lay.addWidget(self.canvas, 1)

        self.field = None
        self.speed_unit = "m/s"  # the free-stream panel's unit, for probe readouts
        self.lines = []
        self.markers = []
        self.extra_draw = None
        self.line_index = None
        self.probe_xy = None
        self.probe_frac = 0.05
        self._dragging = False
        self.locked_line = None  # right-click pins the probe to this streamline
        self._bg = None
        self._pts = None
        self._owner = None
        self._n_seeded = 0
        self._probe_art = self._hi_art = self._text_art = None
        self._air = []  # per seeded streamline: (points, travel times, state at the points)
        self._air_dark = None  # per streamline: which points lie on a dark part of the background
        self._air_edge = self._air_core = None
        self._air_clock = 0.0
        self._air_timer = QTimer(self)
        self._air_timer.setInterval(33)
        self._air_timer.timeout.connect(self._air_tick)
        self._air_timer.start()
        self.canvas.mpl_connect("button_press_event", self._press)
        self.canvas.mpl_connect("motion_notify_event", self._motion)
        self.canvas.mpl_connect("button_release_event", self._release)
        self.canvas.mpl_connect("draw_event", self._on_draw)
        scroll_zoom(self.canvas)
        add_graph_info(self.canvas, [info])
        # redraw() starts the probe artists empty, so put the probe back on them
        self.background.currentIndexChanged.connect(lambda *_: (self.redraw(), self._update_probe()))
        self.color_lines.toggled.connect(lambda *_: (self.redraw(), self._update_probe()))
        self.moving_air.toggled.connect(lambda *_: self._blit())  # clears the streaks when switched off
        self.n_lines.valueChanged.connect(lambda *_: self.set_field(self.field, self.markers, keep_view=True))

    # ------------------------------------------------------------------ scene
    def set_field(self, field, markers=None, keep_view=False, extra_draw=None):
        """Show a new flow field. ``markers``: list of (x, y, style-dict, label)."""
        self.field = field
        self.markers = markers or []
        if extra_draw is not None:
            self.extra_draw = extra_draw
        if field is None:
            return
        self.lines = trace_streamlines(field, field.seeds(self.n_lines.value()),
                                       step=(field.bounds[1] - field.bounds[0]) / 260)
        self._n_seeded = len(self.lines)
        self._air = []
        for l in self.lines:
            st = field.state(l[:, 0], l[:, 1])
            self._air.append((l, travel_times(l, np.asarray(st["speed_ratio"], float)), st))
        self._rebuild_point_index()
        if self.locked_line is not None and self.locked_line >= len(self.lines):
            self.locked_line = None
        self.redraw(keep_view=keep_view)
        if self.line_index is None or self.line_index >= len(self.lines):
            self.line_index = self._default_line()
        self._place_on_line(self.line_index, self.probe_frac)

    def _rebuild_point_index(self):
        if not self.lines:
            self._pts, self._owner = np.zeros((0, 2)), np.zeros(0, int)
            return
        self._pts = np.vstack(self.lines)
        self._owner = np.concatenate([np.full(len(l), i) for i, l in enumerate(self.lines)])

    def _default_line(self):
        """Pick the streamline that passes just above the body (most interesting to probe)."""
        if not self.lines:
            return None
        outline = self.field.outlines[0] if self.field.outlines else (np.array([0.0]), np.array([0.0]))
        ox, oy = outline
        x_mid = 0.5 * (ox.min() + ox.max())
        y_top = oy.max() if len(oy) else 0.0
        best, best_d = 0, np.inf
        for i, l in enumerate(self.lines):
            k = int(np.argmin(np.abs(l[:, 0] - x_mid)))
            dy = l[k, 1] - y_top
            if abs(l[k, 0] - x_mid) < 0.2 and 0 < dy < best_d:
                best, best_d = i, dy
        return best

    def redraw(self, keep_view=True):
        if self.field is None:
            return
        f = self.field
        xlim, ylim = (self.ax.get_xlim(), self.ax.get_ylim()) if keep_view and self.ax.has_data() else (None, None)
        self.figure.clear()
        self.ax = self.figure.add_subplot(111)
        ax = self.ax
        bg = self.background.currentText()
        ink = "k" if bg != "None" else rcParams["text.color"]  # dark lines on the light contours, else the theme's text
        self._air_dark = None
        if bg != "None":
            key = _BG_KEY[bg]
            X, Y, Z = f.scalar_grid(key)
            if key == "cp":
                lo, hi = np.nanpercentile(Z.compressed(), [1, 99]) if Z.count() else (-1, 1)
                lim = max(abs(lo), abs(hi), 0.05)
                levels = np.linspace(-lim, min(lim, 1.0) if lim > 1 else lim, 41)
            else:
                lo, hi = np.nanpercentile(Z.compressed(), [0.5, 99.5]) if Z.count() else (0, 1)
                levels = np.linspace(lo, hi if hi > lo else lo + 1e-3, 41)
            cs = ax.contourf(X, Y, np.clip(Z, levels[0], levels[-1]), levels=levels, cmap=_BG_CMAP[key],
                             extend="neither", alpha=0.9)
            cb = self.figure.colorbar(cs, ax=ax, shrink=0.7, pad=0.01, aspect=32)
            cb.outline.set_visible(False)
            cb.set_label(bg)
            cmap, lo, hi = colormaps[_BG_CMAP[key]], levels[0], levels[-1]
            self._air_dark = [cmap((np.clip(np.asarray(st[key], float), lo, hi) - lo) / (hi - lo))[:, :3]
                              @ (0.299, 0.587, 0.114) < 0.5 for _l, _t, st in self._air]
        if self.lines:
            if self.color_lines.isChecked():
                segs, vals = [], []
                for l in self.lines:
                    u, v = f.velocity(l[:, 0], l[:, 1])
                    s = np.hypot(u, v)
                    segs.extend(np.stack([l[:-1], l[1:]], axis=1))
                    vals.extend(0.5 * (s[:-1] + s[1:]))
                lc = LineCollection(segs, array=np.asarray(vals), cmap="turbo", linewidths=1.1)
                ax.add_collection(lc)
                if bg == "None":
                    cb = self.figure.colorbar(lc, ax=ax, shrink=0.85, pad=0.01)
                    cb.set_label("Speed V/V∞ (incompressible field)")
            else:
                ax.add_collection(LineCollection(self.lines, colors=ink, linewidths=0.8, alpha=0.75))
            # direction arrows
            for l in self.lines[::3]:
                k = len(l) // 4
                if 0 < k < len(l) - 1:
                    ax.annotate("", xy=l[k + 1], xytext=l[k],
                                arrowprops=dict(arrowstyle="->", color=ink, lw=0.8))
        for ox, oy in f.outlines:
            ax.fill(ox, oy, color="#4a4f57", zorder=5)
            ax.plot(ox, oy, color="k", lw=0.8, zorder=6)
        for mx, my in f.annotations.get("mach_lines", []):
            ax.plot(mx, my, "--", color="#d03030", lw=1.0, zorder=4)
        if f.annotations.get("disk"):
            ax.plot([0, 0], [-1, 1], color=ink, lw=4, solid_capstyle="butt", zorder=6)
            ax.text(0.05, 1.05, "propeller disk", fontsize=8, color=ink, zorder=7)
        for mx, my, style, label in self.markers:
            ax.plot([mx], [my], linestyle="none", zorder=8, label=label, **style)
        if self.markers:
            ax.legend(loc="lower right", fontsize=8, framealpha=0.85)
        if self.extra_draw:
            self.extra_draw(ax)
        x0, x1, y0, y1 = f.bounds
        ax.set_xlim(*(xlim or (x0, x1)))
        ax.set_ylim(*(ylim or (y0, y1)))
        ax.set_aspect("equal", adjustable="box")
        ax.set_xlabel(self.length_label)
        ax.set_ylabel(self.y_label)
        # animated moving air and probe artists (drawn with blitting); the edge separates a streak from its streamline
        self._air_edge = LineCollection([], linewidths=3.4, capstyle="round", joinstyle="round", animated=True, zorder=8)
        self._air_core = LineCollection([], linewidths=2.1, capstyle="round", joinstyle="round", animated=True,
                                        zorder=8)
        ax.add_collection(self._air_edge, autolim=False)
        ax.add_collection(self._air_core, autolim=False)
        (self._hi_art,) = ax.plot([], [], color="#ff2d2d", lw=2.2, animated=True, zorder=9)
        (self._probe_art,) = ax.plot([], [], "o", ms=11, mfc="#ff2d2d", mec="white", mew=2, animated=True, zorder=11)
        self._text_art = ax.text(0.01, 0.99, "", transform=ax.transAxes, va="top", ha="left", fontsize=9,
                                 family="monospace", animated=True, zorder=12, color=blend(0.95),
                                 bbox=dict(boxstyle="round", fc=blend(0.06), ec="none", alpha=0.9))
        self.canvas.draw()

    # ------------------------------------------------------------------ probe
    def _place_on_line(self, index, frac):
        if index is None or not self.lines:
            return
        l = self.lines[index]
        s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(l, axis=0).T))])
        k = int(np.clip(np.searchsorted(s, frac * s[-1]), 0, len(l) - 1))
        self.line_index = index
        self.probe_xy = l[k].copy()
        self.probe_frac = float(s[k] / s[-1]) if s[-1] > 0 else 0.0
        self._update_probe()

    def move_probe_to(self, x, y):
        locked = self.locked_line
        if (self.snap.isChecked() or locked is not None) and self._pts is not None and len(self._pts):
            d = np.hypot(self._pts[:, 0] - x, self._pts[:, 1] - y)
            if locked is not None:
                d[self._owner != locked] = np.inf
            j = int(np.argmin(d))
            idx = int(self._owner[j])
            l = self.lines[idx]
            k = j - int(np.sum(self._owner < idx))
            s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(l, axis=0).T))])
            self.line_index = idx
            self.probe_frac = float(s[k] / s[-1]) if s[-1] > 0 else 0.0
            self.probe_xy = l[k].copy()
        else:
            if self.field.inside(np.array([x]), np.array([y]))[0]:
                return
            self.probe_xy = np.array([x, y])
        self._update_probe()

    def _trace_through_probe(self):
        """In free mode, build the streamline that passes through the probe."""
        p = np.array([self.probe_xy])
        step = (self.field.bounds[1] - self.field.bounds[0]) / 260
        fwd = trace_streamlines(self.field, p, step=step)
        back = trace_streamlines(_Reversed(self.field), p, step=step)
        parts = []
        if back:
            parts.append(back[0][::-1])
        if fwd:
            parts.append(fwd[0][1:] if parts else fwd[0])
        if parts:
            line = np.vstack(parts)
            self.lines = self.lines[: self._n_seeded] + [line]
            self._rebuild_point_index()
            self.line_index = len(self.lines) - 1
            s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(line, axis=0).T))])
            k = int(np.argmin(np.hypot(*(line - self.probe_xy).T)))
            self.probe_frac = float(s[k] / s[-1]) if s[-1] > 0 else 0.0

    def set_speed_unit(self, unit):
        self.speed_unit = unit
        self._update_probe()

    def probe_state(self):
        if self.probe_xy is None or self.field is None:
            return None
        st = self.field.state(np.array([self.probe_xy[0]]), np.array([self.probe_xy[1]]))
        return {k: float(np.asarray(v).ravel()[0]) for k, v in st.items()}

    def current_line(self):
        if self.line_index is None or not self.lines:
            return None
        return self.lines[self.line_index]

    def _update_probe(self):
        if self._probe_art is None or self.probe_xy is None:
            return
        self._probe_art.set_data([self.probe_xy[0]], [self.probe_xy[1]])
        line = self.current_line()
        if line is not None and (self.snap.isChecked() or self.locked_line is not None
                                 or self.line_index == len(self.lines) - 1):
            self._hi_art.set_data(line[:, 0], line[:, 1])
        st = self.probe_state()
        if st:
            v, u = speed_in(st["speed"], self.speed_unit)
            self._text_art.set_text(
                f"V   {v:8.2f} {u}\nV/V∞{st['speed_ratio']:8.3f}\nM   {st['mach']:8.3f}\n"
                f"Cp  {st['cp']:8.3f}\np   {st['pressure'] / 1000:8.2f} kPa"
                + ("\n[locked: right-click to free]" if self.locked_line is not None else ""))
        self._blit()
        self.probeMoved.emit()

    def _on_draw(self, _event):
        self._bg = self.canvas.copy_from_bbox(self.figure.bbox)
        self._draw_animated()

    def _air_tick(self):
        if self.field is None or self._air_core is None or not self.moving_air.isChecked() \
                or not self.canvas.isVisible():
            return
        x0, x1 = self.ax.get_xlim()
        self._air_clock += self._air_timer.interval() / 1000 * (x1 - x0) / CROSSING_SECONDS
        self._blit()

    def _update_air(self):
        """Short streaks, evenly spaced in time along each streamline: fast air gives long streaks far apart."""
        f = self.field
        x0, x1 = self.ax.get_xlim()
        spacing = max(x1 - x0, (f.bounds[1] - f.bounds[0]) / 10) / 7  # limits the count when zoomed far in
        segs, dark = [], []
        for n, (line, time, _st) in enumerate(self._air):
            # the golden ratio staggers neighbouring lines, so the streaks do not line up in columns
            heads = np.arange((self._air_clock + n * 0.618 * spacing) % spacing, time[-1], spacing)
            s = np.maximum(heads - spacing / 4, 0)[:, None] + np.linspace(0, 1, 6) * (spacing / 4)
            s = np.minimum(s, heads[:, None])
            segs.extend(np.stack([np.interp(s, time, line[:, 0]), np.interp(s, time, line[:, 1])], axis=-1))
            if self._air_dark is not None:
                dark.extend(self._air_dark[n][np.minimum(np.searchsorted(time, heads), len(time) - 1)])
        self._air_edge.set_segments(segs)
        self._air_core.set_segments(segs)
        if self._air_dark is None:
            self._air_edge.set_color(blend(0))
            self._air_core.set_color(rcParams["text.color"])
        else:
            dark = np.asarray(dark, bool)[:, None]
            self._air_edge.set_color(np.where(dark, (0.08, 0.1, 0.14, 0.7), (1, 1, 1, 0.7)))
            self._air_core.set_color(np.where(dark, (1, 1, 1, 1), (0.08, 0.1, 0.14, 1)))

    def _draw_animated(self):
        if self._air_core is not None and self.field is not None and self.moving_air.isChecked():
            self._update_air()
            self.ax.draw_artist(self._air_edge)
            self.ax.draw_artist(self._air_core)
        for art in (self._hi_art, *self.ax.texts, self.ax.get_legend(), self._probe_art):  # labels over the streaks
            if art is not None:
                self.ax.draw_artist(art)

    def _blit(self):
        if self._bg is None:
            self.canvas.draw()
            return
        self.canvas.restore_region(self._bg)
        self._draw_animated()
        self.canvas.blit(self.figure.bbox)

    def _press(self, event):
        if event.inaxes is not self.ax or event.button not in (1, 3) or self.toolbar.mode:
            return
        if event.button == 3:  # right-click toggles locking the probe to one streamline
            if self.locked_line is None and self.snap.isChecked():
                self.move_probe_to(event.xdata, event.ydata)
            self.locked_line = None if self.locked_line is not None else self.line_index
            self._update_probe()
            return
        if any(t.get_gid() == "draggable" and t.contains(event)[0] for t in self.ax.texts):
            return  # the click is dragging a label, not the probe
        self._dragging = True
        self.move_probe_to(event.xdata, event.ydata)

    def _motion(self, event):
        if self._dragging and event.inaxes is self.ax and event.xdata is not None:
            self.move_probe_to(event.xdata, event.ydata)

    def _release(self, _event):
        if self._dragging and not self.snap.isChecked() and self.locked_line is None and self.field is not None:
            self._trace_through_probe()
            self._update_probe()
        self._dragging = False


class ProbePanel(QWidget):
    """Readout table for the probe plus the along-streamline plot."""

    def __init__(self, view: FlowView, parent=None):
        super().__init__(parent)
        self.view = view
        self.table = ResultsTable()
        self.table.setMaximumWidth(330)
        self.quantity = combo([a[0] for a in ALONG])
        self.plot = PlotCanvas(toolbar=False, figsize=(5, 2.6), info=["along_streamline"])
        right = QVBoxLayout()
        top = QHBoxLayout()
        top.addWidget(QLabel("Along the selected streamline:"))
        top.addWidget(self.quantity)
        top.addStretch(1)
        right.addLayout(top)
        right.addWidget(self.plot, 1)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.table)
        lay.addLayout(right, 1)
        self._line_cache = (None, None)
        view.probeMoved.connect(self.refresh)
        self.quantity.currentIndexChanged.connect(lambda *_: self.refresh(force=True))
        # drag the red dot (or click anywhere on the plot) to slide the probe along the streamline
        self.plot.pinnable = False
        self._dragging = False
        self.plot.canvas.mpl_connect("button_press_event", self._press)
        self.plot.canvas.mpl_connect("motion_notify_event", self._drag)
        self.plot.canvas.mpl_connect("button_release_event", lambda _e: setattr(self, "_dragging", False))

    def _press(self, event):
        if event.button == 1 and event.inaxes is not None:
            self._dragging = True
            self._drag(event)

    def _drag(self, event):
        line = self.view.current_line()
        if not self._dragging or line is None or event.x is None:
            return
        # the plot is redrawn on every move, so convert from pixels with the current axes
        x = self.plot.axes[0].transData.inverted().transform((event.x, event.y))[0]
        k = int(np.argmin(np.abs(line[:, 0] - x)))
        s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(line, axis=0).T))])
        self.view._place_on_line(self.view.line_index, s[k] / s[-1] if s[-1] > 0 else 0.0)

    def refresh(self, force=False):
        v = self.view
        st = v.probe_state()
        if st is None:
            return
        fs = v.field.fs if hasattr(v.field, "fs") else None
        atm = fs.atmosphere if fs else None
        rows = [("Probe position",),
                ("x, y", f"{v.probe_xy[0]:.3f}, {v.probe_xy[1]:.3f}"),
                ("Local flow",),
                ("Speed V", fmt(*speed_in(st["speed"], v.speed_unit))),
                ("V / V∞", fmt(st["speed_ratio"])),
                ("Change from free stream", fmt(*speed_in(st["speed"] - (fs.speed if fs else 0), v.speed_unit))),
                ("Local Mach number", fmt(st["mach"])),
                ("Pressure coefficient Cp", fmt(st["cp"])),
                ("Static pressure", fmt(st["pressure"] / 1000, "kPa")),
                ("Δp from free stream", fmt(st["pressure"] - (atm.pressure if atm else 0), "Pa")),
                ("Total pressure", fmt(st["total_pressure"] / 1000, "kPa")),
                ("Temperature", f"{st['temperature']:.2f} K ({st['temperature'] - 273.15:.2f} °C)"),
                ("Density", fmt(st["density"], "kg/m³")),
                ("Dynamic pressure ½ρV²", fmt(0.5 * st["density"] * st["speed"] ** 2, "Pa"))]
        if st["mach"] >= 1.0:
            rows.append(("Note", "locally SUPERSONIC (M ≥ 1)"))
        self.table.set_rows(rows)
        self._plot_line(force)

    def _plot_line(self, force):
        v = self.view
        line = v.current_line()
        if line is None:
            return
        key = (id(v.field), v.line_index, len(line))
        name, k, unit = ALONG[self.quantity.currentIndex()]
        if self._line_cache[0] != key:
            st = v.field.state(line[:, 0], line[:, 1])
            self._line_cache = (key, st)
        st = self._line_cache[1]
        y = np.asarray(st[k], dtype=float)
        if k == "pressure":
            y = y / 1000
        x = line[:, 0]
        ps = v.probe_state()
        py = ps[k] / (1000 if k == "pressure" else 1)
        ax = self.plot.reset()[0]
        ax.plot(x, y, color="C0", lw=1.6)
        ax.axhline(y[0], color="0.5", ls=":", lw=1, label="free stream")
        ax.plot([v.probe_xy[0]], [py], "o", ms=8, mfc="#ff2d2d", mec="white")
        ax.axvline(v.probe_xy[0], color="#ff2d2d", lw=0.8, alpha=0.6)
        ax.set_xlabel(v.length_label)
        ax.set_ylabel(f"{name} [{unit}]" if unit else name)
        if k == "cp":
            ax.invert_yaxis()
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8, loc="best")
        self.plot.draw()


class SectionPanel:
    """A flow view and its tabbed plots (probe first); the tab puts the plots full width under the side panels."""

    def __init__(self, length_label="x/c", y_label="y/c", *, info):
        self.view = FlowView(length_label=length_label, y_label=y_label, info=info)
        self.probe = ProbePanel(self.view)
        self.tabs = tab_widget()
        self.tabs.addTab(self.probe, "Probe")

    def add_plot_tab(self, title, nrows=1, ncols=1, *, info):
        canvas = PlotCanvas(nrows, ncols, figsize=(5, 2.6), info=info)
        self.tabs.addTab(canvas, title)
        return canvas


def plots_below(tabs, panels) -> QStackedWidget:
    """The plot tabs of whichever section panel's view ``tabs`` is showing, for the full-width strip underneath;
    the strip hides while ``tabs`` shows anything else."""
    stack = QStackedWidget()
    for p in panels:
        stack.addWidget(p.tabs)

    def follow(*_):
        below = next((p.tabs for p in panels if p.view is tabs.currentWidget()), None)
        for w in (stack, stack.parentWidget()):  # with its panel, once it has one
            if w is not None:
                w.setVisible(below is not None)
        if below is not None:
            stack.setCurrentWidget(below)

    tabs.currentChanged.connect(follow)
    follow()
    return stack
