"""One draggable voice panel, shared across Anki's web views."""

import json
import math
import re
from time import monotonic

from PyQt6.QtCore import QByteArray, QEasingCurve, QPoint, QPropertyAnimation, QRect, QRectF, QSize, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtGui import QTextCharFormat, QTextCursor, QTextDocument, QTextTable, QTextOption, QTextFormat
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..sizing import stylesheet

STATUS_NAMES = {"cancelled": "Cancelled", "done": "Done", "failed": "Failed", "running": "Running", "undone": "Undone"}

ICON_SVGS = {
    "stop": '<rect x="2" y="2" width="12" height="12" rx="2" fill="{c}"/>',
    "cancelled": (
        '<circle cx="8" cy="8" r="6.25" fill="none" stroke="{c}" stroke-width="1.35"/>'
        '<path d="M5 8h6" stroke="{c}" stroke-width="1.35" stroke-linecap="round"/>'
    ),
    "done": (
        '<circle cx="8" cy="8" r="6.25" fill="none" stroke="{c}" stroke-width="1.35"/>'
        '<path d="M5.2 8.2l1.9 1.9 3.7-3.9" fill="none" stroke="{c}" stroke-width="1.35"'
        ' stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "failed": (
        '<circle cx="8" cy="8" r="6.25" fill="none" stroke="{c}" stroke-width="1.35"/>'
        '<path d="M8 4.8v4" fill="none" stroke="{c}" stroke-width="1.4" stroke-linecap="round"/>'
        '<circle cx="8" cy="11.2" r="0.85" fill="{c}"/>'
    ),
    "running": (
        '<circle cx="8" cy="8" r="6.25" fill="none" stroke="{c}" stroke-width="1.35"'
        ' stroke-dasharray="28 11" stroke-linecap="round"/>'
    ),
    "undone": (
        '<path d="M6.2 4.8L3.4 7.6l2.8 2.8" fill="none" stroke="{c}" stroke-width="1.35"'
        ' stroke-linecap="round" stroke-linejoin="round"/>'
        '<path d="M3.8 7.6H9.6a3 3 0 1 1 0 6" fill="none" stroke="{c}" stroke-width="1.35"'
        ' stroke-linecap="round"/>'
    ),
    "web": (
        '<circle cx="8" cy="8" r="6.25" fill="none" stroke="{c}" stroke-width="1.25"/>'
        '<ellipse cx="8" cy="8" rx="2.9" ry="6.25" fill="none" stroke="{c}" stroke-width="1.15"/>'
        '<path d="M2 8h12" fill="none" stroke="{c}" stroke-width="1.15"/>'
    ),
    "chevron_up": (
        '<path d="M4.5 9.8L8 6.3l3.5 3.5" fill="none" stroke="{c}" stroke-width="1.4"'
        ' stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "chevron_right": (
        '<path d="M6.2 4.5L9.8 8l-3.6 3.5" fill="none" stroke="{c}" stroke-width="1.4"'
        ' stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "chevron_down": (
        '<path d="M4.5 6.2L8 9.8l3.5-3.6" fill="none" stroke="{c}" stroke-width="1.4"'
        ' stroke-linecap="round" stroke-linejoin="round"/>'
    ),
}


def render_icon(kind, color, size=14):
    body = ICON_SVGS[kind].format(c=color)
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">{body}</svg>'
    dpr = 2.0
    px = int(size * dpr)
    pixmap = QPixmap(px, px)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(QByteArray(svg.encode("utf-8"))).render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(dpr)
    return pixmap


def icon_label(kind, color, size=14):
    widget = QLabel()
    widget.setPixmap(render_icon(kind, color, size))
    widget.setFixedSize(size, size)
    widget.setAlignment(Qt.AlignmentFlag.AlignCenter)
    widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    return widget


class MicWave(QWidget):
    """Animate a center-weighted wave from the current microphone power."""

    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        self.setFixedSize(74, 20)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.advance)
        self.clear()

    def clear(self):
        self.timer.stop()
        self.power = self.target = self.last_input = 0.0
        self.update()

    def feed(self, rms):
        if not self.isVisible() or self.panel.reduced_motion():
            return
        # Map 16-bit PCM from -60 to 0 dBFS onto VoiceInk's meter range.
        db = 20 * math.log10(max(1, rms) / 32768)
        self.target = max(0, min(1, 1 + db / 60))
        self.last_input = monotonic()
        if not self.timer.isActive():
            self.timer.start()

    def advance(self):
        # Only voiced frames reach the meter. Allow for batched audio callbacks.
        if monotonic() - self.last_input > 0.06:
            self.target = 0
        self.power = 0.6 * self.power + 0.4 * self.target
        if self.power < 0.001 or self.panel.reduced_motion():
            self.clear()
        else:
            self.update()

    def hideEvent(self, event):
        self.clear()
        super().hideEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self.panel.palette_tokens["accent"]))
        painter.scale(self.panel.scale, self.panel.scale)
        width = self.width() / self.panel.scale
        count = 15 if width > 50 else 8
        bar_width = 2.5
        pitch = bar_width + 2
        left = (width - (count - 1) * pitch - bar_width) / 2
        phase = monotonic() * 8
        amplitude = self.power ** 0.7
        for index in range(count):
            wave = (1 + math.sin(phase + index * 0.4)) / 2
            weight = 1 - 0.4 * abs(index - count / 2) / (count // 2)
            height = 4 + 15 * amplitude * wave * weight
            rect = QRectF(left + index * pitch, (20 - height) / 2, bar_width, height)
            painter.drawRoundedRect(rect, bar_width / 2, bar_width / 2)
        painter.end()


class SpinnerLabel(QWidget):
    """Lightweight arc spinner driven by the panel's single animation timer."""

    def __init__(self, panel, color, size=14):
        super().__init__()
        self.panel = panel
        self.color = QColor(color)
        self.spinning = True
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def set_color(self, color):
        self.color = QColor(color)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(self.color, 1.4 * self.panel.scale)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        pad = 2.0 * self.panel.scale
        rect = QRectF(pad, pad, self.width() - pad * 2, self.height() - pad * 2)
        # Both shapes use the same bounds and stroke, including at fractional scales.
        if self.spinning:
            angle = 0 if self.panel.reduced_motion() else self.panel.spinner_angle
            painter.drawArc(rect, -angle * 16, -255 * 16)
        else:
            painter.setBrush(self.color)
            painter.drawEllipse(rect)
        painter.end()


def event_key(event):
    return event.get("id", id(event))


def format_value(value):
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False)


def format_duration(event, lang="en"):
    end = event.get("end")
    start = event.get("time")
    if end is not None and start is not None:
        value = f"{max(0.0, end - start):.2f}"
        if lang == "en":
            return value + "s"
        return value.replace(".", ",") + {"hu": " mp", "de": " Sek."}.get(lang, " s")
    return ""


def label(text="", *, name="", selectable=False, wrap=True):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setWordWrap(wrap)
    widget.setMinimumWidth(0)
    if name:
        widget.setObjectName(name)
    if selectable:
        widget.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return widget


class ElidedLabel(QLabel):
    """Keep the full text accessible while drawing one line at the current width."""

    def __init__(self, text, *, name=""):
        super().__init__(text)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setObjectName(name)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def minimumSizeHint(self):
        return QSize(0, self.sizeHint().height())

    def paintEvent(self, event):
        rect = self.contentsRect()
        text = self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, rect.width())
        painter = QPainter(self)
        painter.setPen(self.palette().windowText().color())
        painter.drawText(rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)


