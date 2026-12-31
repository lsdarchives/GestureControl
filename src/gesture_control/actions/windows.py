"""Finds open windows and brings them to the front. All direct Windows calls are here."""

import ctypes
import os
import time
from ctypes import wintypes
from dataclasses import dataclass

import psutil
import pywintypes
import win32api
import win32com.client
import win32con
import win32gui
import win32process
from win32com.propsys import propsys, pscon

BROWSERS = {
    "msedge.exe",
    "chrome.exe",
    "firefox.exe",
    "brave.exe",
    "opera.exe",
    "vivaldi.exe",
}

_CLOAKED = 14  # DWMWA_CLOAKED: Windows keeps some app windows open but hidden
_ANY_PROCESS = -1  # ASFW_ANY

_kernel32 = ctypes.WinDLL("kernel32")
_kernel32.GetApplicationUserModelId.argtypes = [
    wintypes.HANDLE,
    ctypes.POINTER(wintypes.UINT),
    wintypes.LPWSTR,
]
_dwmapi = ctypes.WinDLL("dwmapi")
_user32 = ctypes.WinDLL("user32")


@dataclass(frozen=True)
class Window:
    handle: int
    title: str
    process_id: int
    program: str  # full path of its .exe, or "" if Windows doesn't say
    app_id: str  # the name Windows uses for the app, or "" for many desktop apps

    @property
    def program_name(self) -> str:
        return os.path.basename(self.program).casefold()


@dataclass(frozen=True)
class StartMenuApp:
    name: str
    app_id: str
    program: str  # full path of its .exe, or "" for Store apps


def start_menu_apps() -> list[StartMenuApp]:
    """Return every app in the Start menu. This takes a second or two."""
    folder = win32com.client.Dispatch("Shell.Application").NameSpace("shell:AppsFolder")
    return [
        StartMenuApp(
            name=item.Name,
            app_id=item.Path,
            program=item.ExtendedProperty("System.Link.TargetParsingPath") or "",
        )
        for item in folder.Items()
    ]


def open_windows() -> list[Window]:
    """Return the windows a person can switch to, the most recently used one first."""
    handles: list[int] = []
    win32gui.EnumWindows(lambda handle, _: handles.append(handle), None)
    return [describe_window(handle) for handle in handles if _can_switch_to(handle)]


def describe_window(handle: int) -> Window:
    process_id = win32process.GetWindowThreadProcessId(handle)[1]
    try:
        program = psutil.Process(process_id).exe()
    except (psutil.Error, OSError):  # Windows protects some programs
        program = ""
    return Window(
        handle=handle,
        title=win32gui.GetWindowText(handle),
        process_id=process_id,
        program=program,
        app_id=_window_app_id(handle) or _process_app_id(process_id),
    )


def bring_to_front(window: Window) -> bool:
    """Bring a window to the front. Return False if Windows doesn't allow it."""
    if win32gui.IsIconic(window.handle):
        win32gui.ShowWindow(window.handle, win32con.SW_RESTORE)
    _allow_new_front_window()
    try:
        win32gui.SetForegroundWindow(window.handle)
    except pywintypes.error:
        return False
    # The switch can take a moment.
    for _ in range(10):
        if win32gui.GetForegroundWindow() == window.handle:
            return True
        time.sleep(0.03)
    return False


def start(target: str) -> None:
    """Open a link, or a Start menu app when target starts with shell:AppsFolder."""
    _allow_new_front_window()
    os.startfile(target)


def _allow_new_front_window() -> None:
    # Windows only lets the program that got the last input change the front window. A mouse
    # event that does nothing counts as input, so this app may then switch windows.
    win32api.mouse_event(0, 0, 0, 0, 0)
    _user32.AllowSetForegroundWindow(_ANY_PROCESS)


def _can_switch_to(handle: int) -> bool:
    if not win32gui.IsWindowVisible(handle) or not win32gui.GetWindowText(handle):
        return False
    if win32gui.GetWindowLong(handle, win32con.GWL_EXSTYLE) & win32con.WS_EX_TOOLWINDOW:
        return False
    cloaked = wintypes.DWORD()
    _dwmapi.DwmGetWindowAttribute(
        wintypes.HWND(handle), _CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked)
    )
    return not cloaked.value


def _window_app_id(handle: int) -> str:
    try:
        store = propsys.SHGetPropertyStoreForWindow(handle, propsys.IID_IPropertyStore)
        return store.GetValue(pscon.PKEY_AppUserModel_ID).GetValue() or ""
    except pywintypes.com_error:
        return ""


def _process_app_id(process_id: int) -> str:
    try:
        process = win32api.OpenProcess(
            win32con.PROCESS_QUERY_LIMITED_INFORMATION, False, process_id
        )
    except pywintypes.error:
        return ""
    try:
        length = wintypes.UINT(256)
        name = ctypes.create_unicode_buffer(length.value)
        failed = _kernel32.GetApplicationUserModelId(int(process), ctypes.byref(length), name)
        return "" if failed else name.value
    finally:
        win32api.CloseHandle(process)
