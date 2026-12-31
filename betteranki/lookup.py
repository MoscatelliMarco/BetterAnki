"""Reviewer lookups use an ordinary browser page without Anki's JS bridge."""
import base64
import json
import re
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote_plus, unquote

from anki.utils import strip_html
from aqt import mw
from aqt.qt import (QDesktopServices, QEvent, QHBoxLayout, QKeySequence, QLabel, QLineEdit, QMenu, QPoint, QPushButton,
                    QColor, QPalette, QPainter, QPen,
                    QSizePolicy, Qt, QTimer, QUrl, QVBoxLayout, QWidget)
from PyQt6.QtGui import QImage, QPainterPath, QRegion
from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineScript
from PyQt6.QtWebEngineWidgets import QWebEngineView

from . import sizing

ENGINES = {
    "Google": "https://www.google.com/search?q=",
    "Bing": "https://www.bing.com/search?q=",
    "DuckDuckGo": "https://duckduckgo.com/?q=",
    "Ecosia": "https://www.ecosia.org/search?q=",
    "Yandex": "https://yandex.com/search/?text=",
    "Brave Search": "https://search.brave.com/search?q=",
    "Qwant": "https://www.qwant.com/?q=",
}
CHATS = {
    "ChatGPT": "https://chatgpt.com/",
    "Claude": "https://claude.ai/new",
    "Gemini": "https://gemini.google.com/app",
    "Grok": "https://grok.com/",
    "DeepSeek": "https://chat.deepseek.com/",
    "Copilot": "https://copilot.com/",
    "Muse": "https://muse.ai/",
    "Qwen": "https://chat.qwen.ai/",
}
OPTIONS = {
    "webSearch": (True, False), "engine": tuple(ENGINES),
    "askAI": (True, False),
    **{"also" + name: (name == "ChatGPT", name != "ChatGPT") for name in CHATS},
}
KEYS = {
    f"lookup:{target}:{scope}": [key] if key else []
    for target, key in {"web": "Ctrl+Shift+G", **dict.fromkeys(CHATS, ""),
                        "ChatGPT": "Ctrl+Shift+L"}.items()
    for scope in ("selection", "card")
}


def targets(prefs):
    if prefs["webSearch"]:
        yield "web", prefs["engine"]
    if prefs["askAI"]:
        for name in CHATS:
            if prefs["also" + name]:
                yield name, name


def migrate_keys(saved, former):
    # The former shared shortcut belongs to the provider it used to open.
    for scope in ("selection", "card"):
        default = f"lookup:ChatGPT:{scope}"
        shared = saved.pop(f"lookup:main:{scope}", KEYS[default])
        target = f"lookup:{former}:{scope}"
        if former != "ChatGPT":
            saved.setdefault(default, [])
        specific = saved.get(target, [])
        saved[target] = list(dict.fromkeys([*specific, *shared]))[:2]


def resolve_conflicts(prefs, saved):
    # Reserve ordinary shortcuts first, then web search and providers in CHATS order.
    keys = prefs["keys"]
    owners = {key: name for name, values in keys.items() if not name.startswith("lookup:")
              for key in values}
    changes = []
    for provider, _ in targets(prefs):
        for scope in ("selection", "card"):
            name = f"lookup:{provider}:{scope}"
            kept = []
            for key in keys[name]:
                owner = owners.setdefault(key, name)
                if owner.rsplit(":", 1)[0] == name.rsplit(":", 1)[0]:
                    kept.append(key)
                else:
                    changes.append([name, key, owner])
            if kept != keys[name]:
                saved[name] = kept
    return changes


def shortcut(prefs, key, selection):
    for target, provider in targets(prefs):
        for scope in ("selection", "card"):
            if scope == "selection" and not selection:
                continue
            if key in prefs["keys"][f"lookup:{target}:{scope}"]:
                return provider, selection if scope == "selection" else ""