class ReplyDocument(QTextDocument):
    # Model output is untrusted. Do not fetch images or read local files.
    def loadResource(self, kind, url):
        return QByteArray()

    def parse(self, text):
        features = QTextDocument.MarkdownFeature
        self.setMarkdown(text, features.MarkdownDialectGitHub | features.MarkdownNoHTML)


class ReplyView(QTextBrowser):
    def __init__(self, text, width, palette):
        super().__init__()
        self.setObjectName("assistantText")
        self.setOpenLinks(False)
        self.setOpenExternalLinks(False)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        doc = ReplyDocument(self)
        font = self.font()
        font.setPixelSize(round(13 * palette.get("scale", 1)))
        doc.setDefaultFont(font)
        doc.setDocumentMargin(2)
        doc.parse(text)
        shade = QColor(palette["fg"])
        shade.setAlpha(21)
        block = doc.begin()
        while block.isValid():
            fmt = block.blockFormat()
            if fmt.nonBreakableLines() or fmt.hasProperty(QTextFormat.Property.BlockCodeFence):
                cursor = QTextCursor(block)
                fmt.setNonBreakableLines(False)
                fmt.setBackground(shade)
                fmt.setLeftMargin(6)
                fmt.setRightMargin(6)
                if not block.previous().blockFormat().hasProperty(QTextFormat.Property.BlockCodeFence):
                    fmt.setTopMargin(7)
                cursor.setBlockFormat(fmt)
                cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
                code = QTextCharFormat()
                code.setFontFamilies(["Menlo", "Consolas", "monospace"])
                cursor.mergeCharFormat(code)
            block = block.next()
        for table in doc.rootFrame().childFrames():
            if isinstance(table, QTextTable):
                fmt = table.format()
                fmt.setCellPadding(4)
                fmt.setBorderCollapse(True)
                fmt.setBorderBrush(QColor(palette["edge"]))
                table.setFormat(fmt)
                for column in range(table.columns()):
                    cell = table.cellAt(0, column)
                    header = cell.format()
                    header.setBackground(shade)
                    cell.setFormat(header)
        self.setDocument(doc)
        doc.setTextWidth(width - 2)
        height = math.ceil(doc.size().height()) + 3
        if doc.size().width() > width - 2:
            height += self.horizontalScrollBar().sizeHint().height()
        self.setFixedHeight(height)

    def wheelEvent(self, event):
        if event.angleDelta().y():
            event.ignore()  # Scroll the whole trace.
        else:
            super().wheelEvent(event)


def assistant_row(text, width, palette):
    if re.search(r"[\n*_#`~>|\[\]\\]|^ *(?:[-+] |[0-9]+[.)] )", text):
        return ReplyView(text, width, palette)
    row = label(text, name="assistantText", selectable=True)
    row.setContentsMargins(2, 3, 2, 2)
    return row


def button(text, action, hint="", *, name=""):
    widget = QPushButton(text)
    widget.clicked.connect(lambda: action())
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    widget.setAccessibleName(hint or text)
    widget.setToolTip(hint)
    if name:
        widget.setObjectName(name)
    return widget


def scrolling(name="items"):
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    items = QWidget()
    items.setObjectName(name)
    rows = QVBoxLayout(items)
    rows.setContentsMargins(0, 0, 2, 0)
    rows.setSpacing(6)
    rows.setAlignment(Qt.AlignmentFlag.AlignTop)
    scroll.setWidget(items)
    scroll.hide()
    return scroll, rows


def clear(rows):
    while rows.count():
        widget = rows.takeAt(0).widget()
        if widget is not None:
            widget.hide()
            widget.setParent(None)
            widget.deleteLater()


def text_width(widget, text, pixel_size=13):
    font = QFont(widget.font())
    font.setPixelSize(pixel_size)
    return QFontMetrics(font).horizontalAdvance(text) + 10


def build_tool_row(event, *, expanded, on_toggle, palette, on_undo=None, width=280, spinner_host=None):
    """Build a flat trace-style tool row with a vertical connector and inset detail box."""
    px = spinner_host.px if spinner_host else int
    translate = spinner_host.text if spinner_host else str
    status = event.get("status", "running")
    failed = status == "failed"
    tool = event.get("tool", "")
    icon_kind = "web" if tool in ("search", "ask") and not failed else status
    if icon_kind not in ICON_SVGS:
        icon_kind = "done"
    icon_color = palette["error"] if failed else palette["muted"]

    wrapper = QWidget()
    wrapper.setObjectName("traceRow")
    outer = QVBoxLayout(wrapper)
    outer.setContentsMargins(0, 0, 0, 0)
    outer.setSpacing(px(4))

    head_row = QHBoxLayout()
    head_row.setContentsMargins(0, 0, 0, 0)
    head_row.setSpacing(px(4))

    summary = translate("Tool call") + " · " + translate(event.get("label") or tool or "Unknown")
    detail = event.get("detail")
    params = event.get("parameters") or {}
    options = event.get("options") or []
    if status == "cancelled":
        summary = translate("Cancelled") + " · " + summary
    elif failed:
        summary = translate("Failed") + " · " + summary
        if detail:
            summary += " · " + str(detail)
    elif event.get("answered"):
        pass
    elif detail:
        summary += " · " + str(detail)
    elif params:
        first = next(iter(params.values()), "")
        if first:
            summary += " · " + format_value(first)

    toggle = QPushButton()
    toggle.setObjectName("toolHeadFailed" if failed else "toolHead")
    toggle.setCursor(Qt.CursorShape.PointingHandCursor)
    toggle.setAccessibleName(
        f"{translate(STATUS_NAMES.get(status, status))} · {summary}. {translate('Hide parameters' if expanded else 'Show parameters')}"
    )
    toggle.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    toggle.clicked.connect(lambda: on_toggle(event))

    toggle_layout = QHBoxLayout(toggle)
    toggle_layout.setContentsMargins(px(2), px(2), px(2), px(2))
    toggle_layout.setSpacing(px(6))
    lead = (
        SpinnerLabel(spinner_host, icon_color, px(14))
        if status == "running" and spinner_host is not None
        else icon_label(icon_kind, icon_color, px(14))
    )
    lead.setFixedHeight(px(16))
    title = label(summary, name="failure" if failed else "stepText")
    title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    chevron = icon_label("chevron_down" if expanded else "chevron_right", icon_color, px(12))
    chevron.setFixedHeight(px(16))

    extra_buttons_w = px(44) if event.get("canUndo") and on_undo else 0
    title_w = max(px(60), width - px(48) - extra_buttons_w)
    single_w = text_width(title, summary, px(13))
    if "\n" not in summary and single_w <= title_w:
        chosen_w = max(px(16), single_w)
        title.setWordWrap(False)
    else:
        chosen_w = title_w
        title.setWordWrap(True)
    title.setFixedWidth(chosen_w)
    title_h = max(px(16), title.heightForWidth(chosen_w)) if title.wordWrap() else max(px(16), title.sizeHint().height())
    toggle_layout.addWidget(lead, 0, Qt.AlignmentFlag.AlignTop)
    toggle_layout.addWidget(title, 0, Qt.AlignmentFlag.AlignTop)
    toggle_layout.addWidget(chevron, 0, Qt.AlignmentFlag.AlignTop)
    toggle_layout.addStretch(1)
    toggle.setMinimumHeight(title_h + px(4))

    head_row.addWidget(toggle, 1)
    if event.get("canUndo") and on_undo:
        head_row.addWidget(
            button(translate("Undo"), lambda e=event: on_undo(e), name="inlineBtn"),
            0,
            Qt.AlignmentFlag.AlignTop,
        )
    outer.addLayout(head_row)

    if expanded:
        detail_row = QHBoxLayout()
        detail_row.setContentsMargins(px(2), 0, px(2), px(2))
        detail_row.setSpacing(px(6))

        rail_wrap = QWidget()
        rail_wrap.setFixedWidth(px(14))
        rail_layout = QHBoxLayout(rail_wrap)
        rail_layout.setContentsMargins(0, px(1), 0, px(1))
        rail_line = QFrame()
        rail_line.setObjectName("railLine")
        rail_line.setFixedWidth(1)
        rail_layout.addWidget(rail_line, 0, Qt.AlignmentFlag.AlignHCenter)
        detail_row.addWidget(rail_wrap)

        box = QFrame()
        box.setObjectName("toolBoxFailed" if failed else "toolBox")
        box_layout = QVBoxLayout(box)
        box_layout.setContentsMargins(px(10), px(8), px(10), px(8))
        box_layout.setSpacing(px(3))

        box_layout.addWidget(label(translate("Parameters"), name="meta"))
        if params:
            for key, value in params.items():
                box_layout.addWidget(label(f"{key}: {format_value(value)}", name="codeText", selectable=True))
        else:
            box_layout.addWidget(label(translate("No parameters"), name="codeMuted"))

        if options:
            box_layout.addWidget(label(translate("Options"), name="meta"))
            for option in options:
                box_layout.addWidget(label(str(option), name="codeText", selectable=True))

        if detail:
            box_layout.addWidget(label(translate("Error" if failed else "Result"), name="failureMeta" if failed else "meta"))
            box_layout.addWidget(label(str(detail), name="failureCode" if failed else "codeText", selectable=True))

        dur = format_duration(event, spinner_host.lang if spinner_host else "en")
        state_text = translate(STATUS_NAMES.get(status, status)) + (f" · {dur}" if dur else "")
        box_layout.addWidget(label(state_text, name="muted"))

        detail_row.addWidget(box, 1)
        outer.addLayout(detail_row)

    return wrapper


