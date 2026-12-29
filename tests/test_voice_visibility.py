"""Platform visibility checks with synthetic native window data and real Qt regions."""

import importlib.util
from pathlib import Path
import struct
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

package = types.ModuleType("visibility_tests")
package.__path__ = [str(Path(__file__).resolve().parents[1] / "betteranki/voice")]
sys.modules[package.__name__] = package
from visibility_tests import visibility, x11  # noqa: E402


class VisibilityTests(unittest.TestCase):
    def test_wayland_follows_exposure_without_requiring_focus_or_global_coordinates(self):
        host = MagicMock()
        host.isMinimized.return_value = False
        host.isActiveWindow.return_value = False
        self.assertTrue(visibility.window_visible(host, "wayland"))
        host.windowHandle.return_value.isExposed.return_value = False
        self.assertFalse(visibility.window_visible(host, "wayland-egl"))
        host.windowHandle.return_value.isExposed.return_value = True
        host.isMinimized.return_value = True
        self.assertFalse(visibility.window_visible(host, "wayland"))
        host.frameGeometry.assert_not_called()
        host.winId.assert_not_called()

    @unittest.skipUnless(importlib.util.find_spec("PyQt6"), "requires PyQt6")
    def test_x11_workspaces_and_stacked_windows(self):
        # Model the replies of an EWMH window manager, including sticky windows.
        x = x11.X11.__new__(x11.X11)
        x.atoms = {"_NET_WM_DESKTOP": 1, "_NET_CURRENT_DESKTOP": 2,
                   "_NET_CLIENT_LIST_STACKING": 3, "_NET_WM_WINDOW_OPACITY": 4}
        props = {(1, 2): (0,), (1, 3): (10, 11, 12), (10, 1): (0,), (11, 1): (0,), (12, 1): (1,)}
        mapped = {10, 11, 12}

        def reply(name, *args):
            if name == "get_property":
                values = props.get((args[1], args[2]), ())
                return bytes([1, 32]) + bytes(30) + struct.pack(f"={len(values)}I", *values)
            wid = args[0]
            if name == "get_geometry":
                return struct.pack("=8xI4xHH12x", 1, 800 if wid == 10 else 400, 600)
            if name == "translate_coordinates":
                return struct.pack("=BB10xhh16x", 1, 1, 400 if wid == 12 else 0, 0)
            if name == "get_window_attributes":
                return bytes(26) + bytes([2 if wid in mapped else 0])
            self.fail(name)

        x.request = reply
        self.assertTrue(x.visible(10))
        props[12, 1] = (0xFFFFFFFF,)
        self.assertFalse(x.visible(10))
        props[12, 4] = (0x80000000,)
        self.assertTrue(x.visible(10))
        props[10, 1] = (1,)
        self.assertFalse(x.visible(10))
        props[10, 1] = (0,)
        mapped.remove(10)
        self.assertFalse(x.visible(10))

    @unittest.skipUnless(importlib.util.find_spec("PyQt6"), "requires PyQt6")
    def test_windows_cloaking_and_combined_coverage(self):
        user, dwm = MagicMock(), MagicMock()
        user.GetWindow.side_effect = lambda hwnd, _: {1: 2, 2: 3}.get(hwnd)
        user.IsIconic.return_value = False
        user.GetWindowLongW.return_value = 0
        cloaked = set()
        bounds = {1: (-800, 0, 0, 600), 2: (-800, 0, -400, 600), 3: (-400, 0, 0, 600)}

        def attribute(hwnd, key, out, size):
            if key == 14:
                out._obj.value = int(hwnd in cloaked)
            elif key == 9:
                rect = out._obj
                rect.left, rect.top, rect.right, rect.bottom = bounds[hwnd]
            return 0

        dwm.DwmGetWindowAttribute.side_effect = attribute
        with patch.object(visibility.c, "WinDLL", create=True, side_effect=[user, dwm]):
            visible = visibility._windows_visible.__wrapped__()
        self.assertFalse(visible(1))
        cloaked.add(3)
        self.assertTrue(visible(1))
        cloaked.add(1)
        self.assertFalse(visible(1))


if __name__ == "__main__":
    unittest.main()
