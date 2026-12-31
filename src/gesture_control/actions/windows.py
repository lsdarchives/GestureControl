"""Finds open windows, brings them to the front and closes them. All direct Windows calls."""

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
_kernel32.GetConsoleWindow.restype = wintypes.HWND
_dwmapi = ctypes.WinDLL("dwmapi")
_user32 = ctypes.WinDLL("user32")


@dataclass(frozen=True)
class Window:
    handle: int
    title: str
    process_id: int
    program: str  # full path of its .exe, or "" if Windows doesn't say
    app_id: str  # the name Windows uses for the app, or "" for many desktop apps
    kind: str = ""  # Windows' class name, such as "Progman" for the desktop

    @property
    def program_name(self) -> str:
        return os.path.basename(self.program).casefold()

    @property
    def short_name(self) -> str:
        """The app's name from the end of the title: "Notepad" for "Untitled - Notepad"."""
        name = self.title.rsplit(" - ", 1)[-1]
        # Edge hides an invisible character in its title.
        name = "".join(letter for letter in name if letter.isprintable()).strip()
        name = name or self.program_name.removesuffix(".exe") or "this window"
        return name if len(name) <= 24 else name[:23].rstrip() + "..."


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
        kind=win32gui.GetClassName(handle),
    )


def front_window() -> Window | None:
    """Return the window in front, or None if there isn't one."""
    handle = win32gui.GetForegroundWindow()
    if not handle:
        return None
    try:
        return describe_window(handle)
    except pywintypes.error:  # it closed in the meantime
        return None


def own_processes() -> set[int]:
    """Return this app's process and the ones it was started from, such as the terminal."""
    this_app = psutil.Process()
    found = {this_app.pid}
    try:
        for parent in this_app.parents():
            # Explorer starts most programs. Its own windows may be closed like any other.
            if parent.name().casefold() == "explorer.exe":
                break
            found.add(parent.pid)
    except psutil.Error:
        pass
    return found


def terminal_window() -> int:
    """Return the terminal this app runs in, or 0. Windows Terminal isn't a parent process."""
    console = _kernel32.GetConsoleWindow()
    return win32gui.GetAncestor(console, win32con.GA_ROOTOWNER) if console else 0


def ask_to_close(window: Window) -> None:
    """Ask a window to close, like its X button does, so it can still offer to save."""
    win32gui.PostMessage(window.handle, win32con.WM_CLOSE, 0, 0)


def close_browser_tab() -> None:
    """Press Ctrl+W in the window in front."""
    keys = (win32con.VK_CONTROL, ord("W"))
    for key in keys:
        win32api.keybd_event(key, 0, 0, 0)
    for key in reversed(keys):
        win32api.keybd_event(key, 0, win32con.KEYEVENTF_KEYUP, 0)


def other_keys_held() -> bool:
    """Return True while Shift, Alt or a Windows key is down."""
    keys = (win32con.VK_SHIFT, win32con.VK_MENU, win32con.VK_LWIN, win32con.VK_RWIN)
    return any(win32api.GetAsyncKeyState(key) & 0x8000 for key in keys)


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
