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
from PyQt6.QtGui import QPainterPath, QRegion
from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
from PyQt6.QtWebEngineWidgets import QWebEngineView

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
    def __init__(self):
        super().__init__()
        self.sources = {}

    def handle_starttag(self, tag, attrs):
        if tag == "img" and (src := dict(attrs).get("src")):
            self.sources[unquote(src)] = None


def attachments(html, folder):
    images = Images()
    images.feed(html)
    result = []
    remaining = 8 * 1024 * 1024
    for name in images.sources:
        if not name or Path(name).name != name or "\x00" in name:
            continue
        path = Path(folder) / name
        mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                ".webp": "image/webp"}.get(path.suffix.lower())
        try:
            if not mime or path.is_symlink() or not path.is_file() or path.stat().st_size > remaining:
                continue
            data = path.read_bytes()
        except OSError:
            continue
        remaining -= len(data)
        result.append([mime, base64.b64encode(data).decode()])
        if len(result) == 8:
            break
    return result


def plain(html):
    return unescape(strip_html(re.sub(r"(?i)<(?:br|/p|/div|hr)\b[^>]*>", "\n", html))).strip()


def request(provider, selection, card, *, revealed=False):
    if provider in ENGINES:
        query = selection or plain(card.question())
        return ENGINES[provider] + quote_plus(query), "", []
    front = card.question()
    question = plain(front)
    back = card.answer() if revealed else ""
    prompt = "Explain what the question is asking"
    prompt += " and why the answer is correct." if revealed else " without giving away the answer."
    if selection:
        prompt += f" Focus on the selected text and explain how it fits.\n\n**Selected text:**\n{selection}"
    prompt += f"\n\n**Question:**\n{question}"
    if revealed:
        answer = plain(back)
        if question and answer.startswith(question) and answer != question:
            answer = answer[len(question):].strip()
        prompt += f"\n\n**Answer:**\n{answer}"
    return CHATS[provider], prompt, attachments(front + back, mw.col.media.dir())


def menu_binding(prefs, provider, selected):
    scope = "selection" if selected else "card"
    key = "web" if provider in ENGINES else provider
    values = prefs["keys"].get(f"lookup:{key}:{scope}")
    return values[0] if values else ""


