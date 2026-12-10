"""Ask DWM to render one HWND's client area into a top-down BGRA bitmap."""
import ctypes
from ctypes import wintypes

from PIL import Image


class BitmapInfo(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("width", wintypes.LONG), ("height", wintypes.LONG),
                ("planes", wintypes.WORD), ("bits", wintypes.WORD), ("compression", wintypes.DWORD),
                ("image_size", wintypes.DWORD), ("x_ppm", wintypes.LONG), ("y_ppm", wintypes.LONG),
                ("colors", wintypes.DWORD), ("important_colors", wintypes.DWORD)]


def client_image(hwnd, width, height):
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
        # PW_CLIENTONLY | PW_RENDERFULLCONTENT. The source is this window, even
        # if DWM is still presenting the previous foreground window on the desktop.
        if not old or not user.PrintWindow(hwnd, dc, 3):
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
    # Even in dark appearance the library has a nonblack background.
    return any(all(pixels[x, y] == (0, 0, 0) for x in range(8, w-8, 24))
               for y in range(4, h-4, 8))
