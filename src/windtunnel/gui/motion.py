"""Animated controls: a squash-and-stretch toggle, a magnetic button that turns into its own progress bar, a tab bar
whose pill glides edge by edge, a shimmer skeleton that hands over to the content, a popup that grows out of its
button and a search icon that slides open into a field."""
from __future__ import annotations

import math

from PySide6.QtCore import QEasingCurve, QEvent, QEventLoop, QPoint, QPointF, QRectF, QSize, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRegion
from PySide6.QtWidgets import QApplication, QCheckBox, QFrame, QLineEdit, QPushButton, QTabBar, QTabWidget, QWidget


def mix(a: QColor, b: QColor, t: float) -> QColor:
    """Colour t of the way from a to b."""
    return QColor.fromRgbF(*(x + (y - x) * t for x, y in zip(a.getRgbF(), b.getRgbF())))


def ease(t, curve=QEasingCurve.OutCubic):
    """Eased value of t, with t clamped to 0..1."""
    return QEasingCurve(curve).valueForProgress(min(1.0, max(0.0, t)))


def animation(owner, slot, duration, curve=QEasingCurve.OutCubic):
    a = QVariantAnimation(owner)
    a.setDuration(duration)
    a.setEasingCurve(curve)
    a.setStartValue(0.0)
    a.setEndValue(1.0)
    a.valueChanged.connect(slot)
    return a


def run_to(anim, start, end, duration=None):
    """Restart anim from start to end."""
    anim.stop()
    anim.setStartValue(start)
    anim.setEndValue(end)
    if duration is not None:
        anim.setDuration(max(1, int(duration)))
    anim.start()


def keyboard_focus(widget):
    """True when widget has focus that came from the keyboard, so a focus ring is due."""
    return widget.hasFocus() and widget.window().testAttribute(Qt.WA_KeyboardFocusChange)


