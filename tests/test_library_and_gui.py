"""Airfoil library and an off-screen smoke test of the whole GUI."""
import os

import numpy as np
import pytest

from windtunnel.physics import library, naca


@pytest.fixture(autouse=True)
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("WINDTUNNEL_DATA_DIR", str(tmp_path))


def test_catalog_has_many_airfoils():
    cat = library.Catalog()
    assert len(cat.entries) > 900
    for family in ("NACA 4-digit", "NACA 5-digit", "NACA 4-digit modified", "Joukowski", "Supersonic"):
        assert family in cat.categories
    assert cat.search("2412")[0].name == "NACA 2412"


@pytest.mark.parametrize("code", ["0012", "2412", "6409", "0012-34", "2415-63", "23012", "23112", "44015"])
def test_naca_codes_build_valid_shapes(code):
    af = naca.from_code(code).normalized()
    props = af.properties()
    assert props["max thickness"] == pytest.approx(int(code[-2:] if "-" not in code else code[2:4]) / 100, rel=0.05)
    assert af.x.min() == pytest.approx(0.0, abs=1e-6)
    assert af.x.max() == pytest.approx(1.0, abs=1e-3)


@pytest.mark.parametrize("bad", ["12", "2012", "0000", "63215x"])
def test_bad_naca_codes_are_rejected(bad):
    with pytest.raises(ValueError):
        naca.from_code(bad)