def keycaps(menu, bindings, prefs, logos):
    # Overlay mouse-transparent labels so native menu navigation stays intact.
    names = {"Ctrl": "⌘", "Shift": "⇧", "Alt": "⌥", "Meta": "⌃"} if prefs["mac"] else {}
    caps = []
    widest = 0
    for action, binding in bindings:
        if not binding:
            continue
        row = QWidget(menu)
        row.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(3)
        for part in re.split(r"\+(?=.)", binding):
            cap = QLabel(names.get(part, part))
            cap.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cap.setStyleSheet("QLabel {background: rgba(130,130,130,0.15); border: 1px solid "
                              "rgba(130,130,130,0.3); border-radius: 4px; padding: 1px 4px;"
                              " min-width: 10px; font-size: 12px;}")
            layout.addWidget(cap)
        row.adjustSize()
        widest = max(widest, row.width())
        caps.append((action, row))
    if not caps and not logos:
        return
    icons = {}
    for action, pixmap in logos.items():
        icon = QLabel(menu)
        icon.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        icon.setFixedSize(18, 18)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setStyleSheet("background: transparent; padding: 0; border: none")
        scaled = pixmap.scaled(54, 54, Qt.AspectRatioMode.KeepAspectRatio,
                               Qt.TransformationMode.SmoothTransformation)
        scaled.setDevicePixelRatio(3)
        icon.setPixmap(scaled)
        icons[action] = icon
    left = 37 if icons else 12
    menu.setStyleSheet(menu.styleSheet() + f"QMenu::item {{padding: 9px {widest + 30}px 9px {left}px;}}")

    def place():
        for action, icon in icons.items():
            rect = menu.actionGeometry(action)
            icon.move(rect.x() + 10, rect.y() + (rect.height() - icon.height()) // 2)
            icon.show()
        for action, row in caps:
            rect = menu.actionGeometry(action)
            row.move(rect.right() - row.width() - 9, rect.y() + (rect.height() - row.height()) // 2)
            row.show()
    # Native menu geometry can change between aboutToShow and Show on macOS.
    menu.place_lookup_items = place


def browser_edit(browser, event):
    for name in ("SelectAll", "Copy", "Paste", "Cut", "Undo", "Redo"):
        if event.matches(getattr(QKeySequence.StandardKey, name)):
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
        r = min(14, w / 2, h / 2)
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
        panel.preferred = panel.parentWidget().width() - panel.parentWidget().mapFromGlobal(
            event.globalPosition().toPoint()).x()
        panel.arrange()


TOOLBAR_HEIGHT = 34


class BrowserButton(QPushButton):
    def __init__(self, name):
        super().__init__()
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
        name = self.accessibleName()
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
        painter.translate(self.rect().toRectF().center() - path.boundingRect().center())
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
        self.setAccessibleDescription(url.toDisplayString() + "\nRight-click for browser actions")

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

    def __init__(self, host, profile, script, prefs, style_menu):
        super().__init__(host)
        self.preferred = 490
        self.script = script
        self.serial = 0
        self.prompt_inserted = False
        self.engine = None
        self.previous_drafts = {}
        self.prompt = ""
        self.images = []
        self.browser = Browser(profile, self)
        self.browser.urlChanged.connect(self.location)
        self.browser.loadFinished.connect(self.loaded)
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
        bar = QHBoxLayout()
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
        controls = QHBoxLayout()
        controls.setSpacing(4)
        bar.addLayout(controls)
        self.controls = {}
        for name in ("Back", "Forward", "Reload"):
            button = BrowserButton(name)
            self.controls[name] = button
            controls.addWidget(button)
        self.apply_appearance(prefs)
        self.bind_controls()
        column.addWidget(self.browser, 1)
        host.installEventFilter(self)
        self.browser.installEventFilter(self)

    def apply_appearance(self, prefs):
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
        self.site.setStyleSheet(f"""
            QLineEdit {{ background: {field}; color: {fg}; border: 1px solid {line};
              border-radius: 11px; font-size: 13px; font-weight: 400; padding: 0 10px; }}
            QLineEdit:hover, QLineEdit:focus {{ border-color: {hover}; }}
        """)
        button_style = f"""
            QPushButton {{ background: {field}; color: {fg}; border: 1px solid {line};
              margin: 0; padding: 0; border-radius: 11px; }}
            QPushButton:hover, QPushButton:focus {{ border-color: {hover}; }}
        """
        for button in (self.close_button, *self.controls.values()):
            button.setStyleSheet(button_style)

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
        menu.addAction("Back", self.browser.back).setEnabled(history.canGoBack())
        menu.addAction("Forward", self.browser.forward).setEnabled(history.canGoForward())
        menu.addAction("Reload", self.browser.reload)
        menu.addAction("Copy URL", lambda: mw.app.clipboard().setText(self.browser.url().toString()))
        menu.addAction("Open in default browser", self.external)
        if self.prompt:
            menu.addSeparator()
            menu.addAction("Insert draft", self.start_fill)
            menu.addAction("Copy prompt", lambda: mw.app.clipboard().setText(self.prompt))
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        anchor = self.site.mapToGlobal(QPoint(0, self.site.height() + 5))
        menu.setProperty("betterAnkiMenu", True)
        menu.setProperty("betterAnkiAnchor", anchor)
        menu.popup(anchor)

    def eventFilter(self, obj, event):
        if obj is self.browser and event.type() in (QEvent.Type.Move, QEvent.Type.Resize):
            self.align_grip()
        elif obj is self.parentWidget() and event.type() == QEvent.Type.Resize and not self.isHidden():
            self.arrange()
        return False

    def arrange(self):
        host = self.parentWidget()
        split = host.width() >= 820
        width = max(380, min(self.preferred, host.width() - 440)) if split else host.width()
        self.grip.setVisible(split)
        host.layout().setContentsMargins(0, 0, width if split else 0, 0)
        self.setGeometry(host.width() - width, 0, width, host.height())
        self.align_grip()
        self.raise_()

    def align_grip(self):
        self.grip.setGeometry(0, self.browser.y(), 7, self.browser.height())
        self.grip.raise_()

    def dismiss(self):
        self.hide()
        self.timer.stop()
        self.serial += 1
        self.prompt, self.images = "", []
        self.parentWidget().layout().setContentsMargins(0, 0, 0, 0)
        # A blank navigation would become a Back destination on the next lookup.
        page = QWebEnginePage(self.browser.page().profile(), self.browser)
        page.setBackgroundColor(self.browser_background)
        self.browser.setPage(page)
        self.bind_controls()
        mw.web.setFocus()

    def external(self):
        url = self.browser.url()
        if url.scheme() in ("https", "http"):
            QDesktopServices.openUrl(url)

    def location(self, url):
        self.site.display(url)
        self.timer.stop()

    def open_request(self, url, prompt, images):
        self.serial += 1
        self.timer.stop()
        self.prompt_inserted = False
        self.destination = QUrl(url)
        self.origin = self.destination.authority()
        same_images = self.images == images
        self.prompt, self.images = prompt, images
        current = self.browser.url()
        if (prompt and same_images and self.isVisible() and current.scheme() == "https"
                and current.authority() == self.origin):
            self.browser.setFocus()
            self.start_fill()
            self.fill()
            return
        self.location(self.destination)
        if self.isHidden():
            self.arrange()
            self.show()
        self.browser.setFocus()
        self.browser.setUrl(self.destination)

    def loaded(self, ok):
        if ok and not self.prompt_inserted and self.prompt and not self.isHidden():
            self.start_fill()

    def start_fill(self):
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
                return
            if result == "occupied":
                self.site.setAccessibleDescription("Draft preserved. Open an empty chat or right-click here to copy the prompt.")
            elif result in ("inserted", "matched"):
                self.checking = True
                self.confirmations = self.confirmations + 1 if result == "matched" else 0
                self.prompt_inserted = True
                self.previous_drafts[self.origin] = self.prompt
                if self.confirmations < 3 and self.attempts < 16:
                    self.timer.start()
            elif self.attempts < 16:
                self.timer.start()
            else:
                self.site.setAccessibleDescription("Right-click for Insert draft or Copy prompt")
        args = json.dumps(["https://" + self.origin, self.prompt, [] if self.checking else self.images,
                           self.previous_drafts.get(self.origin, ""), serial])
        self.browser.page().runJavaScript(f"({self.script})(...{args})", 1, done)


def profile(parent):
    folder = Path(mw.pm.profileFolder()) / "betteranki-browser"
    store = QWebEngineProfile("betteranki", parent)
    store.setPersistentStoragePath(str(folder / "storage"))
    store.setCachePath(str(folder / "cache"))
    store.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies)
    return store
