"""Replay the Windows contrast and overlapped-content settings in a test session."""
import argparse
from contextlib import contextmanager
import ctypes as c
from ctypes import wintypes
import hashlib
import json
from pathlib import Path
import platform
import time

from desktop import desktop

user = c.WinDLL("user32", use_last_error=True)
spi = user.SystemParametersInfoW
spi.argtypes = [wintypes.UINT, wintypes.UINT, c.c_void_p, wintypes.UINT]
spi.restype = wintypes.BOOL
SPI_GETHIGHCONTRAST, SPI_SETHIGHCONTRAST = 0x42, 0x43
SPI_GETDISABLEOVERLAPPEDCONTENT, SPI_SETDISABLEOVERLAPPEDCONTENT = 0x1040, 0x1041
SPIF_SENDCHANGE = 2
HCF_HIGHCONTRASTON = 1


class Contrast(c.Structure):
    _fields_ = [("size", wintypes.UINT), ("flags", wintypes.DWORD), ("scheme", wintypes.LPWSTR)]


def parameter(action, size, value, flags=0):
    if not spi(action, size, value, flags):
        raise c.WinError(c.get_last_error())


def contrast():
    state = Contrast(c.sizeof(Contrast))
    parameter(SPI_GETHIGHCONTRAST, state.size, c.byref(state))
    # Copy the OS-owned scheme string before making any further SPI calls.
    return Contrast(state.size, state.flags, state.scheme)


def settings():
    high = bool(contrast().flags & HCF_HIGHCONTRASTON)
    disabled = wintypes.BOOL()
    parameter(SPI_GETDISABLEOVERLAPPEDCONTENT, 0, c.byref(disabled))
    # COLOR_WINDOW and COLOR_WINDOWTEXT, decoded from COLORREF in RGB order.
    colors = [list(user.GetSysColor(role).to_bytes(4, "little")[:3]) for role in (5, 8)]
    return dict(contrast=high, disabled=bool(disabled.value), colors=colors)


def wait_for(predicate):
    deadline = time.monotonic() + 10
    while not predicate(settings()):
        if time.monotonic() >= deadline:
            raise RuntimeError(f"Windows display settings did not settle: {settings()}")
        time.sleep(.12)


@contextmanager
def changed(name):
    original = settings()
    saved = contrast()
    if original["contrast"] or original["disabled"]:
        raise RuntimeError("Start with standard contrast and overlapped content enabled")

    def set_enabled(enable):
        # Request a session change without writing to the user profile.
        # SPIF_SENDCHANGE alone need not deliver a settings broadcast.
        if name == "contrast":
            flags = saved.flags | HCF_HIGHCONTRASTON if enable else saved.flags
            state = Contrast(saved.size, flags, saved.scheme)
            parameter(SPI_SETHIGHCONTRAST, state.size, c.byref(state), SPIF_SENDCHANGE)
        else:
            parameter(SPI_SETDISABLEOVERLAPPEDCONTENT, 0, int(enable), SPIF_SENDCHANGE)

    try:
        set_enabled(True)
        wait_for(lambda current: current[name])
        yield
    finally:
        set_enabled(False)
        wait_for(lambda current: current == original)


def replay(binary, output):
    session = dict(binary=hashlib.sha256(binary.read_bytes()).hexdigest(), windows=platform.version(),
                   arch=platform.machine(), initial=settings(), frames={})
    witness = [((8, 8), (24, 54, 80)), ((634, 470), (255, 255, 255))]

    def snap(capture, directory, name):
        hwnd = capture(name, "Materials", 1, witness_pixels=witness)
        info = settings()
        info["png"] = hashlib.sha256((directory / (name + ".png")).read_bytes()).hexdigest()
        session["frames"][name] = info
        print(name, info["contrast"], info["disabled"], info["colors"], info["png"][:10], flush=True)
        return hwnd

    with desktop(binary, output) as (capture, key, _, _, _):
        hwnd = snap(capture, output, "light")

        def record(name, keys=""):
            for letter in keys:
                key(hwnd, ord(letter))
            if hwnd != snap(capture, output, name):
                raise RuntimeError("Main window replaced during settings change")

        record("dark", "D")
        record("solid-dark", "O")
        record("solid-light", "D")
        record("live", "O")
        for name in ("disabled", "contrast"):
            with changed(name):
                if name == "disabled":
                    # A nonpersistent SPI edit can be silent. Open a second
                    # chart, then check the existing chart on reactivation.
                    cold = output / name
                    with desktop(binary, cold) as (other, _, _, _, _):
                        snap(other, cold, name + "-startup")
                record(name + "-light")
                record(name + "-dark", "D")
                record(name + "-protected", "G")
                record(name + "-override", "HO")
                record(name + "-reset", "HOGD")
                if name == "contrast":
                    cold = output / name
                    with desktop(binary, cold) as (other, _, _, _, _):
                        snap(other, cold, name + "-startup")
            if name == "disabled":
                # Exercise the other delivery path without persisting SPI
                # values or posting messages to unrelated applications.
                send = user.SendMessageTimeoutW
                send.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
                                 wintypes.UINT, wintypes.UINT, c.POINTER(c.c_size_t)]
                if not send(hwnd, 0x1A, SPI_SETDISABLEOVERLAPPEDCONTENT, 0, 2, 2000, None):
                    raise RuntimeError("Window did not accept WM_SETTINGCHANGE")
            record(name + "-return")
    session["restored"] = settings()
    (output / "session.json").write_text(json.dumps(session, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--change-test-session", action="store_true",
                        help="temporarily switch contrast and overlapped content in this Windows session")
    args = parser.parse_args()
    if not args.change_test_session:
        parser.error("Run on a dedicated Windows test desktop with --change-test-session")
    replay(args.binary.resolve(), args.output)
