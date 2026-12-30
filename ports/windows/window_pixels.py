"""Ask DWM to render one HWND's client area into a top-down BGRA bitmap."""
import ctypes
from ctypes import wintypes

from PIL import Image


class BitmapInfo(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("width", wintypes.LONG), ("height", wintypes.LONG),
                ("planes", wintypes.WORD), ("bits", wintypes.WORD), ("compression", wintypes.DWORD),
                ("image_size", wintypes.DWORD), ("x_ppm", wintypes.LONG), ("y_ppm", wintypes.LONG),
                ("colors", wintypes.DWORD), ("important_colors", wintypes.DWORD)]


def _copy_visible(user, gdi, hwnd, dc, width, height):
    """Copy just the visible client. PrintWindow would request another paint."""
    user.GetForegroundWindow.restype = wintypes.HWND
    user.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
    user.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user.WindowFromPoint.argtypes = [wintypes.POINT]
    user.WindowFromPoint.restype = wintypes.HWND
    user.GetDC.argtypes = [wintypes.HWND]
    user.GetDC.restype = wintypes.HDC
    user.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    gdi.BitBlt.argtypes = [wintypes.HDC, *([ctypes.c_int] * 4), wintypes.HDC,
                           ctypes.c_int, ctypes.c_int, wintypes.DWORD]
    origin, rect = wintypes.POINT(), wintypes.RECT()
    if (user.GetForegroundWindow() != hwnd or not user.GetClientRect(hwnd, ctypes.byref(rect))
            or (rect.right, rect.bottom) != (width, height)
            or not user.ClientToScreen(hwnd, ctypes.byref(origin))):
        raise RuntimeError("The foreground client changed during measurement")
    for x in (2, width // 2, width - 3):
        for y in (2, height // 2, height - 3):
            if user.WindowFromPoint(wintypes.POINT(origin.x + x, origin.y + y)) != hwnd:
                raise RuntimeError("Client obscured during measurement")
    screen = user.GetDC(None)
    if not screen:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        # SRCCOPY | CAPTUREBLT includes layered windows.
        if not gdi.BitBlt(dc, 0, 0, width, height, screen, origin.x, origin.y, 0x40CC0020):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        user.ReleaseDC(None, screen)


def client_image(hwnd, width, height, *, visible=False):
    user = ctypes.WinDLL("user32", use_last_error=True)
    gdi = ctypes.WinDLL("gdi32", use_last_error=True)
    handle = wintypes.HANDLE
    gdi.CreateCompatibleDC.argtypes = [handle]
    gdi.CreateCompatibleDC.restype = handle
    gdi.CreateDIBSection.argtypes = [handle, ctypes.POINTER(BitmapInfo), wintypes.UINT,
                                     ctypes.POINTER(ctypes.c_void_p), handle, wintypes.DWORD]
    gdi.CreateDIBSection.restype = handle
    gdi.SelectObject.argtypes = [handle, handle]
    gdi.SelectObject.restype = handle
    gdi.DeleteObject.argtypes = [handle]
    gdi.DeleteDC.argtypes = [handle]
    user.PrintWindow.argtypes = [wintypes.HWND, handle, wintypes.UINT]
    info = BitmapInfo(ctypes.sizeof(BitmapInfo), width, -height, 1, 32)
    bits = ctypes.c_void_p()
    dc = gdi.CreateCompatibleDC(None)
    if not dc:
        raise ctypes.WinError(ctypes.get_last_error())
    bitmap = old = None
    try:
        bitmap = gdi.CreateDIBSection(dc, ctypes.byref(info), 0, ctypes.byref(bits), None, 0)
        if not bitmap or not bits.value:
            raise ctypes.WinError(ctypes.get_last_error())
        old = gdi.SelectObject(dc, bitmap)
        if not old:
            raise ctypes.WinError(ctypes.get_last_error())
        if visible:
            _copy_visible(user, gdi, hwnd, dc, width, height)
        elif not user.PrintWindow(hwnd, dc, 3):  # PW_CLIENTONLY | PW_RENDERFULLCONTENT
            raise ctypes.WinError(ctypes.get_last_error())
        gdi.GdiFlush()
        data = ctypes.string_at(bits, width * height * 4)
        return Image.frombytes("RGB", (width, height), data, "raw", "BGRX")
    finally:
        if old:
            gdi.SelectObject(dc, old)
        if bitmap:
            gdi.DeleteObject(bitmap)
        gdi.DeleteDC(dc)


def missing_client_band(image):
    """Detect the untouched black scanlines seen during a DWM client readback."""
    w, h = image.size
    pixels = image.load()
    # Probe the center first. Most rows need no crop at all.
    inset = min(8, w // 4)
    black = (0, 0, 0)
    for y in range(h):
        if pixels[w // 2, y] != black:
            continue
        ink = image.crop((inset, y, w - inset, y + 1)).getbbox()
        if ink is None:
            return True
        # PrintWindow can lose just the tail of one row (Daybreak lost
        # x=64..703 on row 15). Require a long, isolated gap at an edge.
        # A black bar spanning adjacent rows can be real resize content.
        if 0 < y < h - 1 and pixels[w // 2, y-1] != black and pixels[w // 2, y+1] != black:
            interior = w - 2 * inset
            if max(ink[0], interior - ink[2]) * 4 >= 3 * interior:
                return True
    return False


def frame_ready(image, backgrounds, witnesses=(), *, multicolor=False):
    """Validate the whole client before accepting colors or point samples."""
    # A partial PrintWindow can still pass every background or witness test.
    # None of the study windows deliberately paints a black band across a row.
    if missing_client_band(image):
        return False

    def matches(color, expected):
        return max(abs(a-b) for a, b in zip(color, expected)) <= 2

    if witnesses:
        return all(matches(image.getpixel(pos), rgb) for pos, rgb in witnesses)
    area = image.width * image.height
    colors = image.getcolors(area)
    if multicolor:
        # The scroll fixture has only colored stripes and translucent
        # lenses. A short missing row can cross a measurement line while
        # passing both the general scanline and palette coverage checks.
        # Tolerate clipped window corners. Other fixtures can have black ink.
        if any(rgb == (0, 0, 0) for _, rgb in colors):
            inset = min(6, image.width // 4, image.height // 4)
            inside = image.crop((inset, inset, image.width - inset, image.height - inset))
            if any(rgb == (0, 0, 0) for _, rgb in inside.getcolors(area)):
                return False
        return sum(count for count, rgb in colors if rgb in backgrounds) > area * .80
    count, rgb = max(colors)
    return count > area * .35 and any(matches(rgb, color) for color in backgrounds)
