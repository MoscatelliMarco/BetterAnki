"""X11/XWayland visibility via libxcb and the window manager's EWMH properties."""

import atexit
import ctypes as c
from functools import lru_cache
import struct

from .visibility import uncovered


class Cookie(c.Structure):
    _fields_ = [("sequence", c.c_uint)]


@lru_cache(maxsize=1)
def connection():
    try:
        return X11()
    except (OSError, AttributeError):
        return None


class X11:
    def __init__(self):
        # A separate connection leaves Qt's event queue and error handling alone.
        lib = c.CDLL("libxcb.so.1")
        ptr, u32 = c.c_void_p, c.c_uint32
        lib.xcb_connect.argtypes, lib.xcb_connect.restype = [c.c_char_p, ptr], ptr
        lib.xcb_disconnect.argtypes, lib.xcb_disconnect.restype = [ptr], None
        lib.xcb_connection_has_error.argtypes = [ptr]
        self.free = c.CDLL(None).free
        self.free.argtypes, self.free.restype = [ptr], None
        self.calls = {}
        for name, args in (
            ("intern_atom", [c.c_uint8, c.c_uint16, c.c_char_p]),
            ("get_property", [c.c_uint8, u32, u32, u32, u32, u32]),
            ("get_window_attributes", [u32]),
            ("get_geometry", [u32]),
            ("translate_coordinates", [u32, u32, c.c_int16, c.c_int16]),
        ):
            send = getattr(lib, "xcb_" + name)
            receive = getattr(lib, "xcb_" + name + "_reply")
            send.argtypes, send.restype = [ptr, *args], Cookie
            receive.argtypes, receive.restype = [ptr, Cookie, ptr], ptr
            self.calls[name] = send, receive
        self.conn = lib.xcb_connect(None, None)
        if not self.conn or lib.xcb_connection_has_error(self.conn):
            if self.conn:
                lib.xcb_disconnect(self.conn)
            raise OSError("No X11 connection")
        atexit.register(lib.xcb_disconnect, self.conn)
        self.atoms = {}
        for key in ("_NET_WM_DESKTOP", "_NET_CURRENT_DESKTOP", "_NET_CLIENT_LIST_STACKING", "_NET_WM_WINDOW_OPACITY"):
            reply = self.request("intern_atom", 0, len(key), key.encode())
            if reply:
                self.atoms[key] = struct.unpack_from("=I", reply, 8)[0]

    def request(self, name, *args):
        send, receive = self.calls[name]
        reply = receive(self.conn, send(self.conn, *args), None)
        if not reply:  # A window can disappear between queries.
            return None
        try:
            # X11 replies have a 32-byte header and a count of extra 4-byte units.
            length = c.c_uint32.from_address(reply + 4).value
            return c.string_at(reply, 32 + 4 * min(length, 4096))
        finally:
            self.free(reply)

    def prop(self, window, key):
        atom = self.atoms.get(key)
        if atom:
            data = self.request("get_property", 0, window, atom, 0, 0, 4096)
            if data and data[1] == 32:
                return struct.unpack(f"={len(data[32:]) // 4}I", data[32:])
        return ()

    def mapped(self, window):
        attrs = self.request("get_window_attributes", window)
        return attrs and attrs[26] == 2  # XCB_MAP_STATE_VIEWABLE

    def bounds(self, window, root, geometry):
        origin = self.request("translate_coordinates", window, root, 0, 0)
        if geometry and origin and origin[1]:
            return (*struct.unpack_from("=hh", origin, 12), *struct.unpack_from("=HH", geometry, 16))

    def visible(self, window):
        geometry = self.request("get_geometry", window)
        if not geometry:
            return True  # No native data. The Qt checks have already passed.
        root = struct.unpack_from("=I", geometry, 8)[0]
        if not self.mapped(window):
            return False
        current = self.prop(root, "_NET_CURRENT_DESKTOP")

        def on_desktop(wid):
            desktop = self.prop(wid, "_NET_WM_DESKTOP")
            return not current or not desktop or desktop == current or desktop == (0xFFFFFFFF,)

        if not on_desktop(window):
            return False
        stack = self.prop(root, "_NET_CLIENT_LIST_STACKING")
        if window not in stack:
            return True
        rect = self.bounds(window, root, geometry)
        if not rect:
            return True

        def covers():
            # EWMH lists clients from bottom to top. Ignore unmapped and translucent clients.
            for wid in reversed(stack[stack.index(window) + 1:]):
                if not self.mapped(wid) or not on_desktop(wid):
                    continue
                opacity = self.prop(wid, "_NET_WM_WINDOW_OPACITY")
                if opacity and opacity[0] != 0xFFFFFFFF:
                    continue
                cover = self.bounds(wid, root, self.request("get_geometry", wid))
                if cover:
                    yield cover

        return uncovered(rect, covers())