def build_thinking_row(event, *, expanded, on_toggle, palette, width=280, spinner_host=None):
    """Build a collapsible thinking/trace row matching tool call styling."""
    px = spinner_host.px if spinner_host else int
    translate = spinner_host.text if spinner_host else str
    dur = format_duration(event, spinner_host.lang if spinner_host else "en")
    cancelled = bool(event.get("cancelled"))
    running = not dur and not cancelled
    if cancelled:
        icon_kind, summary = "undone", "Thinking cancelled"
    elif dur:
        icon_kind, summary = "done", translate("Thought for {duration}").format(duration=dur)
    else:
        icon_kind, summary = "running", event.get("phase", "Thinking…")

    summary = translate(summary)
    icon_color = palette["muted"]
    wrapper = QWidget()
    wrapper.setObjectName("traceRow")
    outer = QVBoxLayout(wrapper)
    outer.setContentsMargins(0, 0, 0, 0)
    outer.setSpacing(px(4))

    toggle = QPushButton()
    toggle.setObjectName("toolHead")
    toggle.setCursor(Qt.CursorShape.PointingHandCursor)
    toggle.setAccessibleName(f"{summary}. {translate('Hide trace and thinking' if expanded else 'Show trace and thinking')}")
    toggle.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    toggle.clicked.connect(lambda: on_toggle(event))

    toggle_layout = QHBoxLayout(toggle)
    toggle_layout.setContentsMargins(px(2), px(2), px(2), px(2))
    toggle_layout.setSpacing(px(6))
    lead = (
        SpinnerLabel(spinner_host, icon_color, px(14))
        if running and spinner_host is not None
        else icon_label(icon_kind, icon_color, px(14))
    )
    lead.setFixedHeight(px(16))
    title = label(summary, name="mutedStep")
    title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    chevron = icon_label("chevron_down" if expanded else "chevron_right", icon_color, px(12))
    chevron.setFixedHeight(px(16))
    title_w = max(px(60), width - px(48))
    single_w = text_width(title, summary, px(13))
    if "\n" not in summary and single_w <= title_w:
        chosen_w = max(px(16), single_w)
        title.setWordWrap(False)
    else:
        chosen_w = title_w
        title.setWordWrap(True)
    title.setFixedWidth(chosen_w)
    title_h = max(px(16), title.heightForWidth(chosen_w)) if title.wordWrap() else max(px(16), title.sizeHint().height())
    toggle_layout.addWidget(lead, 0, Qt.AlignmentFlag.AlignTop)
    toggle_layout.addWidget(title, 0, Qt.AlignmentFlag.AlignTop)
    toggle_layout.addWidget(chevron, 0, Qt.AlignmentFlag.AlignTop)
    toggle_layout.addStretch(1)
    toggle.setMinimumHeight(title_h + px(4))
    outer.addWidget(toggle)

    if expanded:
        detail_row = QHBoxLayout()
        detail_row.setContentsMargins(px(2), 0, px(2), px(2))
        detail_row.setSpacing(px(6))

        rail_wrap = QWidget()
        rail_wrap.setFixedWidth(px(14))
        rail_layout = QHBoxLayout(rail_wrap)
        rail_layout.setContentsMargins(0, px(1), 0, px(1))
        rail_line = QFrame()
        rail_line.setObjectName("railLine")
        rail_line.setFixedWidth(1)
        rail_layout.addWidget(rail_line, 0, Qt.AlignmentFlag.AlignHCenter)
        detail_row.addWidget(rail_wrap)

        box = QFrame()
        box.setObjectName("toolBox")
        box_layout = QVBoxLayout(box)
        box_layout.setContentsMargins(px(10), px(8), px(10), px(8))
        box_layout.setSpacing(px(3))

        if event.get("model"):
            box_layout.addWidget(label(translate("Model"), name="meta"))
            box_layout.addWidget(label(str(event["model"]), name="codeText", selectable=True))

        steps = event.get("steps") or []
        if steps:
            box_layout.addWidget(label(translate("Trace"), name="meta"))
            for step in steps:
                box_layout.addWidget(label("· " + str(step), name="codeText", selectable=True))

        box_layout.addWidget(label(translate("Thinking"), name="meta"))
        reasoning = event.get("thinking_text")
        if reasoning:
            box_layout.addWidget(label(str(reasoning), name="codeText", selectable=True))
        else:
            fallback = "Waiting for reasoning…" if running else "No reasoning text returned by this model."
            box_layout.addWidget(label(translate(fallback), name="codeMuted"))

        if event.get("result"):
            box_layout.addWidget(label(translate("Result"), name="meta"))
            box_layout.addWidget(label(str(event["result"]), name="codeText", selectable=True))

        state_label = translate("Cancelled" if cancelled else ("Running" if running else "Done"))
        box_layout.addWidget(label(state_label + (f" · {dur}" if dur else ""), name="muted"))

        detail_row.addWidget(box, 1)
        outer.addLayout(detail_row)

    return wrapper


def measure_layout(rows, width, *, keep_width=False):
    widget = rows.parentWidget()
    if widget is not None:
        widget.setFixedWidth(max(1, width))
    rows.invalidate()
    rows.activate()
    height = rows.totalHeightForWidth(max(1, width))
    if height < 0:
        height = rows.sizeHint().height()
    if widget is not None and not keep_width:
        widget.setMinimumWidth(0)
        widget.setMaximumWidth(16777215)
    return max(0, height)


