"""Scope Windows theme and motion preferences to a desktop replay."""
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
import os
import winreg


def dark_apps():
    return app_appearance(dark=True)


@contextmanager
def app_appearance(*, dark):
    """Scope both passes even if the desktop was already in dark appearance."""
    path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
    name = "AppsUseLightTheme"
    def notify():
        send = ctypes.windll.user32.SendMessageTimeoutW
        send.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPCWSTR,
                         wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)]
        send(0xffff, 0x1a, 0, "ImmersiveColorSet", 2, 1500, None)
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
        try:
            previous = winreg.QueryValueEx(key, name)
        except FileNotFoundError:
            previous = None
        try:
            winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, int(not dark))
            notify()
            yield
        finally:
            if previous is None:
                winreg.DeleteValue(key, name)
            else:
                winreg.SetValueEx(key, name, 0, previous[1], previous[0])
            notify()
            try:
                restored = winreg.QueryValueEx(key, name)
            except FileNotFoundError:
                restored = None
            assert restored == previous


@contextmanager
def animation_session():
    # Match pair_motion::reduced_motion. Some hosted images start with
    # client animations disabled. A stationary capture cannot grade a cycle.
    spi = ctypes.WinDLL("user32", use_last_error=True).SystemParametersInfoW
    spi.argtypes = [ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
    spi.restype = ctypes.c_int

    def enabled():
        value = ctypes.c_int()
        if not spi(0x1042, 0, ctypes.byref(value), 0):  # SPI_GETCLIENTAREAANIMATION
            raise ctypes.WinError(ctypes.get_last_error())
        return bool(value.value)

    def set_enabled(wanted):
        # SPI_SETCLIENTAREAANIMATION takes the BOOL by value. No profile
        # write or settings broadcast. Always read back the effective flag.
        if not spi(0x1043, 0, int(wanted), 0):
            raise ctypes.WinError(ctypes.get_last_error())
        if enabled() != wanted:
            raise RuntimeError(f"Windows did not apply client animations={wanted}")

    original = enabled()
    print(f"Initial Windows client animations={original}", flush=True)
    if original:
        yield enabled
        return
    if os.getenv("RUNNER_ENVIRONMENT") != "github-hosted" or os.getenv("GITHUB_ACTIONS") != "true":
        raise RuntimeError("The motion study needs Windows animation effects enabled.")
    try:
        set_enabled(True)
        yield enabled
    finally:
        set_enabled(False)
        print("Restored Windows client animations=False", flush=True)
