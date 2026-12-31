"""Main window and application entry point."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QAction, QIcon, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QLabel, QMainWindow, QMenuBar, QMessageBox, QVBoxLayout, QWidget,
)

from .. import __version__

ABOUT = f"""<h3>Virtual Wind Tunnel {__version__}</h3>
<p>An educational aerodynamics simulator for airfoils, finite wings, propellers and blunt bodies.</p>
<p><b>Methods:</b> Hess-Smith panel method · Thwaites / Head boundary layers with Michel transition ·
Prandtl-Glauert, Karman-Tsien and Laitone compressibility rules · Busemann supersonic theory ·
vortex-lattice wings with viscous strip corrections · blade-element momentum propellers ·
empirical blunt-body drag.</p>
<p>Results are engineering estimates for learning, not certified design data.
See <i>docs/THEORY.md</i> for the equations and their limits.</p>"""

HELP = """<h3>Quick start</h3>
<ul>
<li>Choose a tab: <b>2D Airfoil</b>, <b>3D Wing</b>, <b>Propeller</b> or <b>Blunt Bodies</b>.</li>
<li>Change any setting on the left; results update automatically. Click a folded group's title
(▸) to open it, and a heading in the results to show its rows.</li>
<li><b>Drag the red probe</b> in the flow picture. It follows the streamlines, so you can move it from the
free stream up to the body and watch speed, pressure, Mach number, temperature and density change.
The <i>Probe</i> tab underneath plots the whole streamline.</li>
<li><b>Right-click</b> a streamline to lock the probe to it: dragging then stays on that line.
Right-click again to unlock.</li>
<li>In the <b>Display</b> menu above the picture, switch off <i>Probe follows streamlines</i> to place
the probe anywhere; a streamline through it is drawn
when you let go.</li>
<li>Use the magnifier / hand tools above the picture to zoom and pan (click the tool again to go back to
probe mode).</li>
<li>Click the airfoil name to open the library: search ~1,000 built-in airfoils, type any NACA code,
import a .dat file or download the UIUC database.</li>
</ul>"""


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Virtual Wind Tunnel")
        self.resize(1600, 950)
        from .tab_airfoil import AirfoilTab
        from .tab_blunt import BluntTab
        from .tab_propeller import PropellerTab
        from .tab_wing import WingTab
        from .motion import tab_widget
        from .theme import Backdrop
        self.backdrop = Backdrop(self.palette())
        self.tabs = tab_widget(primary=True)
        self.tabs.addTab(AirfoilTab(), "2D Airfoil")
        self.tabs.addTab(WingTab(), "3D Wing")
        self.tabs.addTab(PropellerTab(), "Propeller")
        self.tabs.addTab(BluntTab(), "Blunt Bodies")
        brand = QLabel(f'Virtual Wind <span style="font-family: Instrument Serif; font-style: italic; font-size: 16pt;'
                       f' color: {self.palette().highlight().color().name()}">Tunnel</span>')
        brand.setObjectName("brand")
        self.tabs.setCornerWidget(brand, Qt.TopLeftCorner)
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(12, 10, 12, 0)
        lay.addWidget(self.tabs)
        self.setCentralWidget(page)
        self._menus()
        for corner in (Qt.TopLeftCorner, Qt.TopRightCorner):  # as tall as the tabs, or Qt lines them up at the bottom
            if self.tabs.cornerWidget(corner):
                self.tabs.cornerWidget(corner).setMinimumHeight(self.tabs.tabBar().sizeHint().height())
        self.statusBar().showMessage("Drag the red probe along a streamline to explore the flow.")

    def paintEvent(self, _e):
        top = self.tabs.mapTo(self, self.tabs.rect().topLeft())
        self.backdrop.paint(self, QRectF(top.x(), top.y(), self.tabs.width(), self.tabs.tabBar().height()))

    def _menus(self):
        bar = QMenuBar()
        if sys.platform == "darwin":
            self.setMenuBar(bar)  # the menus belong at the top of the screen there
        else:
            self.tabs.setCornerWidget(bar, Qt.TopRightCorner)
        m = bar.addMenu("&File")
        save = QAction("Save flow picture…", self)
        save.setShortcut(QKeySequence.Save)
        save.triggered.connect(self.save_picture)
        m.addAction(save)
        quit_ = QAction("Quit", self)
        quit_.setShortcut(QKeySequence.Quit)
        quit_.triggered.connect(self.close)
        m.addAction(quit_)
        h = bar.addMenu("&Help")
        a = QAction("Quick start", self)
        a.triggered.connect(lambda: QMessageBox.information(self, "Quick start", HELP))
        h.addAction(a)
        a = QAction("About", self)
        a.triggered.connect(lambda: QMessageBox.about(self, "About", ABOUT))
        h.addAction(a)

    def save_picture(self):
        tab = self.tabs.currentWidget()
        fig = tab.current_figure() if hasattr(tab, "current_figure") else None
        if fig is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save picture", "wind_tunnel.png",
                                              "PNG image (*.png);;SVG image (*.svg);;PDF (*.pdf)")
        if path:
            fig.savefig(path, dpi=200)


ICON = Path(__file__).resolve().parent.parent / "assets" / "windtunnel.png"


def prepare(app):
    """Set the look of the windows and of the graphs in them."""
    from .theme import apply_theme
    from .widgets import match_graphs_to_palette
    apply_theme(app)
    match_graphs_to_palette()


def main(argv=None):
    if sys.platform == "win32":
        # give the app its own taskbar entry and icon instead of Python's
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("windtunnel.sim")
    app = QApplication(sys.argv if argv is None else argv)
    app.setApplicationName("Virtual Wind Tunnel")
    app.setWindowIcon(QIcon(str(ICON)))
    prepare(app)
    win = MainWindow()
    win.show()
    return app.exec()