class TraceView:
    """Chronological session trace: user bubbles, steps, tool calls, replies and errors."""

    MAX_ITEMS = 60

    def __init__(self, panel, undo):
        self.panel = panel
        self.undo = undo
        self.entries = []
        self.expanded_ids = set()
        self.scroll, self.rows = scrolling("traceItems")
        self.rows.setContentsMargins(0, 0, 2, 8)
        self.scroll.setAccessibleName("Activity trace")
        self._stick = True
        bar = self.scroll.verticalScrollBar()
        bar.valueChanged.connect(self._track_scroll)
        bar.rangeChanged.connect(self._scroll_bottom)

    def _track_scroll(self, value):
        bar = self.scroll.verticalScrollBar()
        if bar.maximum() <= 0:
            self._stick = True
        else:
            self._stick = bar.maximum() - value <= 16

    def reset(self):
        self.entries.clear()
        self.expanded_ids.clear()
        self._stick = True
        clear(self.rows)
        self.scroll.hide()

    def add(self, event, *, place=True):
        if not any(item is event for item in self.entries):
            self.entries.append(event)
            if len(self.entries) > self.MAX_ITEMS:
                removed = self.entries.pop(0)
                self.expanded_ids.discard(event_key(removed))
        self._stick = True
        self.render(place=place)

    def toggle(self, event):
        key = event_key(event)
        if key in self.expanded_ids:
            self.expanded_ids.discard(key)
        else:
            self.expanded_ids.add(key)
        self._stick = False
        self.render()

    def _scroll_bottom(self):
        if self._stick:
            bar = self.scroll.verticalScrollBar()
            bar.setValue(bar.maximum())

    def render(self, *, place=True):
        if not self.entries:
            clear(self.rows)
            self.scroll.hide()
            if place:
                self.panel.place()
            return
        bar = self.scroll.verticalScrollBar()
        old_val = bar.value()
        stick = self._stick
        width = max(120, self.panel.inner_width() - self.panel.px(10))
        palette = self.panel.palette_tokens
        clear(self.rows)
        for event in self.entries:
            kind = event.get("kind")
            if kind == "tool":
                row = build_tool_row(
                    event,
                    expanded=event_key(event) in self.expanded_ids,
                    on_toggle=self.toggle,
                    palette=palette,
                    on_undo=self.undo,
                    width=width,
                    spinner_host=self.panel,
                )
            elif kind == "thinking":
                row = build_thinking_row(
                    event,
                    expanded=event_key(event) in self.expanded_ids,
                    on_toggle=self.toggle,
                    palette=palette,
                    width=width,
                    spinner_host=self.panel,
                )
                self.rows.addWidget(row)
                row.show()
                if event.get("preview"):
                    preview_lbl = assistant_row(event["preview"], width, palette)
                    self.rows.addWidget(preview_lbl)
                    preview_lbl.show()
                continue
            elif kind == "error":
                row = QWidget()
                row.setObjectName("traceRow")
                line = QHBoxLayout(row)
                line.setContentsMargins(2, 2, 2, 2)
                line.setSpacing(self.panel.px(6))
                icon = icon_label("failed", palette["error"], self.panel.px(14))
                icon.setFixedHeight(self.panel.px(16))
                line.addWidget(icon, 0, Qt.AlignmentFlag.AlignTop)
                line.addWidget(label(str(event.get("text", "")), name="failure", selectable=True), 1)
            elif kind == "user":
                row = QWidget()
                row.setObjectName("traceRow")
                line = QHBoxLayout(row)
                line.setContentsMargins(2, 2, 2, 2)
                line.addStretch(1)
                bubble = QFrame()
                bubble.setObjectName("userBubble")
                bubble_box = QVBoxLayout(bubble)
                bubble_box.setContentsMargins(*[self.panel.px(v) for v in (11, 6, 11, 6)])
                raw_user = str(event.get("text", ""))
                text_lbl = label(raw_user, name="userText")
                max_bw = max(100, int(width * 0.78))
                uw = text_width(text_lbl, raw_user, self.panel.px(13))
                if "\n" not in raw_user and uw <= max_bw:
                    text_lbl.setWordWrap(False)
                    text_lbl.setFixedWidth(uw)
                else:
                    text_lbl.setMaximumWidth(max_bw)
                bubble_box.addWidget(text_lbl)
                line.addWidget(bubble, 0)
            else:
                row = assistant_row(str(event.get("text", "")), width, palette)
            self.rows.addWidget(row)
            row.show()
        self.scroll.show()
        self.rows.activate()
        if place:
            self.panel.place()
        if stick:
            bar.setValue(bar.maximum())
            QTimer.singleShot(0, self._scroll_bottom)
        else:
            bar.setValue(min(old_val, bar.maximum()))
        self.panel._sync_spinner()


class ToolCalls:
    """Keep the session tool log independent of the model's much shorter context."""

    def __init__(self, panel, undo):
        self.panel = panel
        self.undo = undo
        self.entries = []
        self.expanded_ids = set()
        self.scroll, self.rows = scrolling("items")
        self.scroll.setAccessibleName("Tool calls")
        self.visible_count = 20

    def reset(self):
        self.entries.clear()
        self.expanded_ids.clear()
        self.visible_count = 20
        self.panel.expand(False, animate=False)
        clear(self.rows)
        self.panel.update_toggle()

    def add(self, event, *, place=True):
        self.entries.insert(0, event)
        self.scroll.verticalScrollBar().setValue(0)
        self.render(place=place)

    def toggle(self, event):
        key = event_key(event)
        if key in self.expanded_ids:
            self.expanded_ids.discard(key)
        else:
            self.expanded_ids.add(key)
        self.render()

    def more(self):
        self.visible_count += 20
        self.render()

    def render(self, *, place=True):
        self.panel.update_toggle()
        if not self.panel.expanded:
            if place:
                self.panel.place()
            return
        bar = self.scroll.verticalScrollBar()
        old_val = bar.value()
        width = max(120, self.panel.inner_width() - self.panel.px(10))
        palette = self.panel.palette_tokens
        clear(self.rows)
        if not self.entries:
            empty = label(self.panel.text("No tool calls yet."), name="muted")
            empty.setContentsMargins(2, 2, 2, 0)
            self.rows.addWidget(empty)
            empty.show()
        for event in self.entries[: self.visible_count]:
            row = build_tool_row(
                event,
                expanded=event_key(event) in self.expanded_ids,
                on_toggle=self.toggle,
                palette=palette,
                on_undo=self.undo,
                width=width,
                spinner_host=self.panel,
            )
            self.rows.addWidget(row)
            row.show()
        if len(self.entries) > self.visible_count:
            more_btn = button(self.panel.text("Show older calls"), self.more, name="inlineBtn")
            self.rows.addWidget(more_btn)
            more_btn.show()
        self.rows.activate()
        if place:
            self.panel.place()
        bar.setValue(min(old_val, bar.maximum()))
        self.panel._sync_spinner()


