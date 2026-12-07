"""Run long jobs at BelowNormal priority on Windows (a no-op elsewhere)."""
from __future__ import annotations

import ctypes
import sys

BELOW_NORMAL_PRIORITY_CLASS = 0x00004000


def _kernel32():
    """kernel32 with typed prototypes. Untyped, ctypes passes the 64-bit pseudo-handle of GetCurrentProcess as a
    32-bit int and SetPriorityClass fails with error 6 (invalid handle), leaving the process at Normal (found 28 Nov
    2026). A private WinDLL instance keeps these prototypes away from ctypes.windll used elsewhere."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    k32.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    k32.SetPriorityClass.restype = ctypes.c_int
    k32.GetPriorityClass.argtypes = [ctypes.c_void_p]
    k32.GetPriorityClass.restype = ctypes.c_uint32
    return k32


def lower_priority() -> None:
    """Run this process at BelowNormal priority. A failure is printed, not raised."""
    if sys.platform == "win32":
        k32 = _kernel32()
        if not k32.SetPriorityClass(k32.GetCurrentProcess(), BELOW_NORMAL_PRIORITY_CLASS):
            print(f"lower_priority: SetPriorityClass failed, error {ctypes.get_last_error()}", file=sys.stderr)


def priority_class() -> int | None:
    """The current process's priority class on Windows (0x4000 = BelowNormal, 0x20 = Normal); None elsewhere."""
    if sys.platform != "win32":
        return None
    k32 = _kernel32()
    return int(k32.GetPriorityClass(k32.GetCurrentProcess()))