class Images(HTMLParser):
    """Keep one ordered attachment list across both sides of a card."""
    def __init__(self, folder):
        super().__init__()
        self.folder = Path(folder)
        self.files = []
        self.labels = {}
        self.remaining = 8 * 1024 * 1024

    def add(self, name):
        if not name or Path(name).name != name or "\x00" in name or len(self.files) >= 8:
            return None
        path = self.folder / name
        mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                ".webp": "image/webp"}.get(path.suffix.lower())
        try:
            if not mime or path.is_symlink() or not path.is_file() or path.stat().st_size > self.remaining:
                return None
            data = path.read_bytes()
        except OSError:
            return None
        if not data or len(data) > self.remaining:
            return None
        self.remaining -= len(data)
        self.files.append([mime, base64.b64encode(data).decode()])
        return len(self.files)

    def handle_starttag(self, tag, attrs):
        if tag != "img":
            return
        name = unquote(dict(attrs).get("src") or "")
        if name not in self.labels:
            self.labels[name] = self.add(name)
        index = self.labels[name]
        line, column = self.getpos()
        start = self.lines[line - 1] + column
        self.parts.append(self.html[self.cursor:start])
        if start and self.html[start - 1].isalnum():
            self.parts.append(" ")
        self.parts.append(f"[attach image {index}]" if index else "[image unavailable]")
        self.cursor = start + len(self.get_starttag_text())
        if self.html[self.cursor:self.cursor + 1].isalnum():
            self.parts.append(" ")

    def render(self, html):
        self.reset()
        self.html = html
        self.lines = [0] + [m.end() for m in re.finditer("\n", html)]
        self.parts = []
        self.cursor = 0
        self.feed(html)
        self.close()
        return plain("".join(self.parts) + html[self.cursor:])


def attachments(html, folder):
    images = Images(folder)
    images.render(html)
    return images.files


def plain(html):
    return unescape(strip_html(re.sub(r"(?i)<(?:br|/p|/div|hr)\b[^>]*>", "\n", html))).strip()


def request(provider, selection, card, *, revealed=False, scope="auto", text_only=False):
    if provider in ENGINES:
        query = selection or plain(card.question())
        return ENGINES[provider] + quote_plus(query), "", []
    front = card.question()
    images = Images(mw.col.media.dir())
    render = plain if text_only else images.render
    if scope in ("answer", "both", "question"):
        revealed = scope != "question"
    question = render(front)
    if scope == "answer":
        answer = plain(card.answer()).removeprefix(question).strip()
        if not answer:
            raise ValueError("No answer text is available.")
        return CHATS[provider], "Explain why the answer is correct.\n\n**Answer:**\n" + answer, []
    back = card.answer() if revealed else ""
    prompt = "Explain what the question is asking"
    prompt += " and why the answer is correct." if revealed else " without giving away the answer."
    if selection:
        prompt += f" Focus on the selected text and explain how it fits.\n\n**Selected text:**\n{selection}"
    prompt += f"\n\n**Question:**\n{question}"
    if revealed:
        answer = render(back)
        if question and answer.startswith(question) and answer != question:
            answer = answer[len(question):].strip()
        prompt += f"\n\n**Answer:**\n{answer}"
    if images.files:
        prompt += "\n\nEach [attach image N] refers to the Nth attached image, in upload order."
    return CHATS[provider], prompt, images.files


def menu_binding(prefs, provider, selected):
    scope = "selection" if selected else "card"
    key = "web" if provider in ENGINES else provider
    values = prefs["keys"].get(f"lookup:{key}:{scope}")
    return values[0] if values else ""