class EdgeGrip(QWidget):
    """Subtle side handle to resize the voice panel horizontally."""

    def __init__(self, panel, side):
        super().__init__(panel)
        self.panel = panel
        self.side = side
        self.start = None
        self.setCursor(Qt.CursorShape.SizeHorCursor)
        self.setAccessibleName("Resize voice panel width")

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.panel.slide.stop()
            self.start = (
                event.globalPosition().toPoint().x(),
                self.panel.geometry(),
            )
            event.accept()

    def mouseMoveEvent(self, event):
        if self.start is None:
            return
        start_x, orig = self.start
        dx = event.globalPosition().toPoint().x() - start_x
        parent = self.panel.parentWidget()
        min_w = min(self.panel.px(Panel.MIN_WIDTH), max(1, parent.width() - 24))
        max_w = min(self.panel.px(Panel.MAX_WIDTH), max(min_w, parent.width() - 24))
        if self.side == "right":
            width = max(min_w, min(max_w, parent.width() - orig.x(), orig.width() + dx))
            x = orig.x()
        else:
            right = orig.x() + orig.width()
            width = max(min_w, min(max_w, right, orig.width() - dx))
            x = right - width
        self.panel.custom_width = width / self.panel.scale
        if self.panel.pos_saved is None and self.side == "right":
            self.panel.refresh(animate=False)
            event.accept()
            return
        if self.panel.pos_saved is None:
            below = parent.height() - orig.y() - orig.height()
            self.panel.bottom_pinned = below < min(216, orig.y())
        self.panel.pos_saved = QPoint(x, orig.bottom() + 1 if self.panel.bottom_pinned else orig.y())
        self.panel.refresh(animate=False)
        event.accept()

    def mouseReleaseEvent(self, event):
        if self.start is not None:
            self.start = None
            event.accept()


def still_frame(rect, radius):
    """Approximate layout.css superellipse(1.35) with tangent cubic corners."""
    x, y, right, bottom = rect.getCoords()
    r = min(radius, rect.width() / 2, rect.height() / 2)
    inset = .32 * r
    path = QPainterPath()
    path.moveTo(x + r, y)
    path.lineTo(right - r, y)
    path.cubicTo(right - inset, y, right, y + inset, right, y + r)
    path.lineTo(right, bottom - r)
    path.cubicTo(right, bottom - inset, right - inset, bottom, right - r, bottom)
    path.lineTo(x + r, bottom)
    path.cubicTo(x + inset, bottom, x, bottom - inset, x, bottom - r)
    path.lineTo(x, y + r)
    path.cubicTo(x, y + inset, x + inset, y, x + r, y)
    path.closeSubpath()
    return path


