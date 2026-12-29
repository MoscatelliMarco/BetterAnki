"""Window visibility checks on the Qt main thread. Never capture screen contents."""

import ctypes as c
from functools import lru_cache


def window_visible(host, platform):
    if not host or not host.isVisible() or host.isMinimized() or not host.windowOpacity():
        return False
    handle = host.windowHandle()
    if not handle or not handle.isExposed():
        return False
    # Wayland does not provide global window positions. Qt receives the
    # compositor's suspended state on backends that implement it.
    if platform.startswith("wayland"):
        return True
    from PyQt6.QtGui import QGuiApplication
    if not any(host.frameGeometry().intersects(screen.geometry()) for screen in QGuiApplication.screens()):
        return False
    try:
        if platform == "cocoa":
            return _mac_visible()(int(host.winId()))
        if platform == "windows":
            return _windows_visible()(int(host.winId()))
        if platform == "xcb":
            from .x11 import connection
            x = connection()
            if x:
                return x.visible(int(host.winId()))
    except (OSError, AttributeError):
        # A missing system library should leave Qt's visibility checks in place.
        pass
    return True


@lru_cache(maxsize=1)
def _mac_visible():
    # Qt exposes the NSView. Its NSWindow can change during a Space transition.
    objc = c.CDLL("/usr/lib/libobjc.A.dylib")
    ptr = c.c_void_p
    selector = c.CFUNCTYPE(ptr, c.c_char_p)(("sel_registerName", objc))
    window = selector(b"window")
    on_space = selector(b"isOnActiveSpace")
    occlusion = selector(b"occlusionState")
    get_window = c.CFUNCTYPE(ptr, ptr, ptr)(("objc_msgSend", objc))
    is_current = c.CFUNCTYPE(c.c_bool, ptr, ptr)(("objc_msgSend", objc))
    state = c.CFUNCTYPE(c.c_ulong, ptr, ptr)(("objc_msgSend", objc))

    def read(view):
        native = get_window(view, window)
        return bool(native and is_current(native, on_space) and state(native, occlusion) & 2)

    return read


def uncovered(bounds, covers):
    """Subtract opaque windows in native pixel coordinates, including combined coverage."""
    from PyQt6.QtGui import QRegion

    region = QRegion(*bounds)
    for rect in covers:
        region = region.subtracted(QRegion(*rect))
        if region.isEmpty():
            return False
    return not region.isEmpty()


@lru_cache(maxsize=1)
def _windows_visible():
    from ctypes import wintypes as w

    user = c.WinDLL("user32")
    dwm = c.WinDLL("dwmapi")
    # HWND is pointer-sized even though the window styles are 32-bit.
    previous = user.GetWindow
    previous.argtypes, previous.restype = [w.HWND, w.UINT], w.HWND
    for func in (user.IsWindowVisible, user.IsIconic):
        func.argtypes, func.restype = [w.HWND], w.BOOL
    user.GetWindowLongW.argtypes = [w.HWND, c.c_int]
    user.GetWindowRect.argtypes = [w.HWND, c.POINTER(w.RECT)]
    attribute = dwm.DwmGetWindowAttribute
    attribute.argtypes = [w.HWND, w.DWORD, c.c_void_p, w.DWORD]
    attribute.restype = c.c_long

    def bounds(hwnd):
        if not user.IsWindowVisible(hwnd) or user.IsIconic(hwnd):
            return None
        cloaked = w.DWORD()
        # DWM cloaks windows on other virtual desktops.
        if attribute(hwnd, 14, c.byref(cloaked), c.sizeof(cloaked)) == 0 and cloaked.value:
            return None
        rect = w.RECT()
        # Extended frame bounds exclude invisible resize borders.
        if attribute(hwnd, 9, c.byref(rect), c.sizeof(rect)) != 0:
            if not user.GetWindowRect(hwnd, c.byref(rect)):
                return None
        if rect.right > rect.left and rect.bottom > rect.top:
            return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top

    def covers(hwnd):
        seen = {hwnd}
        while (hwnd := previous(hwnd, 3)) and hwnd not in seen:  # GW_HWNDPREV
            seen.add(hwnd)
            # Ignore click-through and layered overlays, including desktop effects.
            if user.GetWindowLongW(hwnd, -20) & (0x20 | 0x80000):
                continue
            rect = bounds(hwnd)
            if rect:
                yield rect

    def read(hwnd):
        rect = bounds(hwnd)
        return bool(rect and uncovered(rect, covers(hwnd)))

    return read