def keycaps(menu, bindings, prefs, logos):
    # Overlay mouse-transparent labels so native menu navigation stays intact.
    names = {"Ctrl": "⌘", "Shift": "⇧", "Alt": "⌥", "Meta": "⌃"} if prefs["mac"] else {}
    caps = []
    for action, binding in bindings:
        if not binding:
            continue
        row = QWidget(menu)
        row.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        for part in re.split(r"\+(?=.)", binding):
            cap = QLabel(names.get(part, part))
            cap.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(cap)
        caps.append((action, row))
    if not caps and not logos:
        return
    icons = {}
    for action in logos:
        icon = QLabel(menu)
        icon.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setStyleSheet("background: transparent; padding: 0; border: none")
        icons[action] = icon

    def resize(scale):
        widest = 0
        for _, row in caps:
            row.layout().setSpacing(round(3 * scale))
            row.setStyleSheet(sizing.stylesheet(
                "QLabel {background: rgba(130,130,130,0.15); border: 1px solid "
                "rgba(130,130,130,0.3); border-radius: 4px; padding: 1px 4px;"
                " min-width: 10px; font-size: 12px;}", scale))
            row.adjustSize()
            widest = max(widest, row.width())
        side = round(18 * scale)
        for action, icon in icons.items():
            icon.setFixedSize(side, side)
            scaled = logos[action].scaled(3 * side, 3 * side, Qt.AspectRatioMode.KeepAspectRatio,
                                          Qt.TransformationMode.SmoothTransformation)
            scaled.setDevicePixelRatio(3)
            icon.setPixmap(scaled)
        left = round((37 if icons else 12) * scale)
        padding = round(9 * scale)
        menu.setStyleSheet(menu.styleSheet() + f"QMenu::item {{padding: {padding}px {widest + round(30 * scale)}px "
                           f"{padding}px {left}px;}}")
        menu.adjustSize()
        place()

    def place():
        scale = menu.property("baWindowScale") or 1
        padding = round(9 * scale)
        for action, icon in icons.items():
            rect = menu.actionGeometry(action)
            icon.move(rect.x() + round(10 * scale), rect.y() + (rect.height() - icon.height()) // 2)
            icon.show()
        for action, row in caps:
            rect = menu.actionGeometry(action)
            row.move(rect.right() - row.width() - padding, rect.y() + (rect.height() - row.height()) // 2)
            row.show()
    # Native menu geometry can change between aboutToShow and Show on macOS.
    menu.place_lookup_items = place
    menu.resize_lookup_items = resize
    resize(prefs["uiScale"])


_EDIT_KEYS = {
    Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down,
    Qt.Key.Key_Home, Qt.Key.Key_End, Qt.Key.Key_Backspace, Qt.Key.Key_Delete,
}


def _edit_action(event, *, physical_control=False):
    # On macOS Qt calls physical Control "Meta". Keep Command bindings too.
    alias = None
    if physical_control and event.modifiers() == Qt.KeyboardModifier.MetaModifier:
        alias = {Qt.Key.Key_A: "SelectAll", Qt.Key.Key_C: "Copy", Qt.Key.Key_V: "Paste",
                 Qt.Key.Key_X: "Cut", Qt.Key.Key_Z: "Undo", Qt.Key.Key_Y: "Redo"}.get(event.key())
    elif physical_control and event.modifiers() == (
            Qt.KeyboardModifier.MetaModifier | Qt.KeyboardModifier.ShiftModifier
    ) and event.key() == Qt.Key.Key_Z:
        alias = "Redo"
    for name in ("SelectAll", "Copy", "Paste", "Cut", "Undo", "Redo"):
        if alias == name or event.matches(getattr(QKeySequence.StandardKey, name)):
            return name
    return None


def is_edit_key(event, *, physical_control=False):
    return bool(_edit_action(event, physical_control=physical_control) or event.key() in _EDIT_KEYS)


def browser_edit(browser, event, *, physical_control=False):
    name = _edit_action(event, physical_control=physical_control)
    if name:
        browser.triggerPageAction(getattr(QWebEnginePage.WebAction, name))
        event.accept()
        return True
    return False


class Browser(QWebEngineView):
    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.isWindow():
            return
        # Clip the rendered page itself. A stylesheet only rounds its wrapper.
        w, h = self.width(), self.height()
        r = min(14 * self.zoomFactor(), w / 2, h / 2)
        path = QPainterPath()
        path.moveTo(r, 0)
        path.lineTo(w, 0)
        path.lineTo(w, h-r)
        path.cubicTo(w, h, w, h, w-r, h)
        path.lineTo(r, h)
        path.cubicTo(0, h, 0, h, 0, h-r)
        path.lineTo(0, r)
        path.cubicTo(0, 0, 0, 0, r, 0)
        self.setMask(QRegion(path.toFillPolygon().toPolygon()))

    def createWindow(self, kind):
        # Keep login popups in the same profile.
        popup = Browser(self.page().profile(), self)
        popup.setWindowFlag(Qt.WindowType.Window)
        popup.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        popup.page().windowCloseRequested.connect(popup.close)
        popup.urlChanged.connect(lambda url: popup.setWindowTitle(url.host()))
        popup.resize(560, 720)
        popup.show()
        return popup


class Grip(QWidget):
    def mouseMoveEvent(self, event):
        panel = self.parentWidget()
        panel.preferred = (panel.parentWidget().width() - panel.parentWidget().mapFromGlobal(
            event.globalPosition().toPoint()).x()) / panel.scale
        panel.arrange()


TOOLBAR_HEIGHT = 34


class BrowserButton(QPushButton):
    def __init__(self, name):
        super().__init__()
        self.action_name = name
        self.setAccessibleName(name)
        self.setFixedSize(TOOLBAR_HEIGHT, TOOLBAR_HEIGHT)
        self.setAttribute(Qt.WidgetAttribute.WA_LayoutUsesWidgetRect)

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(self.palette().buttonText().color(), 1.5,
                            Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                            Qt.PenJoinStyle.RoundJoin))
        if not self.isEnabled():
            painter.setOpacity(0.35)
        name = self.action_name
        path = QPainterPath()
        if name == "Reload":
            path.arcMoveTo(-6, -6, 12, 12, -30)
            path.arcTo(-6, -6, 12, 12, -30, -300)
            path.lineTo(5.2, -6.5)
            path.moveTo(5.2, -3)
            path.lineTo(1.7, -3)
        elif name in ("Back", "Forward"):
            direction = 1 if name == "Forward" else -1
            painter.translate(direction * 0.5, 0.0)  # Optical alignment toward the tip.
            path.moveTo(0, 0)
            path.lineTo(direction * 5.5, 5.5)
            path.lineTo(0, 11)
        else:
            path.moveTo(0, 0)
            path.lineTo(10, 10)
            path.moveTo(0, 10)
            path.lineTo(10, 0)
        painter.translate(self.rect().toRectF().center())
        painter.scale(self.width() / TOOLBAR_HEIGHT, self.height() / TOOLBAR_HEIGHT)
        painter.translate(-path.boundingRect().center())
        painter.drawPath(path)
        painter.end()


class AddressBar(QLineEdit):
    def __init__(self, panel):
        super().__init__(panel)
        self.panel = panel
        self.url = QUrl()
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setAccessibleName("Address or search")
        self.setPlaceholderText("Search or enter an address")
        self.returnPressed.connect(self.navigate)

    def display(self, url):
        self.url = url
        if not self.hasFocus():
            self.show_url()
        self.setAccessibleDescription(url.toDisplayString() + "\n" + self.panel.text("Right-click for browser actions"))

    def show_url(self):
        value = self.url.toDisplayString() if self.url.host() else ""
        self.setText(self.fontMetrics().elidedText(value, Qt.TextElideMode.ElideRight,
                                                   max(0, self.width() - 28)))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.alignment() & Qt.AlignmentFlag.AlignHCenter:
            self.show_url()

    def begin_edit(self):
        self.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.setText(self.url.toString())
        QTimer.singleShot(0, self.selectAll)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        if event.reason() != Qt.FocusReason.PopupFocusReason:
            self.begin_edit()

    def mousePressEvent(self, event):
        if self.alignment() & Qt.AlignmentFlag.AlignHCenter:
            self.begin_edit()
        super().mousePressEvent(event)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        if event.reason() != Qt.FocusReason.PopupFocusReason:
            self.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.show_url()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.panel.browser.setFocus()
        else:
            super().keyPressEvent(event)

    def navigate(self):
        value = self.text().strip()
        if not value:
            return
        url = QUrl(value if "://" in value else "https://" + value)
        if url.scheme() not in ("http", "https"):
            self.selectAll()
            return
        if not url.isValid() or not url.host() or (
            "://" not in value and "." not in url.host() and url.host() != "localhost"
        ):
            if not self.panel.engine:
                self.selectAll()
                return
            url = QUrl(ENGINES[self.panel.engine] + quote_plus(value))
        self.panel.browser.setFocus()
        self.panel.open_request(url.toString(), "", [])

    def contextMenuEvent(self, event):
        self.panel.site_menu()


class Panel(QWidget):
    def paintEvent(self, event):
        # Paint even the header and the clipped corners over the reviewer.
        painter = QPainter(self)
        painter.fillRect(self.rect(), self.background)
        painter.end()

    def __init__(self, host, profile, script, prefs, style_menu, labels=None):
        super().__init__(host)
        self.preferred = 490
        self.script = script
        self.serial = 0
        self.request_id = 0
        self.before_change = None
        self.draft_error = ""
        self.prompt_inserted = False
        self.origin = ""
        self.engine = None
        self.previous_drafts = {}
        self.prompt = ""
        self.images = []
        self.browser = Browser(profile, self)
        self.browser.urlChanged.connect(self.location)
        self.browser.loadFinished.connect(self.loaded)
        self.resize_check = QTimer(self)
        self.resize_check.setSingleShot(True)
        self.resize_check.timeout.connect(self.check_resize)
        self.browser.loadStarted.connect(self.resize_check.stop)
        self.timer = QTimer(self)
        self.timer.setInterval(500)
        self.timer.timeout.connect(self.fill)
        self.style_menu = style_menu
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.grip = Grip(self)
        self.grip.setFixedWidth(7)
        self.grip.setCursor(Qt.CursorShape.SplitHCursor)
        self.grip.setStyleSheet("background: transparent; border: none")
        column = QVBoxLayout()
        column.setSpacing(0)
        row.addLayout(column, 1)
        bar = self.bar = QHBoxLayout()
        bar.setContentsMargins(6, 9, 10, 9)
        bar.setSpacing(8)
        column.addLayout(bar)
        self.site = AddressBar(self)
        self.site.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.site.setFixedHeight(TOOLBAR_HEIGHT)
        self.close_button = BrowserButton("Close browser")
        self.close_button.clicked.connect(self.dismiss)
        bar.addWidget(self.close_button)
        bar.addWidget(self.site, 1)
        controls = self.control_layout = QHBoxLayout()
        controls.setSpacing(4)
        bar.addLayout(controls)
        self.controls = {}
        for name in ("Back", "Forward", "Reload"):
            button = BrowserButton(name)
            self.controls[name] = button
            controls.addWidget(button)
        self.image_bar = QWidget()
        strip = QHBoxLayout(self.image_bar)
        strip.setContentsMargins(8, 0, 8, 6)
        strip.setSpacing(3)
        self.image_hint = QLabel()
        strip.addWidget(self.image_hint, 1)
        self.image_buttons = []
        for i in range(8):
            button = QPushButton(str(i + 1))
            button.setFixedSize(26, 26)
            button.clicked.connect(lambda checked=False, index=i: self.copy_image(index))
            self.image_buttons.append(button)
            strip.addWidget(button)
        column.addWidget(self.image_bar)
        self.image_bar.hide()
        self.apply_appearance(prefs, labels)
        self.bind_controls()
        column.addWidget(self.browser, 1)
        host.installEventFilter(self)
        self.browser.installEventFilter(self)

    def copy_image(self, index):
        image = QImage.fromData(base64.b64decode(self.images[index][1]))
        from aqt.utils import tooltip
        if image.isNull():
            tooltip(self.text("Could not read image {n}").format(n=index + 1), parent=self)
            return
        mw.app.clipboard().setImage(image)
        tooltip(self.text("Image {n} copied").format(n=index + 1), parent=self)

    def text(self, key):
        return self.labels.get(key, key)

    def apply_appearance(self, prefs, labels=None):
        scale = self.scale = prefs["uiScale"]
        sizing.scale_web(self.browser, scale)
        self.bar.setContentsMargins(*(round(v * scale) for v in (6, 9, 10, 9)))
        self.bar.setSpacing(round(8 * scale))
        self.control_layout.setSpacing(round(4 * scale))
        side = round(TOOLBAR_HEIGHT * scale)
        self.site.setFixedHeight(side)
        for button in (self.close_button, *self.controls.values()):
            button.setFixedSize(side, side)
        for button in self.image_buttons:
            button.setFixedSize(round(26 * scale), round(26 * scale))
        self.grip.setFixedWidth(round(7 * scale))
        self.labels = labels or {}
        self.site.setAccessibleName(self.text("Address or search"))
        self.site.setPlaceholderText(self.text("Search or enter an address"))
        self.image_hint.setText(self.text("Missing image? Copy"))
        for control in [self.close_button, *self.controls.values()]:
            control.setAccessibleName(self.text(control.action_name))
            control.setToolTip(self.text(control.action_name))
        for n, button in enumerate(self.image_buttons, 1):
            button.setToolTip(self.text("Copy image {n} to paste into chat").format(n=n))
            button.setAccessibleName(self.text("Copy image {n}").format(n=n))
        dark = prefs["dark"]
        if prefs["design"] == "native":
            bg, fg, line, field = (("#2c2c2c", "#fcfcfc", "#484848", "#363636") if dark else
                                   ("#f5f5f5", "#020202", "#c4c4c4", "#ffffff"))
        elif prefs["design"] == "still":
            bg, fg, line, field = (("#181818", "#e2e2e2", "#3e3e3e", "#292929") if dark else
                                   ("#fafafa", "#171717", "#dcdcdc", "#f2f2f2"))
        else:
            bg, fg, line, field = (("#181917", "#d9dad2", "#343632", "#292a27") if dark else
                                   ("#f6f5ee", "#191a18", "#d3d4ca", "#fffef9"))
        for widget in (self.parentWidget(), self):
            palette = widget.palette()
            palette.setColor(QPalette.ColorRole.Window, QColor(bg))
            widget.setPalette(palette)
            widget.setAutoFillBackground(True)
        self.background = QColor(bg)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        # Match the widget behind Chromium to its first frame while the renderer starts.
        self.browser_background = QColor("#1b1c19") if dark and prefs["design"] == "swiss" else self.background
        palette = self.browser.palette()
        for role in (QPalette.ColorRole.Window, QPalette.ColorRole.Base):
            palette.setColor(role, self.browser_background)
        self.browser.setPalette(palette)
        self.browser.setAutoFillBackground(True)
        self.browser.page().setBackgroundColor(self.browser_background)
        hover = "#494a45" if dark else "#bdbdb5"
        if prefs["design"] == "native":
            hover = "#60a5fa" if dark else "#3b82f6"
        elif prefs["design"] == "still":
            hover = "#666666" if dark else "#aaaaaa"
        self.site.setStyleSheet(sizing.stylesheet(f"""
            QLineEdit {{ background: {field}; color: {fg}; border: 1px solid {line};
              border-radius: 11px; font-size: 13px; font-weight: 400; padding: 0 10px; }}
            QLineEdit:hover, QLineEdit:focus {{ border-color: {hover}; }}
        """, scale))
        button_style = f"""
            QPushButton {{ background: {field}; color: {fg}; border: 1px solid {line};
              margin: 0; padding: 0; border-radius: 11px; }}
            QPushButton:hover, QPushButton:focus {{ border-color: {hover}; }}
        """
        self.image_bar.setStyleSheet(sizing.stylesheet(f"QLabel {{ color: {fg}; font-size: 12px; }}", scale))
        for button in (self.close_button, *self.controls.values(), *self.image_buttons):
            button.setStyleSheet(sizing.stylesheet(button_style, scale))
        if self.isVisible():
            self.arrange()

    def bind_controls(self):
        for name, button in self.controls.items():
            action = self.browser.pageAction(getattr(QWebEnginePage.WebAction, name))
            button.clicked.connect(action.trigger)
            button.setEnabled(action.isEnabled())
            action.enabledChanged.connect(button.setEnabled)

    def site_menu(self):
        menu = self.site.createStandardContextMenu()
        menu.addSeparator()
        menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.style_menu(menu)
        history = self.browser.history()
        menu.addAction(self.text("Back"), self.browser.back).setEnabled(history.canGoBack())
        menu.addAction(self.text("Forward"), self.browser.forward).setEnabled(history.canGoForward())
        menu.addAction(self.text("Reload"), self.browser.reload)
        menu.addAction(self.text("Copy URL"), lambda: mw.app.clipboard().setText(self.browser.url().toString()))
        menu.addAction(self.text("Open in default browser"), self.external)
        if self.prompt:
            menu.addSeparator()
            menu.addAction(self.text("Insert draft"), self.start_fill)
            menu.addAction(self.text("Copy prompt"), lambda: mw.app.clipboard().setText(self.prompt))
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        anchor = self.site.mapToGlobal(QPoint(0, self.site.height() + 5))
        menu.setProperty("betterAnkiMenu", True)
        menu.setProperty("betterAnkiAnchor", anchor)
        menu.popup(anchor)

    def eventFilter(self, obj, event):
        if obj is self.browser and event.type() in (QEvent.Type.Move, QEvent.Type.Resize):
            self.align_grip()
            if event.type() == QEvent.Type.Resize and self.prompt and self.prompt_inserted:
                self.resize_check.start(250)
        elif obj is self.parentWidget() and event.type() == QEvent.Type.Resize and not self.isHidden():
            self.arrange()
        return False

    def check_resize(self):
        # Keep the existing serial so user input and sent messages stay protected.
        if self.prompt_inserted and self.prompt and not self.isHidden() and self.checking:
            self.confirmations = self.attempts = 0
            self.fill()

    def arrange(self):
        host = self.parentWidget()
        split = host.width() >= round(820 * self.scale)
        width = round(max(380 * self.scale, min(self.preferred * self.scale, host.width() - 440 * self.scale))) if split else host.width()
        self.grip.setVisible(split)
        host.layout().setContentsMargins(0, 0, width if split else 0, 0)
        self.setGeometry(host.width() - width, 0, width, host.height())
        self.align_grip()
        self.raise_()

    def align_grip(self):
        self.grip.setGeometry(0, self.browser.y(), self.grip.width(), self.browser.height())
        self.grip.raise_()

    def snapshot(self):
        page = self.browser.page()
        url = page.requestedUrl() if page.isLoading() else page.url()
        return (not self.isHidden(), url, self.browser.history().currentItemIndex(), page.scrollPosition())

    def reveal(self):
        if self.isHidden():
            self.arrange()
            self.show()
            self.browser.page().setAudioMuted(False)

    def open_browser(self):
        if self.isHidden() and self.before_change:
            self.before_change("browser_open")
        self.reveal()
        self.site.setFocus()

    def cancel_draft(self):
        self.request_id += 1
        self.timer.stop()
        self.resize_check.stop()
        self.serial += 1
        self.prompt, self.images = "", []
        self.image_bar.hide()

    def dismiss(self, *, remember=True):
        if remember and not self.isHidden() and self.before_change:
            self.before_change("browser_close")
        self.cancel_draft()
        self.hide()
        self.browser.page().setAudioMuted(True)
        self.parentWidget().layout().setContentsMargins(0, 0, 0, 0)
        mw.web.setFocus()

    def reset_page(self):
        page = QWebEnginePage(self.browser.page().profile(), self.browser)
        page.setBackgroundColor(self.browser_background)
        page.setZoomFactor(self.scale)
        self.browser.setPage(page)
        self.bind_controls()
        self.location(QUrl())

    def restore(self, state):
        visible, url, index, position = state
        self.cancel_draft()
        if visible:
            self.reveal()
            self.browser.setFocus()
        else:
            self.dismiss(remember=False)
        history = self.browser.history()
        if url.isEmpty():
            self.reset_page()
        elif self.browser.url() != url or self.browser.page().isLoading() or history.currentItemIndex() != index:
            self.browser.stop()
            item = history.itemAt(index) if 0 <= index < history.count() else None
            if item and item.url() == url and index != history.currentItemIndex():
                history.goToItem(item)
            else:
                self.browser.setUrl(url)
        self.location(url)
        self.browser.page().setAudioMuted(not visible)
        self.restore_scroll = (self.request_id, url, position)
        if self.browser.url() == url and not self.browser.page().isLoading():
            self.apply_scroll()

    def apply_scroll(self):
        saved = getattr(self, "restore_scroll", None)
        if saved and saved[0] == self.request_id and saved[1] == self.browser.url():
            self.restore_scroll = None
            point = saved[2]
            self.browser.page().runJavaScript(f"window.scrollTo({point.x()}, {point.y()})", 1)

    def external(self):
        url = self.browser.url()
        if url.scheme() in ("https", "http"):
            QDesktopServices.openUrl(url)

    def location(self, url):
        self.site.display(url)
        # SPA route changes can happen while the composer is still mounting.
        if url.scheme() != "https" or url.authority() != self.origin:
            self.timer.stop()

    def open_request(self, url, prompt, images):
        if not prompt and self.before_change:
            self.before_change("search")
        self.request_id += 1
        self.draft_error = ""
        self.serial += 1
        self.timer.stop()
        self.resize_check.stop()
        self.prompt_inserted = False
        self.destination = QUrl(url)
        self.origin = self.destination.authority()
        # A reveal can append answer images to the existing tray. Only reload
        # when earlier files have changed or need to be removed.
        compatible = images[:len(self.images)] == self.images
        for i, button in enumerate(self.image_buttons):
            button.setVisible(i < len(images))
        self.image_bar.setVisible(bool(images))
        self.prompt, self.images = prompt, images
        current = self.browser.url()
        if (prompt and compatible and self.isVisible() and not self.browser.page().isLoading()
                and current.scheme() == "https" and current.authority() == self.origin):
            self.browser.setFocus()
            self.start_fill()
            self.fill()
            return
        self.location(self.destination)
        self.reveal()
        self.browser.setFocus()
        self.browser.setUrl(self.destination)

    def loaded(self, ok):
        if ok:
            self.apply_scroll()
        if self.prompt and not self.isHidden():
            self.draft_error = "" if ok else self.text("The chat site could not load. Check the connection and try again.")
        if ok and not self.prompt_inserted and self.prompt and not self.isHidden():
            self.start_fill()

    def start_fill(self):
        self.serial += 1
        self.prompt_inserted = False
        self.attempts = self.confirmations = 0
        self.checking = False
        self.timer.start()

    def fill(self):
        self.timer.stop()
        url = self.browser.url()
        if url.scheme() != "https" or url.authority() != self.origin or not self.prompt:
            return
        self.attempts += 1
        serial = self.serial
        def done(result):
            if serial != self.serial:
                return
            if result == "edited":
                self.prompt_inserted = True
                self.resize_check.stop()
                return
            if result == "occupied":
                self.draft_error = self.text("Existing draft preserved. Open an empty chat and try again.")
                self.site.setAccessibleDescription(self.text("Draft preserved. Open an empty chat or right-click here to copy the prompt."))
            elif result in ("inserted", "matched"):
                self.checking = True
                self.confirmations = self.confirmations + 1 if result == "matched" else 0
                self.prompt_inserted = self.confirmations >= 3
                self.previous_drafts[self.origin] = self.prompt
                if self.confirmations < 3 and self.attempts < 30:
                    self.timer.start()
            elif self.attempts < 30:
                self.timer.start()
            else:
                self.site.setAccessibleDescription(self.text("Right-click for Insert draft or Copy prompt"))
        args = json.dumps(["https://" + self.origin, self.prompt, [] if self.checking else self.images,
                           self.previous_drafts.get(self.origin, ""), serial, self.checking])
        self.browser.page().runJavaScript(f"({self.script})(...{args})", 1, done)


def profile(parent, chat_keys):
    folder = Path(mw.pm.profileFolder()) / "betteranki-browser"
    store = QWebEngineProfile("betteranki", parent)
    script = QWebEngineScript()
    script.setWorldId(QWebEngineScript.ScriptWorldId.ApplicationWorld)
    script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
    script.setSourceCode(chat_keys)
    store.scripts().insert(script)
    store.setPersistentStoragePath(str(folder / "storage"))
    store.setCachePath(str(folder / "cache"))
    store.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies)
    return store