def test_parse_selig_and_lednicer():
    af = naca.naca4("2412")
    selig = "MY AIRFOIL\n" + "\n".join(f"{x:.6f} {y:.6f}" for x, y in zip(af.x, af.y))
    s = library.parse_dat(selig)
    assert s.name == "MY AIRFOIL" and len(s.x) == len(af.x)
    (xu, yu), (xl, yl) = af.surfaces()
    led = (f"LEDNICER TEST\n{len(xu)}. {len(xl)}.\n\n" + "\n".join(f"{x} {y}" for x, y in zip(xu, yu)) + "\n\n"
           + "\n".join(f"{x} {y}" for x, y in zip(xl, yl)))
    l = library.parse_dat(led)
    assert np.allclose(sorted(l.x), sorted(np.concatenate([xu[::-1], xl[1:]])))
    assert l.y[: len(l.y) // 3].mean() > 0     # upper surface comes first (Selig order)


def test_import_copies_file(tmp_path):
    af = naca.naca4("4415")
    path = tmp_path / "mine.dat"
    path.write_text("MINE\n" + "\n".join(f"{x} {y}" for x, y in zip(af.x, af.y)))
    library.import_file(str(path))
    assert (library.imported_dir() / "mine.dat").exists()
    assert any(e.name == "mine" for e in library.Catalog().entries)


def test_gui_smoke():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from windtunnel.gui.app import MainWindow

    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    win.show()
    for i in range(win.tabs.count()):
        win.tabs.setCurrentIndex(i)
        app.processEvents()
        tab = win.tabs.widget(i)
        tab.recompute()
        assert tab.result is not None
    # drag the probe across the airfoil and read the local state
    view = win.tabs.widget(0).panel.view
    view.move_probe_to(-0.8, 0.1)
    upstream = view.probe_state()["speed"]
    view.move_probe_to(0.25, 0.1)
    over = view.probe_state()["speed"]
    assert over > upstream
    # the moving air: streaks exist and move forward as the clock runs
    view._blit()
    before = np.vstack(view._air_core.get_segments())
    view._air_clock += 0.01
    view._blit()
    after = np.vstack(view._air_core.get_segments())
    assert len(before) and len(after) and not np.array_equal(before, after)
    # changing the background or line colouring keeps the probe on screen
    view.background.setCurrentIndex(0)
    view.color_lines.setChecked(True)
    assert np.allclose(view._probe_art.get_xydata()[0], view.probe_xy)
    # right-click locks the probe to its streamline; dragging far away stays on it
    from types import SimpleNamespace
    rclick = SimpleNamespace(inaxes=view.ax, button=3, xdata=0.25, ydata=0.1)
    view._press(rclick)
    locked = view.locked_line
    assert locked is not None
    view.move_probe_to(0.5, -0.8)
    assert view.line_index == locked
    view._press(rclick)
    assert view.locked_line is None
    # free-probe mode traces a streamline through the probe
    view.snap.setChecked(False)
    view.move_probe_to(0.5, 0.3)
    view._release(None)
    assert view.current_line() is not None
    win.close()


def test_view_gizmo_snaps_3d_view():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from windtunnel.gui.widgets import PlotCanvas

    app = QApplication.instance() or QApplication([])
    pc = PlotCanvas(projection="3d", info=["wing_3d"])
    pc.resize(600, 400)
    ax = pc.axes[0]
    ax.view_init(elev=22, azim=-125)
    pc.canvas.draw()
    targets = pc._gizmo._targets
    x, y, _ = next(t for t in targets if t[2] == (90, -90))  # the +Z end: top view
    assert pc._gizmo.click(x, y)
    assert (ax.elev, ax.azim) == (90, -90)
    assert pc._gizmo.click(*targets[0][:2])  # centre dot: back to the first view
    assert (ax.elev, ax.azim) == (22, -125)
    assert not pc._gizmo.click(0, 0)
    # dragging the triad right and up turns the view the way dragging the plot does
    pc._gizmo.drag(10, 10)
    assert ax.azim < -125 and ax.elev < 22
    app.processEvents()


def test_every_graph_has_info_text():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from windtunnel.graph_info import GRAPH_INFO
    from windtunnel.gui.app import MainWindow
    from windtunnel.gui.flow_view import FlowView
    from windtunnel.gui.library_dialog import LibraryDialog
    from windtunnel.gui.widgets import InfoButton, PlotCanvas

    assert all(len(text) > 40 for info in GRAPH_INFO.values() for text in info.values())
    app = QApplication.instance() or QApplication([])
    windows = [MainWindow(), LibraryDialog()]
    shown = set()
    for win in windows:
        graphs = [(w, len(w.axes)) for w in win.findChildren(PlotCanvas)] + [(w, 1) for w in win.findChildren(FlowView)]
        assert graphs
        for graph, n_plots in graphs:
            graph.resize(700, 450)
            graph.canvas.draw()
            buttons = graph.canvas.findChildren(InfoButton)
            assert len(buttons) == n_plots
            for b in buttons:
                assert b.toolTip()
                assert graph.canvas.rect().contains(b.geometry())
                shown.add(b.toolTip())
    assert len(shown) == len(GRAPH_INFO)  # every text is used, and no two kinds of graph share one
    app.processEvents()


def test_folding_search_and_animated_controls():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtCore import QRectF
    from PySide6.QtWidgets import QApplication, QFormLayout, QLabel
    from windtunnel.gui.motion import PillTabBar, Skeleton, SweepButton
    from windtunnel.gui.widgets import Collapsible, ResultsTable

    app = QApplication.instance() or QApplication([])
    # results: only the named sections start open; a heading click opens one, and that survives a refresh
    t = ResultsTable({"Coefficients"})
    rows = [("Flow",), ("Mach number", "0.15"), ("Coefficients",), ("Lift coefficient CL", "0.67")]
    t.set_rows(rows)

    def shown():
        return [t.item(i, 0).text() for i in range(t.rowCount()) if not t.isRowHidden(i) and t.item(i, 0).text()]
    assert shown() == ["▸ Flow", "▾ Coefficients", "Lift coefficient CL"]
    t._toggle(0)
    t.set_rows(rows)
    assert "Mach number" in shown()
    t.filter("LIFT")  # search ignores folding and case
    assert shown() == ["▾ Coefficients", "Lift coefficient CL"]
    t.filter("")
    assert len(shown()) == 4
    # a folded box hides its rows once it is shown, and brings them back when opened
    box = Collapsible("Model", folded=True)
    QFormLayout(box).addRow("Rule", QLabel("Karman-Tsien"))
    box.show()
    app.processEvents()
    assert box.is_folded() and not any(w.isVisible() for w in box.findChildren(QLabel))
    box.set_folded(False)
    assert all(w.isVisible() for w in box.findChildren(QLabel))
    # the sweep button runs the work and ends on a full bar
    b = SweepButton("Compute")
    b.show()
    assert b.run([1, 2, 3], lambda v: v * v) == [1, 4, 9] and b._progress == 1.0
    # the tab pill's leading edge moves ahead of its trailing edge, then it lands on the new tab
    bar = PillTabBar()
    for name in "abc":
        bar.addTab(name)
    bar.resize(300, 30)
    bar.show()
    app.processEvents()
    bar.repaint()
    start = bar.pill()
    bar.setCurrentIndex(2)
    bar._step(0.3)
    mid = bar.pill()
    assert mid.right() - start.right() > mid.left() - start.left()
    bar._step(1.0)
    assert bar.pill() == QRectF(bar.tabRect(2)).adjusted(2, 3, -2, -3)
    # tabs share one width while that fits, and fall back to their own widths when it does not
    bar.setExpanding(False)  # as tab_widget() has it
    bar.setTabText(0, "a much longer label")
    bar.resize(1000, 30)
    assert len({bar.tabRect(i).width() for i in range(3)}) == 1
    bar.resize(bar.tabRect(0).width() * 2, 30)
    assert bar.tabRect(1).width() < bar.tabRect(0).width()
    # the skeleton covers its widget until reveal() sweeps it away
    host = QLabel("content")
    host.resize(200, 100)
    host.show()
    sk = Skeleton(host)
    assert sk.isVisible() and sk.geometry() == host.rect()
    sk.reveal()
    sk._sweep.setCurrentTime(sk._sweep.duration())
    assert sk.isHidden()


def test_headline_numbers_follow_the_table():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])  # noqa: F841
    from windtunnel.gui.widgets import ResultsPanel
    panel = ResultsPanel(headline={"Lift CL": "Lift coefficient CL", "Thrust": "Thrust T"})
    panel.table.set_rows([("Forces",), ("Lift coefficient CL", "0.67149"), ("Thrust T", "1364.2 N")])
    lift, thrust = panel.headline["Lift coefficient CL"], panel.headline["Thrust T"]
    assert lift.text() == "0.671"
    assert thrust.text().startswith("1364.2") and " N" in thrust.text()