class Panel(QFrame):
    MIN_WIDTH = 260
    MAX_WIDTH = 560
    DEFAULT_WIDTH = 364

    def __init__(self, parent, close, choose, undo, reduced_motion):
        super().__init__(parent)
        # Cocoa composites WebEngine above non-native siblings even when
        # childAt() and QWidget.grab() report the opposite stacking order.
        if QApplication.platformName() == "cocoa":
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            self.setAttribute(Qt.WidgetAttribute.WA_DontCreateNativeAncestors)
            self.setAttribute(Qt.WidgetAttribute.WA_NativeWindow)
        self.lang = "en"
        self.labels = {}
        self.setObjectName("voiceBox")
        self.frame_colors = None
        self.choose = choose
        self.reduced_motion = reduced_motion
        self.drag = self.pos_saved = None
        self.scale = 1.0
        self.custom_width = self.DEFAULT_WIDTH
        self.expanded = self.large_trace = False
        self.bottom_pinned = False
        self.palette_tokens = {"fg": "#252524", "muted": "#6e6e6a", "error": "#b02c24", "edge": "#dadad7", "accent": "#252524"}
        self.spinner_angle = 0
        self._spinner_timer = QTimer(self)
        self._spinner_timer.setInterval(45)
        self._spinner_timer.timeout.connect(self._tick_spinners)
        self.slide = QPropertyAnimation(self, b"geometry", self)
        self.slide.setDuration(190)
        self.slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.slide.finished.connect(self.settled)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        # Lay out at the destination size once. The frame clips the contents
        # while sliding so text and scrollbars do not reflow on every frame.
        self.content = QWidget(self)
        self.content.setObjectName("content")
        self.box = QVBoxLayout(self.content)
        self.box.setContentsMargins(13, 10, 13, 9)
        self.box.setSpacing(6)

        self.header = QWidget()
        self.header.setObjectName("traceRow")
        top = QHBoxLayout(self.header)
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(6)
        self.status = ""
        self.indicator = SpinnerLabel(self, self.palette_tokens["accent"])
        self.state = ElidedLabel("", name="status")
        top.addWidget(self.indicator, 0, Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(self.state, 1)
        top.addSpacing(2)
        self.stop_reply = button("", lambda: self.choose("Stop"), "Stop", name="headerBtn")
        self.stop_reply.setFixedSize(22, 22)
        self.stop_reply.setIconSize(QSize(12, 12))
        self.stop_reply.hide()
        self.wave = MicWave(self)
        top.addWidget(self.wave)
        top.addWidget(self.stop_reply)
        top.addStretch()
        self.resize_trace = button("More", self.toggle_trace_size, "Expand trace", name="headerBtn")
        self.resize_trace.setIconSize(QSize(13, 13))
        self.resize_trace.hide()
        top.addWidget(self.resize_trace)
        top.addStretch()
        self.close_button = button("×", close, "Close voice assistant", name="headerBtn")
        self.close_button.setFixedSize(self.stop_reply.size())
        top.addWidget(self.close_button)
        self.box.addWidget(self.header)

        self.transcript = label(name="preview")
        self.transcript.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.transcript.hide()
        self.box.addWidget(self.transcript)

        self.trace = TraceView(self, undo)
        self.box.addWidget(self.trace.scroll)

        self.scroll, self.rows = scrolling("choiceItems")
        self.scroll.setObjectName("deckMenu")
        self.scroll.setAccessibleName("Deck choices")
        self.rows.setContentsMargins(0, 7, 2, 1)
        self.rows.setSpacing(3)
        self.choice_buttons = {}
        self.choice_base_height = None
        self.slide.valueChanged.connect(self.reveal_choices)
        self.choice_delay = QTimer(self)
        self.choice_delay.setSingleShot(True)
        self.choice_delay.timeout.connect(self.place)
        self.box.addWidget(self.scroll)

        self.toggle = button("", lambda: self.expand(not self.expanded), name="toggle")
        self.toggle.setCheckable(True)
        toggle_row = QHBoxLayout(self.toggle)
        toggle_row.setContentsMargins(0, 11, 2, 5)
        toggle_row.setSpacing(top.spacing())
        self.toggle_icon = QLabel()
        self.toggle_icon.setFixedSize(self.indicator.size())
        self.toggle_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.toggle_icon.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.toggle_label = label("Show tool calls", name="toggleText", wrap=False)
        self.toggle_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        toggle_row.addWidget(self.toggle_icon, 0, Qt.AlignmentFlag.AlignVCenter)
        toggle_row.addWidget(self.toggle_label, 1, Qt.AlignmentFlag.AlignVCenter)
        self.toggle.setFixedHeight(34)
        self.box.addWidget(self.toggle)

        self.calls = ToolCalls(self, undo)
        self.box.addWidget(self.calls.scroll)
        self.left_grip = EdgeGrip(self, "left")
        self.right_grip = EdgeGrip(self, "right")
        self.hide()

    def paintEvent(self, event):
        # A translucent native child skips Qt's automatic stylesheet background.
        if self.frame_colors:
            fill, border, radius, still = self.frame_colors
            painter = QPainter(self)
            if self.testAttribute(Qt.WidgetAttribute.WA_NativeWindow):
                # Clear the native backing store, including the rounded corners.
                painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
                painter.fillRect(self.rect(), Qt.GlobalColor.transparent)
                painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setBrush(fill)
            painter.setPen(QPen(border, 1))
            rect = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
            if still:
                painter.drawPath(still_frame(rect, radius))
            else:
                painter.drawRoundedRect(rect, radius, radius)
            painter.end()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        h = max(1, self.height() - 16)
        self.left_grip.setGeometry(0, 8, 7, h)
        self.right_grip.setGeometry(max(0, self.width() - 7), 8, 7, h)
        self.left_grip.raise_()
        self.right_grip.raise_()

    def attach(self, host):
        if self.parentWidget() is host:
            return
        shown = not self.isHidden()
        self.slide.stop()
        self.drag = None
        self.setParent(host)
        if shown:
            self.refresh(animate=False)
            self.show()
            self.raise_()

    def px(self, value):
        return round(value * self.scale)

    def target_width(self):
        avail = max(1, self.parentWidget().width() - 24)
        min_w = min(self.px(self.MIN_WIDTH), avail)
        max_w = min(self.px(self.MAX_WIDTH), avail)
        return max(min_w, min(max_w, self.px(self.custom_width)))

    def inner_width(self):
        margins = self.box.contentsMargins()
        return max(1, self.target_width() - margins.left() - margins.right())

    def text(self, key):
        return self.labels.get(key, key)

    def set_language(self, lang, labels):
        self.lang, self.labels = lang, labels
        self.state.setText(self.text(self.status))
        for widget, key in ((self.stop_reply, "Stop"), (self.close_button, "Close voice assistant")):
            widget.setToolTip(self.text(key))
            widget.setAccessibleName(self.text(key))
        self.scroll.setAccessibleName(self.text("Deck choices"))
        self.trace.scroll.setAccessibleName(self.text("Activity trace"))
        self.calls.scroll.setAccessibleName(self.text("Tool calls"))
        for grip in (self.left_grip, self.right_grip):
            grip.setAccessibleName(self.text("Resize voice panel width"))
        for control in self.choice_buttons.values():
            if control.property("answer"):
                control.setText(self.text(control.property("answer")))
        self.update_toggle()

    def theme(self, design, dark, accent, *, transparent=False, scale=1.0):
        self.scale = scale
        px = self.px
        self.box.setContentsMargins(px(13), px(10), px(13), px(9))
        self.box.setSpacing(px(6))
        self.header.layout().setSpacing(px(6))
        self.rows.setContentsMargins(0, px(7), px(2), px(1))
        self.rows.setSpacing(px(3))
        self.trace.rows.setContentsMargins(0, 0, px(2), px(8))
        self.trace.rows.setSpacing(px(6))
        self.calls.rows.setSpacing(px(6))
        self.toggle.layout().setSpacing(px(6))
        for button in (self.stop_reply, self.close_button):
            button.setFixedSize(px(22), px(22))
        self.stop_reply.setIconSize(QSize(px(12), px(12)))
        self.resize_trace.setIconSize(QSize(px(13), px(13)))
        self.indicator.setFixedSize(px(14), px(14))
        self.toggle_icon.setFixedSize(self.indicator.size())
        self.wave.setFixedHeight(px(20))
        self.toggle.layout().setContentsMargins(0, px(11), px(2), px(5))
        self.toggle.setFixedHeight(px(34))
        for control in self.choice_buttons.values():
            if control.property("answer"):
                control.setFixedHeight(px(28))

        # Match the Settings surface, its outer line and the lighter internal rules.
        still = design == "still"
        if still:
            bg_hex, fg_hex, edge_hex, edge, muted_css, box_bg = (
                ("#202020", "#e2e2e2", "#3e3e3e", "#2f2f2f", "#9e9e9e", "#292929") if dark else
                ("#ffffff", "#171717", "#dcdcdc", "#e8e8e8", "#6e6e6e", "#f2f2f2")
            )
            bubble_bg = "#333333" if dark else "#e8e8e8"
        elif design == "native":
            # Keep small secondary text legible on Native's raised dark surface.
            bg_hex, fg_hex, edge_hex, edge, muted_css, box_bg = (
                ("#363636", "#fcfcfc", "#484848", "#252525", "#a6a6a6", "#404040") if dark else
                ("#ffffff", "#020202", "#c4c4c4", "#e4e4e4", "#737373", "#eaeaea")
            )
            bubble_bg = box_bg
        else:
            bg_hex, fg_hex, edge_hex, edge, muted_css, box_bg = (
                ("#20211f", "#d9dad2", "#454641", "#343632", "#a1a39b", "#30312e") if dark else
                ("#fffef9", "#191a18", "#c9cac1", "#d3d4ca", "#61625c", "#eaeae2")
            )
            bubble_bg = box_bg
        radius = {"swiss": 10, "still": 16, "native": 12}[design]
        bubble_r = {"swiss": 8, "still": 12, "native": 6}[design]
        box_r = {"swiss": 5, "still": 8, "native": 5}[design]
        error = accent if still else ("#ff7d75" if dark else "#c03028")
        bg_c, fg_c, edge_c, err_c = QColor(bg_hex), QColor(fg_hex), QColor(edge_hex), QColor(error)

        def rgba(color, alpha):
            return f"rgba({color.red()}, {color.green()}, {color.blue()}, {alpha})"

        if transparent:
            bg_c.setAlpha(198)
            edge_c.setAlpha(190)
            edge = rgba(QColor(edge), 190)
            box_bg = rgba(QColor(box_bg), 198)
            bubble_bg = rgba(QColor(bubble_bg), 198)

        self.palette_tokens = {
            "fg": fg_hex,
            "muted": muted_css,
            "error": error,
            "edge": edge_hex,
            "accent": accent,
            "scale": scale,
        }

        number_css = (
            f"background:{box_bg};border-radius:{box_r}px;"
            "min-width:26px;max-width:26px;min-height:26px;max-height:26px"
            if design == "swiss" else f"color:{accent};font-weight:500"
        )
        self.indicator.set_color(error if self.status == "Error" else accent)

        self.frame_colors = (bg_c, edge_c, px(radius), still)
        self.update()
        hover_bg = box_bg
        control_css = muted_css if design == "native" else ("#979797" if dark else "#707070")
        stop_icon = QIcon(render_icon("stop", control_css, px(12)))
        stop_icon.addPixmap(render_icon("stop", fg_hex, px(12)), QIcon.Mode.Active)
        self.stop_reply.setIcon(stop_icon)
        err_box_bg = box_bg if still else rgba(err_c, 28 if dark else 16)
        err_box_edge = rgba(edge_c, edge_c.alpha()) if still else rgba(err_c, 84 if dark else 64)
        thumb = rgba(fg_c, 68 if dark else 56)
        thumb_hover = rgba(fg_c, 122 if dark else 104)
        self.setProperty("panelStyle", "transparent" if transparent else "solid")

        self.setStyleSheet(stylesheet(f"""
            QWidget#content, QWidget#items, QWidget#traceItems, QWidget#choiceItems, QWidget#traceRow {{background:transparent;border:0}}
            QLabel, QPushButton {{color:{fg_hex};font-size:13px;background:transparent;border:none}}
            QLabel#status, QLabel#errorStatus {{color:{accent};font-weight:500}}
            QLabel#errorStatus {{color:{error}}}
            QLabel#stepText {{color:{muted_css};font-size:12.5px}}
            QLabel#mutedStep {{color:{muted_css};font-size:12.5px}}
            QLabel#failure {{color:{error};font-size:12.5px}}
            QLabel#failureMeta {{color:{error};font-size:11px;font-weight:600}}
            QLabel#failureCode {{color:{error};font-size:11px;font-family:'SF Mono','Menlo','Consolas',monospace}}
            QLabel#meta {{color:{muted_css};font-size:10.5px;font-weight:600}}
            QLabel#muted {{color:{muted_css};font-size:11px}}
            QLabel#preview {{color:{muted_css};font-size:12px}}
            QLabel#codeText {{color:{fg_hex};font-size:11px;font-family:'SF Mono','Menlo','Consolas',monospace}}
            QLabel#codeMuted {{color:{muted_css};font-size:11px;font-family:'SF Mono','Menlo','Consolas',monospace}}
            QLabel#userText {{color:{fg_hex};font-size:12.5px}}
            QLabel#assistantText, QTextBrowser#assistantText {{color:{fg_hex};font-size:13px;background:transparent;border:none}}
            QLabel#toggleText, QPushButton#headerBtn {{color:{control_css};font-size:12px;font-weight:400}}
            QFrame#userBubble {{background:{bubble_bg};border:none;border-radius:{bubble_r}px}}
            QFrame#toolBox {{background:{box_bg};border:none;border-radius:{box_r}px}}
            QFrame#toolBoxFailed {{background:{err_box_bg};border:1px solid {err_box_edge};border-radius:{box_r}px}}
            QFrame#railLine {{background:{edge};border:none}}
            QPushButton {{background:transparent;padding:4px 6px;border-radius:6px;text-align:left}}
            QPushButton#headerBtn {{background:transparent;padding:3px;border-radius:{box_r}px;text-align:center}}
            QPushButton#headerBtn:hover {{background:{hover_bg}}}
            QPushButton#headerBtn:hover, QPushButton#headerBtn:focus {{color:{fg_hex}}}
            QPushButton#inlineBtn {{background:transparent;padding:2px 5px;font-size:12px;color:{muted_css}}}
            QPushButton#inlineBtn:hover {{color:{fg_hex};background:{hover_bg}}}
            QPushButton#inlineBtn:focus {{color:{fg_hex}}}
            QPushButton#toolHead, QPushButton#toolHeadFailed {{background:transparent;padding:1px;border-radius:{max(4, box_r - 2)}px}}
            QPushButton#toggle {{background:transparent;border-top:1px solid {edge};border-radius:0;padding:0}}
            QPushButton:hover {{background:{hover_bg}}}
            QPushButton:focus {{background:{hover_bg}}}
            QScrollArea {{background:transparent;border:0}}
            QScrollArea#deckMenu {{border-top:1px solid {edge}}}
            QPushButton#deckRow {{padding:0;border-radius:{box_r}px}}
            QPushButton#deckRow:checked, QPushButton#deckRow:checked:disabled {{background:{bubble_bg};color:{accent}}}
            QLabel#deckNumber {{{number_css}}}
            QPushButton#deckAnswer {{background:{box_bg};text-align:center;border-radius:{box_r}px}}
            QPushButton#deckAnswer:hover {{background:{hover_bg};color:{accent}}}
            QPushButton#deckAnswer:checked, QPushButton#deckAnswer:checked:disabled {{background:{bubble_bg};color:{accent};font-weight:600}}
            QScrollArea > QWidget > QWidget {{background:transparent}}
            QScrollBar:vertical {{background:transparent;width:6px;margin:2px 0;border:none}}
            QScrollBar::handle:vertical {{background:{thumb};border-radius:3px;min-height:22px}}
            QScrollBar::handle:vertical:hover {{background:{thumb_hover}}}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{height:0px;background:transparent;border:none}}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{background:transparent}}
        """, scale))
        self.update_toggle()
        if self.isVisible():
            self.refresh(animate=False)

    def reset(self):
        self.large_trace = False
        self.transcript.clear()
        self.transcript.hide()
        self.choices([], place=False)
        self.trace.reset()
        self.calls.reset()

    def refresh(self, *, animate=True):
        self.trace.render(place=False)
        self.calls.render(place=False)
        self.place(animate=animate)

    def add_trace(self, event, *, place=True):
        if event.get("kind") == "user":
            self.transcript.clear()
            self.transcript.hide()
        self.trace.add(event, place=place)
        if place:
            self.show()

    def update_toggle(self):
        name = self.text("Hide tool calls" if self.expanded else "Show tool calls")
        count = len(self.calls.entries)
        self.toggle_label.setText(name + (f"   ·   {count}" if count else ""))
        self.toggle_icon.setPixmap(
            render_icon("chevron_down" if self.expanded else "chevron_right", self.palette_tokens["muted"], self.px(12))
        )
        self.toggle.setAccessibleName(name)
        self.toggle.setChecked(self.expanded)

    def toggle_trace_size(self):
        self.large_trace = not self.large_trace
        self.place()

    def _active_spinners(self):
        return (s for s in self.findChildren(SpinnerLabel) if s.spinning and s.isVisibleTo(self))

    def _tick_spinners(self):
        if not self.isVisible() or self.reduced_motion():
            self._spinner_timer.stop()
            return
        active = list(self._active_spinners())
        if not active:
            self._spinner_timer.stop()
            return
        self.spinner_angle = (self.spinner_angle + 18) % 360
        for spinner in active:
            spinner.update()

    def _sync_spinner(self):
        if not self.isVisible() or self.reduced_motion():
            self._spinner_timer.stop()
            return
        if any(self._active_spinners()):
            if not self._spinner_timer.isActive():
                self._spinner_timer.start()
        else:
            self._spinner_timer.stop()

    def showEvent(self, event):
        super().showEvent(event)
        self._sync_spinner()

    def hideEvent(self, event):
        self._spinner_timer.stop()
        super().hideEvent(event)

    def update_text(self, status, preview=""):
        self.status = status
        self.wave.setVisible(status in ("Listening", "Transcribing…"))
        err = status == "Error"
        answering = status in ("Thinking…", "Replying…")
        self.stop_reply.setVisible(answering or status in ("Transcribing…", "Loading the model…", "Study statistics…"))
        # While answering, keep Stop beside the status and split spare space between actions.
        self.header.layout().setStretchFactor(self.state, 0 if answering else 1)
        self.indicator.spinning = status.endswith("…")
        self.indicator.set_color(self.palette_tokens["error"] if err else self.palette_tokens["accent"])
        self.state.setText(self.text(status))
        self.state.setObjectName("errorStatus" if err else "status")
        self.state.style().unpolish(self.state)
        self.state.style().polish(self.state)
        self.transcript.setText(preview)
        self.transcript.setToolTip(preview)
        self.transcript.setVisible(bool(preview))
        self.place()
        self.show()
        self._sync_spinner()

    def reveal_choices(self, geometry):
        # Use the frame's animation clock so the footer stays anchored even
        # when the trace changes in the same turn as the deck list.
        if self.choice_base_height is not None:
            self.scroll.setFixedHeight(max(0, geometry.height() - self.choice_base_height))
            self.content.setFixedHeight(geometry.height())

    def choices(self, options, *, place=True, selected=None):
        self.choice_delay.stop()
        if not options and place and not self.scroll.isHidden():
            self.scroll.setEnabled(False)
            if selected in self.choice_buttons:
                chosen = self.choice_buttons[selected]
                chosen.setCheckable(True)
                chosen.setChecked(True)
                accent = self.palette_tokens["accent"]
                for child in chosen.findChildren(QLabel):
                    if child.objectName() not in ("muted", "deckNumber"):
                        child.setStyleSheet(f"color:{accent};font-weight:500")
                self.scroll.ensureWidgetVisible(chosen, 0, 2)
                self.choice_delay.start(240)
            else:
                self.place()
            return
        clear(self.rows)
        self.choice_buttons.clear()
        if not options:
            self.choice_base_height = None
            self.scroll.hide()
            return

        self.scroll.setEnabled(True)
        single = len(options) == 1
        for i, (did, name) in enumerate(options, 1):
            choice = QWidget() if single else button(
                "", lambda value=str(i): self.choose(value), name="deckRow"
            )
            layout = QHBoxLayout(choice)
            padding = self.px(6 if single else 10)
            layout.setContentsMargins(padding, self.px(4), padding, self.px(4))
            layout.setSpacing(self.px(8))
            if not single:
                choice.setAccessibleName(f"{i}. {name}")
                number = label(str(i), name="deckNumber", wrap=False)
                number.setAlignment(Qt.AlignmentFlag.AlignCenter)
                number.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                layout.addWidget(number)
                self.choice_buttons[did] = choice
            path = name.split("::")
            names = QVBoxLayout()
            names.setSpacing(1)
            names.addWidget(ElidedLabel(path.pop()))
            if path:
                names.addWidget(ElidedLabel(" › ".join(path), name="muted"))
            layout.addLayout(names, 1)
            choice.setMinimumHeight(max(self.px(28), layout.sizeHint().height()))
            self.rows.addWidget(choice)
            choice.show()
        answers = QWidget()
        row = QHBoxLayout(answers)
        row.setContentsMargins(0, 0, 0, 0)
        actions = ((options[0][0], "Yes"), ("no", "No")) if single else (("no", "None of those"),)
        for key, answer in actions:
            control = button(self.text(answer), lambda value=answer: self.choose(value), name="deckAnswer")
            control.setProperty("answer", answer)
            control.setFixedHeight(self.px(28))
            row.addWidget(control)
            self.choice_buttons[key] = control
        self.rows.addWidget(answers)
        answers.show()
        self.scroll.show()
        self.scroll.verticalScrollBar().setValue(0)
        self.place(choices_changed=True)

    def expand(self, yes, *, animate=True):
        self.expanded = yes
        self.update_toggle()
        if yes:
            self.calls.render()
        else:
            self.place(animate=animate)

    def settled(self):
        self.choice_base_height = None
        if not self.scroll.isEnabledTo(self) and not self.choice_delay.isActive():
            self.scroll.hide()
            self.choice_buttons.clear()
            clear(self.rows)
        if not self.expanded:
            self.calls.scroll.hide()
            self.content.setFixedHeight(self.height())

    def place(self, *, animate=True, choices_changed=False):
        parent = self.parentWidget()
        width = self.target_width()
        margins = self.box.contentsMargins()
        spacing = self.box.spacing()
        inner_w = max(1, width - margins.left() - margins.right())
        scroll_w = max(1, inner_w - 10)
        self.content.setFixedWidth(width)

        drawer = self.calls.scroll
        if self.expanded:
            drawer.show()

        # Reserve the scrollbar gutter even for short replies. Releasing the measured
        # width between stream updates moves every right-aligned speech bubble.
        trace_full = 0
        if not self.trace.scroll.isHidden():
            trace_width = inner_w - self.trace.scroll.verticalScrollBar().sizeHint().width()
            trace_full = measure_layout(self.trace.rows, trace_width, keep_width=True) + 6
        choices_full = measure_layout(self.rows, scroll_w) + 4 if not self.scroll.isHidden() else 0
        drawer_full = (
            measure_layout(self.calls.rows, scroll_w) + 2 if not drawer.isHidden() else 0
        )

        self.resize_trace.setVisible(not self.trace.scroll.isHidden() and trace_full > self.px(168))
        # Leave room for the status and Stop at the narrowest panel widths.
        self.wave.setFixedWidth(self.px(39 if inner_w < self.px(280) else 74))
        self.resize_trace.setText("" if inner_w < self.px(280) else self.text("Less" if self.large_trace else "More"))
        hint = self.text("Collapse trace" if self.large_trace else "Expand trace")
        self.resize_trace.setAccessibleName(hint)
        self.resize_trace.setToolTip(hint)
        icon = "chevron_up" if self.large_trace else "chevron_down"
        self.resize_trace.setIcon(QIcon(render_icon(icon, self.palette_tokens["muted"], self.px(13))))

        # Partial recognition can alternate between short and long hypotheses.
        # Reserve two lines and share the height cap with the scrolling history.
        preview = not self.transcript.isHidden()
        preview_height = 2 * self.transcript.fontMetrics().lineSpacing() + 2 if preview else 0
        self.transcript.setFixedHeight(preview_height)
        chrome = margins.top() + margins.bottom() + self.header.sizeHint().height() + self.toggle.height()
        chrome += preview_height
        visible_count = 2 + int(preview)
        trace_cap = self.px(316 if self.large_trace else 168)
        if preview:
            trace_cap -= preview_height + spacing
        closing = not self.scroll.isEnabledTo(self) and not self.choice_delay.isActive()
        sections = [
            (self.trace.scroll, min(trace_cap, max(self.px(28), trace_full))),
            (self.scroll, min(self.px(260), max(self.px(28), choices_full))),
            (drawer, min(self.px(216), max(self.px(16), drawer_full))),
        ]
        active = [(w, h) for w, h in sections if not w.isHidden() and not (w is self.scroll and closing)]
        total_items = visible_count + len(active)
        if total_items > 1:
            chrome += spacing * (total_items - 1)

        budget = max(0, parent.height() - chrome - 16)
        for index, (widget, wanted) in enumerate(sorted(active, key=lambda pair: pair[1])):
            size = min(wanted, budget // (len(active) - index))
            widget.setFixedHeight(size)
            budget -= size

        self.box.invalidate()
        self.box.activate()
        full = chrome + sum(w.height() for w, _ in active)
        self.content.setFixedHeight(max(1, full))
        if not self.expanded and not drawer.isHidden():
            full -= drawer.height() + spacing
        height = min(parent.height(), max(1, full))
        if self.pos_saved is None:
            x, y = self.px(28), parent.height() - self.px(28) - height
        else:
            x = self.pos_saved.x()
            y = self.pos_saved.y() - (height if self.bottom_pinned else 0)
        target = QRect(
            max(0, min(x, parent.width() - width)),
            max(0, min(y, parent.height() - height)),
            width,
            height,
        )
        if not self.scroll.isHidden() and (closing or choices_changed or self.choice_base_height is not None):
            self.choice_base_height = height + spacing if closing else height - self.scroll.height()
        if animate and self.slide.state() == QPropertyAnimation.State.Running and self.slide.endValue() == target:
            self.reveal_choices(self.geometry())
            return
        self.slide.stop()
        if (
            animate
            and self.isVisible()
            and not self.reduced_motion()
            and self.drag is None
            and self.geometry() != target
            and parent.rect().contains(self.geometry())
        ):
            self.slide.setStartValue(self.geometry())
            self.slide.setEndValue(target)
            self.slide.start()
            self.reveal_choices(self.geometry())
        else:
            self.setGeometry(target)
            self.settled()
        self.raise_()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.slide.stop()
            self.drag = event.globalPosition().toPoint() - self.pos()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self.drag is not None:
            parent = self.parentWidget()
            point = event.globalPosition().toPoint() - self.drag
            self.move(
                max(0, min(point.x(), parent.width() - self.width())),
                max(0, min(point.y(), parent.height() - self.height())),
            )

    def mouseReleaseEvent(self, event):
        if self.drag is not None:
            self.drag = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            below = self.parentWidget().height() - self.y() - self.height()
            self.bottom_pinned = below < min(216, self.y())
            self.pos_saved = self.pos() + QPoint(0, self.height() if self.bottom_pinned else 0)
            self.place(animate=False)
