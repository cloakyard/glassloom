"""Restore the previous Windows app theme after a dark desktop replay."""
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
import winreg


@contextmanager
def dark_apps():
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
            winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, 0)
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
