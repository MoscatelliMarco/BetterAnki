"""BetterAnki sizes are relative to the user's existing Anki and display scaling."""

from math import ceil
import re

PERCENT = {"xs": 80, "s": 90, "default": 100, "l": 110, "xl": 120}


def resolve_size(current, request):
    sizes = list(PERCENT)
    if request in ("increase", "decrease"):
        step = 1 if request == "increase" else -1
        return sizes[max(0, min(len(sizes) - 1, sizes.index(current) + step))]
    if request not in PERCENT:
        raise ValueError("Choose XS, S, Default, L or XL.")
    return request


def stylesheet(sheet, scale):
    """Scale Qt stylesheet dimensions from the source, preserving one-pixel rules."""
    if scale == 1:
        return sheet

    def dimension(match):
        value = float(match[1])
        return str(max(1, round(value * scale)) if value else 0) + match[2]

    return re.sub(r"(\d+(?:\.\d+)?)(px|pt)\b", dimension, sheet)


def scaled_height(web, height, _old):
    # Anki measures its toolbars in CSS pixels and fixes the Qt widget in logical pixels.
    if height is not None and web.property("baScale") and web.zoomFactor() != 1:
        height = ceil(height * web.zoomFactor())
    return _old(web, height)


def scale_web(web, scale):
    # Preserve a pre-existing view zoom. Never multiply a previous BetterAnki step.
    previous = web.property("baScale") or 1
    if scale == previous:
        return
    web.setProperty("baScale", scale)
    web.setZoomFactor(web.zoomFactor() / previous * scale)


def scale_window(window, scale):
    """Resize Qt-owned content, leaving the user's window bounds and splitter positions alone."""
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QFont
    from PyQt6.QtWidgets import QAbstractButton, QAbstractItemView, QLabel, QMenu, QWidget
    from PyQt6.QtWebEngineWidgets import QWebEngineView

    if isinstance(window, QWebEngineView) or (window.property("baWindowScale") or 1) == scale:
        return
    window.setProperty("baWindowScale", scale)

    def visit(widget):
        if isinstance(widget, QWebEngineView):
            # Anki uses the widget font to generate its system-font-size CSS.
            # Keep that base independent of the enclosing dialog's font.
            if not widget.testAttribute(Qt.WidgetAttribute.WA_SetFont):
                widget.setFont(widget.font())
            return
        if widget.objectName() == "voiceBox" or (widget is not window and hasattr(window, "place_lookup_items")):
            return
        # Capture explicit child overrides before changing their parent's inherited font.
        for child in widget.findChildren(QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly):
            if not child.isWindow():
                visit(child)
        if widget is window or widget.testAttribute(Qt.WidgetAttribute.WA_SetFont):
            base = widget.property("baBaseFont")
            if base is None:
                base = widget.font()
                widget.setProperty("baBaseFont", base)
            font = QFont(base)
            if base.pixelSize() > 0:
                font.setPixelSize(round(base.pixelSize() * scale))
            elif base.pointSizeF() > 0:
                font.setPointSizeF(base.pointSizeF() * scale)
            widget.setFont(font)
        if isinstance(widget, (QAbstractButton, QAbstractItemView)):
            icon = widget.property("baIconSize") or widget.iconSize()
            if icon.isValid():
                widget.setProperty("baIconSize", icon)
                widget.setIconSize(icon * scale)
        if widget is not window:
            for axis in ("Height", "Width"):
                minimum = getattr(widget, "minimum" + axis)()
                if 0 < minimum == getattr(widget, "maximum" + axis)():
                    key = "baFixed" + axis
                    base = widget.property(key) or minimum
                    widget.setProperty(key, base)
                    getattr(widget, "setFixed" + axis)(round(base * scale))
        if layout := widget.layout():
            margins = layout.property("baMargins") or layout.contentsMargins()
            layout.setProperty("baMargins", margins)
            layout.setContentsMargins(margins * scale)
            if layout.spacing() > 0:
                gap = layout.property("baSpacing") or layout.spacing()
                layout.setProperty("baSpacing", gap)
                layout.setSpacing(round(gap * scale))

    visit(window)
    if isinstance(window, QLabel) and window.windowType() == Qt.WindowType.ToolTip:
        # aqt.utils.tooltip builds rich text with fixed table padding and a bottom offset.
        if window.text().startswith("<table cellpadding="):
            window.setText(re.sub(r"^<table cellpadding=\d+", f"<table cellpadding={round(10 * scale)}", window.text()))
        window.adjustSize()
        if parent := window.parentWidget():
            bottom = parent.mapToGlobal(parent.rect().bottomLeft()).y()
            window.move(window.x(), min(window.y(), bottom - window.height()))
    elif isinstance(window, QMenu):
        window.adjustSize()