class Toggle(QCheckBox):
    """Check box drawn as a switch. The knob stretches while it slides, then lands round with a small squash."""
    W, H, KNOB = 34, 18, 12

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self._pos = 0.0  # 0 off, 1 on; overshoots a little on landing
        self._anim = animation(self, self._move, 340, QEasingCurve.OutBack)
        self.toggled.connect(self._slide)

    def _move(self, v):
        self._pos = v
        self.update()

    def _slide(self, on):
        if self.isVisible():
            run_to(self._anim, self._pos, float(on))
        else:
            self._anim.stop()
            self._move(float(on))

    def sizeHint(self):
        fm = self.fontMetrics()
        return QSize(self.W + 12 + fm.horizontalAdvance(self.text()), max(self.H + 4, fm.height() + 4))

    minimumSizeHint = sizeHint

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(0.45)
        pal = self.palette()
        on = min(1.0, max(0.0, self._pos))
        r = self.H / 2
        track = QRectF(2, (self.height() - self.H) / 2, self.W, self.H)
        off = mix(pal.window().color(), pal.windowText().color(), 0.35)
        p.setPen(Qt.NoPen)
        p.setBrush(mix(off, pal.highlight().color(), on))
        p.drawRoundedRect(track, r, r)
        # stretched along the slide in mid-flight; past the end (the overshoot) it squashes against the wall
        s, k = math.sin(math.pi * self._pos), self.KNOB
        w, h = (k * (1 + 0.9 * s), k * (1 - 0.15 * s)) if s > 0 else (k * (1 + 0.45 * s), k * (1 - 0.45 * s))
        cx = track.left() + r + on * (self.W - 2 * r)
        p.setBrush(mix(QColor("white"), pal.highlightedText().color(), on))
        p.drawRoundedRect(QRectF(cx - w / 2, track.center().y() - h / 2, w, h), min(w, h) / 2, min(w, h) / 2)
        if keyboard_focus(self):
            p.setPen(QPen(pal.highlight().color(), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(track.adjusted(-2, -2, 2, 2), r + 2, r + 2)
        p.setPen(pal.windowText().color())
        p.drawText(QRectF(self.W + 10, 0, self.width(), self.height()), Qt.AlignVCenter | Qt.AlignLeft, self.text())


class SweepButton(QPushButton):
    """Prominent accent button for the 'Compute ...' sweeps. It leans toward the cursor, its label further still;
    while a sweep runs (``run``) it becomes the sweep's progress bar, then turns back into a button.
    Once a sweep has run, a settings change relabels it 'Update graphs' until it is run again."""
    PAD = 8  # room around the button to lean into; the cursor pulls it from there already

    def __init__(self, text):
        super().__init__(text)
        self._text, self._ran, self._busy = text, False, False
        self._lean = QPointF()
        self._progress, self._morph = 0.0, 0.0  # morph: 0 button, 1 progress bar
        font = self.font()
        font.setWeight(QFont.DemiBold)
        self.setFont(font)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self._lean_anim = QVariantAnimation(self)
        self._lean_anim.valueChanged.connect(self._set_lean)
        self._morph_anim = animation(self, self._set_morph, 240, QEasingCurve.InOutCubic)

    def ran(self):
        self._ran = True
        self.setText(self._text)

    def settings_changed(self):
        if self._ran:
            self.setText("Update graphs")

    def sizeHint(self):
        fm = self.fontMetrics()
        return QSize(fm.horizontalAdvance(self._text) + 36 + 2 * self.PAD, fm.height() + 16 + 2 * self.PAD)

    minimumSizeHint = sizeHint

    def _body(self):
        return QRectF(self.rect()).adjusted(self.PAD, self.PAD, -self.PAD, -self.PAD)

    def hitButton(self, pos):
        return self._body().contains(QPointF(pos))

    # ---------------------------------------------------------------- magnet
    def _set_lean(self, v):
        self._lean = v
        self.update()

    def mouseMoveEvent(self, e):
        d = e.position() - QPointF(self.rect().center())
        target = QPointF(max(-1.0, min(1.0, d.x() / (self.width() / 2))) * (self.PAD - 2),
                         max(-1.0, min(1.0, d.y() / (self.height() / 2))) * (self.PAD / 2))
        self._lean_anim.setEasingCurve(QEasingCurve.OutCubic)
        run_to(self._lean_anim, self._lean, target, 140)
        super().mouseMoveEvent(e)

    def leaveEvent(self, e):
        self._lean_anim.setEasingCurve(QEasingCurve.OutBack)
        run_to(self._lean_anim, self._lean, QPointF(), 480)
        super().leaveEvent(e)

    # ---------------------------------------------------------------- progress
    def _set_morph(self, v):
        self._morph = v
        self.update()

    def run(self, values, fn):
        """Return [fn(v) for v in values], showing the progress on the button meanwhile."""
        values = list(values)
        out = []
        self._busy, self._progress = True, 0.0
        loop = QEventLoop()
        self._morph_anim.finished.connect(loop.quit)
        run_to(self._morph_anim, self._morph, 1.0)
        loop.exec(QEventLoop.ExcludeUserInputEvents)  # let the button become the bar before the work starts
        self._morph_anim.finished.disconnect(loop.quit)
        try:
            for i, v in enumerate(values):
                out.append(fn(v))
                self._progress = (i + 1) / len(values)
                self.update()
                QApplication.processEvents(QEventLoop.ExcludeUserInputEvents)
        finally:
            self._busy = False
            self._progress = 1.0
            run_to(self._morph_anim, self._morph, 0.0, 420)  # a full bar is the button's own colour: it just turns back
        return out

    def mousePressEvent(self, e):
        if not self._busy:
            super().mousePressEvent(e)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = self.palette()
        m = self._morph
        body = self._body().translated(self._lean)
        body.adjust(0, body.height() * 0.22 * m, 0, -body.height() * 0.22 * m)  # the bar is slimmer
        r = body.height() / 2
        shape = QPainterPath()
        shape.addRoundedRect(body, r, r)
        accent = pal.highlight().color()
        if m == 0 and self.isDown():
            accent = accent.darker(115)
        elif m == 0 and self.underMouse():
            accent = accent.lighter(112)
        track = mix(pal.window().color(), pal.windowText().color(), 0.18)
        p.setPen(Qt.NoPen)
        glow = QColor(accent)
        glow.setAlpha(14)
        p.setBrush(glow)
        for d in range(1, self.PAD):
            p.drawRoundedRect(body.adjusted(-d, -d, d, d), r + d, r + d)
        p.fillPath(shape, mix(accent, track, m))
        p.setClipPath(shape)
        fill = QRectF(body.left(), body.top(), body.width() * self._progress * (m > 0), body.height())
        p.fillRect(fill, accent)
        # the label leans further than the button; it cross-fades to the progress text and back
        text_box = body.translated(self._lean * 0.7)
        label = self.text() if m < 0.5 else f"Computing…  {round(self._progress * 100)} %"
        p.setOpacity(abs(1 - 2 * m))
        on_accent = pal.highlightedText().color()
        # as a bar, the text changes colour where the fill passes under it
        parts = [(body, on_accent)] if m < 0.5 else [
            (fill, on_accent), (QRectF(fill.right(), body.top(), body.right() - fill.right(), body.height()), pal.text().color())]
        for clip, colour in parts:
            p.setClipRect(clip)
            p.setPen(colour)
            p.drawText(text_box, Qt.AlignCenter, label)
        p.setClipping(False)
        p.setOpacity(1)
        if keyboard_focus(self):
            p.setPen(QPen(pal.text().color(), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(body.adjusted(-3, -3, 3, 3), r + 3, r + 3)


class PillTabBar(QTabBar):
    """Tab bar with a pill behind the current tab. On a switch the pill's leading edge sets off first and its
    trailing edge catches up, so it stretches toward the new tab and then contracts onto it.
    ``primary``: the solid pill of the window's main tabs, instead of a faint one."""

    def __init__(self, primary=False, parent=None):
        super().__init__(parent)
        self._primary = primary
        self._from = self._shown = None
        self._t = 1.0
        self._anim = animation(self, self._step, 460, QEasingCurve.Linear)
        self.currentChanged.connect(self._glide)
        self.setDrawBase(False)
        self.setStyleSheet(
            f"QTabBar::tab {{ background: transparent; border: none; margin: 3px 2px;"
            f" padding: {'9px 18px' if primary else '6px 14px'}; }}"
            f" QTabBar::tab:!selected {{ color: palette({'window-text' if primary else 'placeholder-text'}); }}"
            f" QTabBar::tab:selected {{ color: palette({'window' if primary else 'window-text'}); }}"
            " QTabBar::tab:hover:!selected { background: rgba(128, 128, 128, 40); border-radius: 14px; }")

    def tabSizeHint(self, index):
        """Every tab as wide as the widest, so they are evenly spaced; sub-tabs too many for that keep their own widths."""
        size = super().tabSizeHint(index)
        widest = max(super(PillTabBar, self).tabSizeHint(i).width() for i in range(self.count()))
        if self._primary or widest * self.count() <= self.width():
            size.setWidth(widest)
        return size

    def _step(self, t):
        self._t = t
        self.update()

    def _glide(self, _index):
        self._from = self._shown
        if self._from is not None and self.isVisible():
            run_to(self._anim, 0.0, 1.0)
        else:
            self._t = 1.0

    def pill(self):
        i = self.currentIndex()
        if i < 0:
            return None
        to = QRectF(self.tabRect(i)).adjusted(2, 3, -2, -3)
        f = self._from
        if f is None or self._t >= 1:
            return to
        forward = to.center().x() >= f.center().x()
        lead, trail = ease(self._t / 0.55), ease((self._t - 0.3) / 0.7)
        left = f.left() + (to.left() - f.left()) * (trail if forward else lead)
        right = f.right() + (to.right() - f.right()) * (lead if forward else trail)
        return QRectF(QPointF(left, to.top()), QPointF(right, to.bottom()))

    def paintEvent(self, e):
        pill = self._shown = self.pill()
        if pill is not None:
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            c = QColor(self.palette().windowText().color())
            if not self._primary:
                c.setAlpha(34)
            p.setBrush(c)
            p.drawRoundedRect(pill, pill.height() / 2, pill.height() / 2)
            p.end()
        super().paintEvent(e)


def tab_widget(primary=False) -> QTabWidget:
    """Tab widget with a PillTabBar; the window's ``primary`` tabs sit in the middle of its top bar."""
    t = QTabWidget()
    t.setTabBar(PillTabBar(primary))
    if primary:
        t.setStyleSheet("QTabWidget::tab-bar { alignment: center; }")
    t.setDocumentMode(True)
    t.tabBar().setDrawBase(False)  # document mode turns the base on, and it would paint over the pill
    t.tabBar().setExpanding(False)
    return t


class Skeleton(QWidget):
    """Grey placeholder bars with a passing shimmer, laid over a widget that has nothing to show yet.
    ``reveal()`` sends the shimmer across once more and the content appears behind it, so there is no hard swap."""
    BAND = 110

    def __init__(self, target):
        super().__init__(target)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._phase, self._edge = 0.0, None  # edge: x of the reveal, None while the skeleton covers everything
        self._loop = animation(self, self._set_phase, 1300, QEasingCurve.InOutSine)
        self._loop.setLoopCount(-1)
        self._sweep = QVariantAnimation(self)
        self._sweep.setDuration(700)
        self._sweep.setEasingCurve(QEasingCurve.InOutQuad)
        self._sweep.valueChanged.connect(self._set_edge)
        self._sweep.finished.connect(self.hide)
        target.installEventFilter(self)
        self.hold()

    def eventFilter(self, obj, e):
        if e.type() == QEvent.Resize:
            self.setGeometry(obj.rect())
        return False

    def _set_phase(self, v):
        self._phase = v
        self.update()

    def _set_edge(self, v):
        self._edge = v
        self.update()

    def hold(self):
        """Cover the target with the shimmering skeleton until the next reveal()."""
        self._sweep.stop()
        self._edge = None
        self.setGeometry(self.parentWidget().rect())
        self.raise_()
        self.show()
        self._loop.start()

    def reveal(self):
        if self.isHidden() or self._edge is not None:
            return
        self._loop.stop()
        run_to(self._sweep, -self.BAND / 2, self.width() + self.BAND / 2)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = self.palette()
        w, h = self.width(), self.height()
        x = self._edge if self._edge is not None else -self.BAND / 2 + self._phase * (w + self.BAND)
        if self._edge is not None:
            p.setClipRect(QRectF(QPointF(x, 0), QPointF(w, h)))  # behind the band the real content already shows
        p.setPen(Qt.NoPen)
        p.setBrush(pal.base())
        p.drawRoundedRect(self.rect(), 10, 10)
        p.setBrush(mix(pal.base().color(), pal.text().color(), 0.13))
        step, col = self.fontMetrics().height() + 12, w * 0.5
        for i, y in enumerate(range(8, h - step // 2, step)):
            if i % 6 == 0:  # a section heading
                p.drawRoundedRect(QRectF(10, y + 5, col * 0.55, step - 12), 4, 4)
                continue
            p.drawRoundedRect(QRectF(20, y + 6, (col - 30) * (0.5 + 0.05 * (i * 7 % 9)), step - 14), 4, 4)
            p.drawRoundedRect(QRectF(col + 10, y + 6, (w - col - 24) * (0.3 + 0.06 * (i * 5 % 9)), step - 14), 4, 4)
        p.setClipping(False)
        glow = QLinearGradient(x - self.BAND / 2, 0, x + self.BAND / 2, 0)
        for at, alpha in ((0, 0), (0.5, 70), (1, 0)):
            c = QColor(pal.highlight().color())
            c.setAlpha(alpha)
            glow.setColorAt(at, c)
        p.fillRect(QRectF(x - self.BAND / 2, 0, self.BAND, h), glow)


class OriginMenu(QFrame):
    """Popup panel that grows out of the button that opens it, instead of appearing from nowhere.
    Give it a layout with the controls; the button's clicks open it."""

    def __init__(self, button):
        super().__init__(button, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.button = button
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_NoMouseReplay)  # the click on the button that closes the menu does not reopen it
        self._origin = QRectF()
        self._grow = animation(self, self._step, 260)
        button.clicked.connect(self.popup)

    def popup(self):
        b = self.button
        size = self.sizeHint()
        screen = b.screen().availableGeometry()
        corner = b.mapToGlobal(QPoint(b.width() - size.width(), b.height() + 4))  # right edges line up
        x = min(max(corner.x(), screen.left()), screen.right() - size.width())
        y = corner.y() if corner.y() + size.height() <= screen.bottom() else b.mapToGlobal(QPoint(0, 0)).y() - size.height() - 4
        self.setGeometry(x, y, size.width(), size.height())
        top_left = b.mapToGlobal(QPoint(0, 0))
        self._origin = QRectF(top_left.x() - x, top_left.y() - y, b.width(), b.height())  # the button, in our coordinates
        self._step(0.0)
        self.show()
        self.focusNextChild()
        self._grow.start()

    def _step(self, t):
        o, full = self._origin, QRectF(self.rect())
        grown = QRectF(QPointF(o.left() + (full.left() - o.left()) * t, o.top() + (full.top() - o.top()) * t),
                       QPointF(o.right() + (full.right() - o.right()) * t, o.bottom() + (full.bottom() - o.bottom()) * t))
        shown = grown.intersected(full).toAlignedRect()
        self.setWindowOpacity(0.2 + 0.8 * t)
        if t >= 1:
            self.clearMask()
        else:  # an empty region would mean no mask at all, so keep at least a pixel
            self.setMask(QRegion(shown if not shown.isEmpty() else shown.adjusted(0, 0, 1, 1)))

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = self.palette()
        p.setPen(QPen(mix(pal.window().color(), pal.windowText().color(), 0.25), 1))
        p.setBrush(pal.window())
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 14, 14)


class SearchExpand(QLineEdit):
    """Magnifier button that grows leftward into a search field, the icon sliding along with the field's left
    edge. Escape, or leaving it empty, shrinks it back."""
    SIZE = 28

    def __init__(self, hint, width=200, parent=None):
        super().__init__(parent)
        self._hint, self._full, self._t = hint, width, 0.0
        self._anim = animation(self, self._step, 1, QEasingCurve.Linear)
        self.setFixedSize(self.SIZE, self.SIZE)
        self.setClearButtonEnabled(True)
        self.setAccessibleName(hint)
        self.setToolTip(hint)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet(f"QLineEdit {{ border: 1px solid rgba(128, 128, 128, 90); border-radius: {self.SIZE // 2}px;"
                           f" background: rgba(128, 128, 128, 30); padding: 0 4px 0 {self.SIZE - 6}px; min-height: {self.SIZE - 2}px; }}"
                           " QLineEdit:focus { border-color: palette(highlight); }")

    def _open(self, opening):
        end = 1.0 if opening else 0.0
        run_to(self._anim, self._t, end, 420 * abs(end - self._t))
        self.setCursor(Qt.IBeamCursor if opening else Qt.PointingHandCursor)

    def _step(self, t):
        self._t = t
        self.setFixedWidth(round(self.SIZE + (self._full - self.SIZE) * ease(t)))
        self.setPlaceholderText(self._hint if t >= 0.99 else "")
        self.update()

    def focusInEvent(self, e):
        super().focusInEvent(e)
        self._open(True)

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        if not self.text():
            self._open(False)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.clear()
            self.clearFocus()
        else:
            super().keyPressEvent(e)

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(self.palette().placeholderText().color(), 1.6))
        p.translate(self.SIZE / 2, self.height() / 2)  # pinned to the left edge, so it slides as the field grows
        p.drawEllipse(QPointF(-1.5, -1.5), 4.5, 4.5)
        p.drawLine(QPointF(1.8, 1.8), QPointF(5.5, 5.5))
