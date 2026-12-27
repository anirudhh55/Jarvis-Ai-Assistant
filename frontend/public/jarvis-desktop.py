"""Local Windows screen companion for JARVIS. Run with Python, Pillow, and comtypes."""

import argparse
import ctypes
from ctypes import wintypes
from dataclasses import dataclass, field
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
import math
from queue import Full, Queue
import secrets
import sys
from threading import Event, Lock, Thread
from time import monotonic, sleep
from unicodedata import category
from urllib.parse import urlsplit

PORT = 8736
LOCAL_ORIGINS = {"http://localhost:8000", "http://127.0.0.1:8000", "http://localhost:5173", "http://127.0.0.1:5173"}
LIVE_ORIGIN = "https://jarvis-ai-assistant-eta-three.vercel.app"
LAUNCH_URL = "jarvis-screen-explainer://open"
SESSION_SECONDS = 30 * 60
HOVER_SECONDS = 0.22
SELECTION_MAX = 1400
PER_MONITOR_AWARE_V2 = ctypes.c_void_p(-4)


def screen_region(point, monitor, size=(900, 570)):
    x, y = point
    left, top, right, bottom = monitor
    width = min(size[0], right - left)
    height = min(size[1], bottom - top)
    origin_x = max(left, min(x - width // 2, right - width))
    origin_y = max(top, min(y - height // 2, bottom - height))
    return (origin_x, origin_y, origin_x + width, origin_y + height)


def contains_point(bounds, point, padding=0):
    if not bounds or point is None:
        return False
    left, top, right, bottom = bounds
    x, y = point
    return left - padding <= x < right + padding and top - padding <= y < bottom + padding


def same_hover_target(origin, point, bounds=None):
    if bounds:
        return contains_point(bounds, point)
    return bool(origin and point and abs(origin[0] - point[0]) <= 6 and abs(origin[1] - point[1]) <= 3)


def word_span(text, index):
    def letter_at(i):
        return 0 <= i < len(text) and (text[i].isalnum() or category(text[i]).startswith("M"))

    def word_at(i):
        return letter_at(i) or (0 < i < len(text) - 1 and text[i] in "'’-‑" and letter_at(i - 1) and letter_at(i + 1))

    if not word_at(index):
        return None
    start, end = index, index + 1
    while word_at(start - 1):
        start -= 1
    while word_at(end):
        end += 1
    return (start, end) if end - start <= 64 else None


def text_range_bounds(rectangles, point):
    if not rectangles:
        return None
    for i in range(0, len(rectangles) - 3, 4):
        x, y, width, height = rectangles[i:i + 4]
        if not all(math.isfinite(value) for value in (x, y, width, height)) or not (0 < width <= 600 and 0 < height <= 100):
            continue
        if contains_point((x, y, x + width, y + height), point):
            # Keep exactly the same hit set when using this rectangle for integer screen pixels.
            return tuple(math.ceil(edge) for edge in (x, y, x + width, y + height))
    return None


def hit_test_word(text_range, point):
    text = text_range.GetText(72) or ""
    index = next((i for i, char in enumerate(text) if char.isalnum()), None)
    span = word_span(text, index) if index is not None else None
    if not span or any(char.isalnum() for char in text[span[1]:]):
        return None
    word = text[span[0]:span[1]]
    # A provider's word unit may also contain the space or line break after it.
    exact_range = text_range if word == text else text_range.FindText(word, False, False)
    bounds = text_range_bounds(exact_range.GetBoundingRectangles(), point) if exact_range else None
    return {"word": word, "bounds": bounds} if bounds else None


def visible_region(bounds, monitor):
    if not bounds:
        return None
    left, top, right, bottom = bounds
    x1, y1, x2, y2 = monitor
    cropped = (max(left, x1), max(top, y1), min(right, x2), min(bottom, y2))
    return cropped if cropped[0] < cropped[2] and cropped[1] < cropped[3] else None


def detail_region(point, capture_bounds, control_bounds=None):
    if control_bounds:
        left, top, right, bottom = control_bounds
        return screen_region(((left + right) // 2, (top + bottom) // 2), capture_bounds,
                             (max(460, right - left + 96), max(300, bottom - top + 72)))
    return screen_region(point, capture_bounds, (520, 340))


def draw_pointer(draw, point, compact=False):
    x, y = point
    gap, reach = (4, 12) if compact else (6, 17)
    arms = ((x - reach, y, x - gap, y), (x + gap, y, x + reach, y),
            (x, y - reach, x, y - gap), (x, y + gap, x, y + reach))
    for arm in arms:
        draw.line(arm, fill="#081017", width=5)
        draw.line(arm, fill="#6ff6ff", width=2)


def tooltip_position(point, bounds, size):
    x, y = point
    left, top, right, bottom = bounds
    width, height = size
    x = x + 18 if x + 18 + width <= right else x - width - 18
    y = y + 24 if y + 24 + height <= bottom else y - height - 14
    return max(left, min(x, right - width)), max(top, min(y, bottom - height))


def control_label(control):
    if not control:
        return ""
    state = {"on": "On", "off": "Off", "mixed": "Mixed", "disabled": "Unavailable"}.get(control.get("state"), "")
    return " · ".join(part for part in (control.get("name"), control.get("role"), state) if part)


class ControlLookup:
    """Keep desktop accessibility calls off the window and pointer threads."""

    def __init__(self):
        self.work = Queue(maxsize=1)
        self.available = False
        Thread(target=self.run, daemon=True).start()

    def run(self):
        try:
            # comtypes uses this setting when initializing the importing thread.
            sys.coinit_flags = 0
            from comtypes import CoInitializeEx
            from comtypes.client import CreateObject, GetModule

            CoInitializeEx(0)
            uia = GetModule("UIAutomationCore.dll")
            api = CreateObject(uia.CUIAutomation, interface=uia.IUIAutomation)
            cache = api.CreateCacheRequest()
            properties = (uia.UIA_NamePropertyId, uia.UIA_LocalizedControlTypePropertyId, uia.UIA_IsEnabledPropertyId,
                          uia.UIA_IsPasswordPropertyId, uia.UIA_ControlTypePropertyId, uia.UIA_ToggleToggleStatePropertyId,
                          uia.UIA_HelpTextPropertyId, uia.UIA_BoundingRectanglePropertyId)
            for property_id in properties:
                cache.AddProperty(property_id)
            user32 = ctypes.WinDLL("user32")
            user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
            user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
            user32.SetThreadDpiAwarenessContext(PER_MONITOR_AWARE_V2)
            user32.WindowFromPhysicalPoint.argtypes = [wintypes.POINT]
            user32.WindowFromPhysicalPoint.restype = wintypes.HWND
            user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
            user32.GetClassNameW.restype = ctypes.c_int
            user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
            user32.GetWindowThreadProcessId.restype = wintypes.DWORD
            user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
            user32.GetWindowLongW.restype = wintypes.LONG
            user32.SendMessageTimeoutW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
                                                   wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)]
            user32.SendMessageTimeoutW.restype = wintypes.LPARAM
            point_args = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
            for convert in (user32.ClientToScreen, user32.PhysicalToLogicalPointForPerMonitorDPI):
                convert.argtypes = point_args
                convert.restype = wintypes.BOOL
            user32.GetWindowDpiAwarenessContext.argtypes = [wintypes.HWND]
            user32.GetWindowDpiAwarenessContext.restype = ctypes.c_void_p
            user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
            user32.GetWindowRect.restype = wintypes.BOOL
            user32.GetDC.argtypes = [wintypes.HWND]
            user32.GetDC.restype = wintypes.HDC
            user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
            gdi32 = ctypes.WinDLL("gdi32")
            gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HANDLE]
            gdi32.SelectObject.restype = wintypes.HANDLE
            gdi32.GetTextExtentPoint32W.argtypes = [wintypes.HDC, wintypes.LPCWSTR, ctypes.c_int, ctypes.POINTER(wintypes.SIZE)]
            gdi32.GetTextExtentPoint32W.restype = wintypes.BOOL
            self.available = True
        except Exception:
            return

        generic_controls = {uia.UIA_WindowControlTypeId, uia.UIA_PaneControlTypeId, uia.UIA_DocumentControlTypeId,
                            uia.UIA_CustomControlTypeId, uia.UIA_GroupControlTypeId}
        actionable_controls = {uia.UIA_ButtonControlTypeId, uia.UIA_CheckBoxControlTypeId, uia.UIA_RadioButtonControlTypeId,
                               uia.UIA_MenuItemControlTypeId, uia.UIA_TabItemControlTypeId, uia.UIA_HyperlinkControlTypeId,
                               uia.UIA_ComboBoxControlTypeId, uia.UIA_SplitButtonControlTypeId}

        def read_element(element, point):
            if not element or element.CachedIsPassword or element.CachedControlType in generic_controls:
                return None
            rect = element.CachedBoundingRectangle
            bounds = (rect.left, rect.top, rect.right, rect.bottom)
            if not contains_point(bounds, point):
                return None
            name = " ".join((element.CachedName or "").split())[:180]
            role = " ".join((element.CachedLocalizedControlType or "").split())[:60]
            data = {"name": name, "role": role, "state": "disabled" if not element.CachedIsEnabled else ""}
            if element.CachedControlType in (uia.UIA_TextControlTypeId, uia.UIA_EditControlTypeId):
                data["content_type"] = "text"
            if element.CachedControlType == uia.UIA_ImageControlTypeId and rect.right - rect.left >= 48 and rect.bottom - rect.top >= 48:
                data.update(content_type="image", image_bounds=bounds)
            if 0 < rect.right - rect.left <= 480 and 0 < rect.bottom - rect.top <= 220:
                data["bounds"] = bounds
            try:
                help_text = " ".join((element.CachedHelpText or "").split())[:360]
                if len(help_text) >= 15 and help_text.casefold() != name.casefold():
                    data["help"] = help_text
                if not data["state"]:
                    toggle = element.GetCachedPropertyValueEx(uia.UIA_ToggleToggleStatePropertyId, True)
                    if type(toggle) is int:
                        data["state"] = {0: "off", 1: "on", 2: "mixed"}.get(toggle, "")
            except Exception:
                pass
            return data

        def hover_element(element, point, control):
            if not control or element.CachedControlType not in (uia.UIA_TextControlTypeId, uia.UIA_ImageControlTypeId):
                return control
            try:
                walker = api.ControlViewWalker
                for _ in range(2):
                    element = walker.GetParentElementBuildCache(element, cache)
                    if not element or element.CachedIsPassword:
                        break
                    parent = read_element(element, point) if element.CachedControlType in actionable_controls else None
                    if parent and parent.get("bounds"):
                        return parent
            except Exception:
                pass
            return control

        def class_name(handle):
            name = ctypes.create_unicode_buffer(64)
            if handle:
                user32.GetClassNameW(handle, name, len(name))
            return name.value.casefold()

        def message(handle, call, first=0, second=0):
            reply = ctypes.c_size_t()
            ok = user32.SendMessageTimeoutW(handle, call, first, second, 2, 45, ctypes.byref(reply))
            return reply.value if ok else None

        def selected_edit(handle):
            if user32.GetWindowLongW(handle, -16) & 0x20:  # ES_PASSWORD
                return {"protected": True}
            selection = message(handle, 0x00B0)  # EM_GETSEL
            if selection is None or selection >= 0xFFFFFFFF:
                return None
            start, end = selection & 0xFFFF, selection >> 16
            if not start < end <= 16000:
                return None
            buffer = ctypes.create_unicode_buffer(min(end, start + SELECTION_MAX) + 1)
            if message(handle, 0x000D, len(buffer), ctypes.addressof(buffer)):  # WM_GETTEXT for a classic Edit control
                return {"text": buffer[start:min(end, start + SELECTION_MAX)]}
            return None

        def edit_glyph_size(handle, glyph):
            dc = user32.GetDC(handle)
            if not dc:
                return None
            font = message(handle, 0x0031)  # WM_GETFONT
            previous_font = gdi32.SelectObject(dc, font) if font else None
            try:
                size = wintypes.SIZE()
                units = len(glyph.encode("utf-16-le", errors="surrogatepass")) // 2
                if gdi32.GetTextExtentPoint32W(dc, glyph, units, ctypes.byref(size)):
                    return size
            finally:
                if previous_font:
                    gdi32.SelectObject(dc, previous_font)
                user32.ReleaseDC(handle, dc)
            return None

        def edit_screen_bounds(handle, origin, bounds):
            logical, physical = wintypes.RECT(), wintypes.RECT()
            if not user32.GetWindowRect(handle, ctypes.byref(physical)):
                return None
            previous = user32.SetThreadDpiAwarenessContext(user32.GetWindowDpiAwarenessContext(handle))
            if not previous:
                return None
            try:
                if not user32.GetWindowRect(handle, ctypes.byref(logical)):
                    return None
            finally:
                user32.SetThreadDpiAwarenessContext(previous)
            width, height = logical.right - logical.left, logical.bottom - logical.top
            if width <= 0 or height <= 0:
                return None
            scale_x = (physical.right - physical.left) / width
            scale_y = (physical.bottom - physical.top) / height
            left, top, right, bottom = bounds
            return (origin[0] + round(left * scale_x), origin[1] + round(top * scale_y),
                    origin[0] + round(right * scale_x), origin[1] + round(bottom * scale_y))

        def edit_word(handle, point):
            # Classic Edit messages use the control's logical client coordinates.
            origin, client = wintypes.POINT(), wintypes.POINT(*point)
            if not user32.ClientToScreen(handle, ctypes.byref(origin)):
                return None
            physical_origin = origin.x, origin.y
            if (not user32.PhysicalToLogicalPointForPerMonitorDPI(handle, ctypes.byref(origin))
                    or not user32.PhysicalToLogicalPointForPerMonitorDPI(handle, ctypes.byref(client))):
                return None
            x, y = client.x - origin.x, client.y - origin.y
            if not (0 <= x <= 32767 and 0 <= y <= 32767):
                return None
            position = message(handle, 0x00D7, 0, (y << 16) | x)  # EM_CHARFROMPOS
            if position is None or position >= 0xFFFFFFFF or (units := position & 0xFFFF) >= 16000:
                return None
            buffer = ctypes.create_unicode_buffer(units + 90)
            if not message(handle, 0x000D, len(buffer), ctypes.addressof(buffer)):  # WM_GETTEXT
                return None
            text = buffer.value
            encoded = text.encode("utf-16-le", errors="surrogatepass")

            def character_point(index):
                value = message(handle, 0x00D6, index)  # EM_POSFROMCHAR
                if value is not None and value < 0xFFFFFFFF:
                    return ctypes.c_short(value & 0xFFFF).value, ctypes.c_short((value >> 16) & 0xFFFF).value
                return None

            closest = character_point(units)
            if closest and closest[0] > x and units:
                units -= 1
            index = len(encoded[:units * 2].decode("utf-16-le", errors="ignore"))
            span = word_span(text, index)
            if not span:
                return None
            start, end = span
            left_index = len(text[:start].encode("utf-16-le", errors="surrogatepass")) // 2
            right_index = len(text[:end].encode("utf-16-le", errors="surrogatepass")) // 2
            left, right = character_point(left_index), character_point(right_index)
            glyph = text[end - 1]
            size = edit_glyph_size(handle, glyph)
            if not left or not size:
                return None
            if not right or right[1] != left[1]:
                last_index = right_index - len(glyph.encode("utf-16-le", errors="surrogatepass")) // 2
                last = character_point(last_index)
                right = (last[0] + size.cx, last[1]) if last else None
            if not right or right[1] != left[1]:
                return None
            bounds = (left[0], left[1], right[0], left[1] + size.cy)
            if not contains_point(bounds, (x, y)):
                return None
            bounds = edit_screen_bounds(handle, physical_origin, bounds)
            if not contains_point(bounds, point):
                return None
            return {"word": text[start:end], "context": text[max(0, start - 65):end + 65].strip(), "bounds": bounds}

        def word_at_pointer(element, point):
            walker = api.RawViewWalker
            for _ in range(4):
                if not element:
                    break
                if element.CurrentIsPassword:
                    return {"protected": True}
                try:
                    pattern = element.GetCurrentPattern(uia.UIA_TextPatternId)
                    if pattern:
                        cursor_range = pattern.QueryInterface(uia.IUIAutomationTextPattern).RangeFromPoint(uia.tagPOINT(*point))
                        text_range = cursor_range.Clone()
                        text_range.ExpandToEnclosingUnit(uia.TextUnit_Word)
                        hit = hit_test_word(text_range, point)
                        if not hit and cursor_range.Move(uia.TextUnit_Character, -1):
                            # At a word edge, the insertion point can snap to the next character.
                            text_range = cursor_range
                            text_range.ExpandToEnclosingUnit(uia.TextUnit_Word)
                            hit = hit_test_word(text_range, point)
                        if hit:
                            try:
                                text_range.ExpandToEnclosingUnit(uia.TextUnit_Line)
                                hit["context"] = " ".join((text_range.GetText(200) or "").split())
                            except Exception:
                                pass
                            return hit
                except Exception:
                    pass
                element = walker.GetParentElement(element)
            return None

        def selected_ranges(element):
            walker = api.RawViewWalker
            for _ in range(6):
                if not element:
                    break
                if element.CurrentIsPassword:
                    return {"protected": True}
                try:
                    pattern = element.GetCurrentPattern(uia.UIA_TextPatternId)
                    if pattern:
                        ranges = pattern.QueryInterface(uia.IUIAutomationTextPattern).GetSelection()
                        parts = [ranges.GetElement(i).GetText(SELECTION_MAX) or "" for i in range(min(ranges.Length, 3))]
                        text = " ".join(parts).strip()[:SELECTION_MAX]
                        if text:
                            return {"text": text}
                except Exception:
                    pass
                element = walker.GetParentElement(element)
            return None

        while True:
            point, selection, prefer_word, done, result = self.work.get()
            try:
                handle = user32.WindowFromPhysicalPoint(wintypes.POINT(*point))
                native_class = class_name(handle)
                if selection:
                    if selection == "keyboard":
                        focused = api.GetFocusedElement()
                        handle = focused.CurrentNativeWindowHandle if focused else None
                        native_class = class_name(handle)
                    else:
                        focused = None
                    info = selected_edit(handle) if native_class == "edit" else None
                    if not info:
                        element = focused if selection == "keyboard" else api.ElementFromPoint(uia.tagPOINT(*point))
                        info = selected_ranges(element)
                        if not info and selection == "mouse-text":
                            info = selected_ranges(api.GetFocusedElement())
                elif native_class == "edit" and user32.GetWindowLongW(handle, -16) & 0x20:
                    info = {"protected": True}
                else:
                    info = edit_word(handle, point) if native_class == "edit" else None
                    if not info:
                        element = api.ElementFromPointBuildCache(uia.tagPOINT(*point), cache)
                        if element and element.CachedIsPassword:
                            info = {"protected": True}
                        else:
                            info = read_element(element, point)
                            if not info or info.get("content_type") != "image":
                                if not prefer_word:
                                    info = hover_element(element, point, info)
                                    if not info and native_class in {"button", "edit", "combobox", "static"}:
                                        element = api.ElementFromHandleBuildCache(handle, cache)
                                        info = read_element(element, point)
                                if prefer_word or (info or {}).get("content_type") == "text":
                                    info = word_at_pointer(element, point) or {"content_type": "text"}
                if info:
                    if not selection and handle:
                        process = wintypes.DWORD()
                        user32.GetWindowThreadProcessId(handle, ctypes.byref(process))
                        info["owner"] = process.value
                    result.update(info)
            except Exception:
                pass
            finally:
                done.set()

    def read(self, point, selection=None, prefer_word=False):
        if not self.available:
            return None
        done, result = Event(), {}
        try:
            self.work.put_nowait((point, selection, prefer_word, done, result))
        except Full:
            return None
        return result if done.wait(0.24 if selection else 0.19) and result else None


class PointerTooltip:
    """A click-through, non-activating window driven by the Tk main thread."""

    def __init__(self, desktop):
        import tkinter as tk

        self.desktop = desktop
        self.lock = Lock()
        self.pending = self.current = None
        self.window = tk.Tk()
        self.window.geometry("1x1+25000+25000")
        self.window.overrideredirect(True)
        self.window.attributes("-topmost", True)
        self.window.attributes("-disabled", True)
        self.window.configure(background="#1d5266", borderwidth=0)
        panel = tk.Frame(self.window, background="#112531", padx=11, pady=8)
        panel.pack(fill="both", expand=True, padx=1, pady=1)
        self.title = tk.Label(panel, background="#112531", foreground="#a7eeff", font=("Segoe UI", 10, "bold"),
                              justify="left", anchor="w", wraplength=310)
        self.title.pack(fill="x")
        self.detail = tk.Label(panel, background="#112531", foreground="#e5f1f7", font=("Segoe UI", 10),
                               justify="left", anchor="w", wraplength=310)
        self.detail.pack(fill="x")
        self.window.update_idletasks()
        user32 = desktop.user32
        user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
        user32.GetAncestor.restype = wintypes.HWND
        self.handle = user32.GetAncestor(self.window.winfo_id(), 2) or self.window.winfo_id()
        user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.GetWindowLongW.restype = wintypes.LONG
        user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LONG]
        user32.SetWindowLongW.restype = wintypes.LONG
        user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
        user32.SetWindowPos.restype = wintypes.BOOL
        user32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
        user32.SetWindowDisplayAffinity.restype = wintypes.BOOL
        user32.SetLayeredWindowAttributes.argtypes = [wintypes.HWND, wintypes.DWORD, wintypes.BYTE, wintypes.DWORD]
        user32.SetLayeredWindowAttributes.restype = wintypes.BOOL
        user32.SetWindowLongW(self.handle, -20, user32.GetWindowLongW(self.handle, -20) | 0x080800A0)
        user32.SetLayeredWindowAttributes(self.handle, 0, 255, 2)
        desktop.capture_layered = bool(user32.SetWindowDisplayAffinity(self.handle, 0x11))
        self.window.withdraw()
        self.window.after(30, self.refresh)

    def show(self, point, title, detail=""):
        with self.lock:
            self.pending = (point, title, detail)

    def hide(self):
        with self.lock:
            self.pending = None

    def refresh(self):
        with self.lock:
            state = self.pending
        if state != self.current:
            self.current = state
            if state is None:
                self.window.withdraw()
            else:
                point, title, detail = state
                self.title.configure(text=title)
                self.detail.configure(text=detail)
                self.window.update_idletasks()
                width, height = self.window.winfo_reqwidth(), self.window.winfo_reqheight()
                try:
                    x, y = tooltip_position(point, self.desktop.bounds(point, work_area=True), (width, height))
                    self.window.deiconify()
                    self.desktop.user32.SetWindowPos(self.handle, wintypes.HWND(-1), x, y, width, height, 0x0050)
                except OSError:
                    self.window.withdraw()
        self.window.after(30, self.refresh)


class WindowsDesktop:
    class MonitorInfo(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("monitor", wintypes.RECT), ("work", wintypes.RECT), ("flags", wintypes.DWORD)]

    class CursorInfo(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("flags", wintypes.DWORD), ("cursor", wintypes.HANDLE), ("point", wintypes.POINT)]

    def __init__(self):
        from PIL import Image, ImageDraw, ImageGrab

        self.image_new = Image.new
        self.image_grab = ImageGrab
        self.image_draw = ImageDraw
        self.capture_layered = False
        self.user32 = ctypes.WinDLL("user32", use_last_error=True)
        self.user32.GetPhysicalCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
        self.user32.GetPhysicalCursorPos.restype = wintypes.BOOL
        self.user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
        self.user32.GetAsyncKeyState.restype = ctypes.c_short
        self.user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
        self.user32.MonitorFromPoint.restype = wintypes.HANDLE
        self.user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(self.MonitorInfo)]
        self.user32.GetMonitorInfoW.restype = wintypes.BOOL
        self.user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        self.user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        self.user32.GetCursorInfo.argtypes = [ctypes.POINTER(self.CursorInfo)]
        self.user32.GetCursorInfo.restype = wintypes.BOOL
        self.user32.LoadCursorW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
        self.user32.LoadCursorW.restype = wintypes.HANDLE
        self.text_cursor = self.user32.LoadCursorW(None, 32513)  # IDC_IBEAM

    def sample(self):
        point = wintypes.POINT()
        pointer = (point.x, point.y) if self.user32.GetPhysicalCursorPos(ctypes.byref(point)) else None
        shift = self.user32.GetAsyncKeyState(0x10) < 0
        return pointer, shift and self.user32.GetAsyncKeyState(0x77) < 0, shift and self.user32.GetAsyncKeyState(0x78) < 0

    def selection_input(self):
        key = self.user32.GetAsyncKeyState
        keyboard = (key(0x10) < 0 and any(key(code) < 0 for code in (0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28))) or (
            key(0x11) < 0 and key(0x41) < 0)
        return key(1) < 0, keyboard

    def at_text_cursor(self):
        info = self.CursorInfo(size=ctypes.sizeof(self.CursorInfo))
        return bool(self.text_cursor and self.user32.GetCursorInfo(ctypes.byref(info)) and info.cursor == self.text_cursor)

    def bounds(self, point, work_area=False):
        monitor = self.user32.MonitorFromPoint(wintypes.POINT(*point), 0)
        info = self.MonitorInfo(size=ctypes.sizeof(self.MonitorInfo))
        if not monitor or not self.user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            raise OSError("The pointer is outside the visible desktop.")
        rect = info.work if work_area else info.monitor
        return rect.left, rect.top, rect.right, rect.bottom

    def capture(self, point, wide=False, control_bounds=None, image_bounds=None, text_hint=False, fingerprint=False):
        previous = self.user32.SetThreadDpiAwarenessContext(PER_MONITOR_AWARE_V2)
        try:
            monitor = self.bounds(point)
            box = screen_region(point, monitor, (1900, 1100) if wide else (900, 570))
            picture = visible_region(image_bounds, monitor) if wide else None
            if picture:
                box = (min(box[0], picture[0]), min(box[1], picture[1]), max(box[2], picture[2]), max(box[3], picture[3]))
            image = self.image_grab.grab(bbox=box, all_screens=True, include_layered_windows=self.capture_layered)
            visual_key = ""
            if picture:
                detail = image.crop((picture[0] - box[0], picture[1] - box[1], picture[2] - box[0], picture[3] - box[1]))
                detail.thumbnail((1100, 760))
                if fingerprint:
                    visual_key = f"{detail.width}x{detail.height}:{sha256(detail.tobytes()).hexdigest()}"
            x, y = point[0] - box[0], point[1] - box[1]
            draw = self.image_draw.Draw(image)
            if picture or (control_bounds and not text_hint):
                left, top, right, bottom = picture or control_bounds
                outline = (left - box[0] - 3, top - box[1] - 3, right - box[0] + 2, bottom - box[1] + 2)
                draw.rectangle(outline, outline="#081017", width=5)
                draw.rectangle(outline, outline="#6ff6ff", width=2)
            draw_pointer(draw, (x, y), compact=text_hint)
            if wide:
                if not picture:
                    close = screen_region(point, box, (260, 72)) if text_hint else detail_region(point, box, control_bounds)
                    detail = image.crop((close[0] - box[0], close[1] - box[1], close[2] - box[0], close[3] - box[1]))
                    if text_hint:
                        detail = detail.resize((detail.width * 2, detail.height * 2))
                image.thumbnail((700, 470))
                combined = self.image_new("RGB", (detail.width + image.width + 12, max(detail.height, image.height) + 27), "#112531")
                labels = self.image_draw.Draw(combined)
                detail_title = "Full image" if picture else "Word under pointer" if text_hint else "Pointer close-up"
                labels.text((8, 5), detail_title, fill="#a7eeff")
                labels.text((detail.width + 20, 5), "Wider context", fill="#a7eeff")
                combined.paste(detail, (0, 27))
                combined.paste(image, (detail.width + 12, 27))
                image = combined
            output = BytesIO()
            image.save(output, format="JPEG", quality=86 if text_hint else 84)
            return (output.getvalue(), visual_key) if fingerprint else output.getvalue()
        finally:
            if previous:
                self.user32.SetThreadDpiAwarenessContext(previous)


@dataclass
class HoverTracker:
    anchor: tuple | None = None
    moved_at: float = 0
    last_event: float = -10
    armed: bool = False
    sent: bool = False
    key_down: bool = False
    bounds: tuple | None = None

    def rearm(self, point, now):
        self.anchor, self.moved_at = point, now
        self.armed, self.sent, self.bounds = True, False, None

    def update(self, point, hotkey, now, allow_hover=True):
        pressed = hotkey and not self.key_down
        self.key_down = hotkey
        if point is None:
            self.anchor = None
            self.armed = False
            self.sent = False
            self.bounds = None
            return None
        if self.anchor is None:
            self.anchor, self.moved_at, self.armed = point, now + 0.08, True
        elif not same_hover_target(self.anchor, point, self.bounds):
            self.rearm(point, now)
        if pressed or (allow_hover and self.armed and not self.sent
                       and now - self.moved_at >= HOVER_SECONDS and now - self.last_event >= 0.46):
            self.anchor = point
            self.sent = True
            self.last_event = now
            return "hotkey" if pressed else "hover"
        return None


@dataclass
class SelectionGesture:
    down_at: tuple | None = None
    click_at: tuple | None = None
    clicked: float = -10
    dragged: bool = False
    keyboard: bool = False

    def update(self, point, mouse_down, keyboard, now):
        finished_key_selection = self.keyboard and not keyboard
        self.keyboard = keyboard
        if point is None:
            self.down_at = None
            return None
        if mouse_down:
            if self.down_at is None:
                self.down_at, self.dragged = point, False
            elif math.dist(self.down_at, point) >= 7:
                self.dragged = True
        elif self.down_at is not None:
            dragged = self.dragged or math.dist(self.down_at, point) >= 7
            double_click = self.click_at and now - self.clicked <= 0.55 and math.dist(self.click_at, point) <= 8
            self.down_at = None
            self.click_at, self.clicked = (None if dragged or double_click else point), now
            if dragged or double_click:
                return "mouse"
        return "keyboard" if finished_key_selection else None


@dataclass
class CaptureTarget:
    point: tuple
    created_at: float
    control_bounds: tuple | None = None
    image_bounds: tuple | None = None
    text_hint: bool = False
    available: set = field(default_factory=lambda: {"crop", "wide"})


@dataclass
class Share:
    key: str
    origin: str
    expires: float
    streaming: bool = False
    targets: dict = field(default_factory=dict)
    hover: bool = True
    paused: bool = False
    latest_target: str = ""
    latest_point: tuple | None = None
    latest_bounds: tuple | None = None
    latest_kind: str = ""
    latest_title: str = ""
    presentation_revision: int = -1


class CompanionServer(ThreadingHTTPServer):
    def __init__(self, desktop, origins, trusted, pairing_code, port=PORT, tooltip=None, lookup=None, approve=None):
        self.desktop = desktop
        self.origins = origins
        self.trusted = trusted
        self.pairing_code = pairing_code
        self.tooltip = tooltip
        self.lookup = lookup
        self.approve = approve
        self.lock = Lock()
        self.share = None
        super().__init__(("127.0.0.1", port), Handler)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_args):
        # Requests carry temporary access capabilities. Keep the console free of request logs.
        pass

    def allowed_origin(self):
        origin = self.headers.get("Origin")
        return origin if self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}" and origin in self.server.origins else None

    def cors(self):
        origin = self.allowed_origin()
        if origin:
            self.send_header("Access-Control-Allow-Origin", origin)
        self.send_header("Vary", "Origin")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")

    def respond(self, status, data, mime="application/json", visual_key=""):
        body = json.dumps(data).encode() if mime == "application/json" else data
        self.send_response(status)
        self.cors()
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        if visual_key:
            self.send_header("Access-Control-Expose-Headers", "X-Jarvis-Visual-Key")
            self.send_header("X-Jarvis-Visual-Key", visual_key)
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        if not self.allowed_origin():
            self.respond(403, {"detail": "This site is not allowed to use the desktop companion."})
            return
        self.send_response(204)
        self.cors()
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type, X-Jarvis-Session")
        if self.headers.get("Access-Control-Request-Private-Network") == "true":
            self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_POST(self):
        origin = self.allowed_origin()
        if not origin:
            self.respond(403, {"detail": "This site is not allowed to use the desktop companion."})
            return
        if self.path == "/options" or self.path.startswith("/present/"):
            self.update_presentation()
            return
        if self.path != "/session":
            self.respond(404, {"detail": "Unknown desktop operation."})
            return
        supplied = self.headers.get("Authorization", "").encode()
        if origin not in self.server.trusted and not secrets.compare_digest(supplied, f"Bearer {self.server.pairing_code}".encode()):
            if supplied or self.server.approve is None:
                self.respond(401, {"detail": "Enter the pairing code shown in the desktop companion window."})
                return
            if not self.server.approve(origin):
                self.respond(403, {"detail": "Allow Screen Explainer in the Windows prompt, then try again."})
                return
        with self.server.lock:
            now = monotonic()
            active = self.server.share
            if active and active.expires > now:
                share = None
            else:
                share = Share(secrets.token_urlsafe(32), origin, now + 15)
                self.server.share = share
        if not share:
            self.respond(409, {"detail": "Desktop sharing is active in another tab. Stop it there or press Shift+F9."})
            return
        self.respond(201, {"session": share.key})

    def update_presentation(self):
        if not self.active_share():
            self.respond(403, {"detail": "Start desktop sharing first."})
            return
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 4096:
                self.close_connection = True
                raise ValueError
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise ValueError
        except (ValueError, UnicodeError):
            self.respond(400, {"detail": "Invalid desktop tooltip update."})
            return
        with self.server.lock:
            share = self.active_share()
            if share and self.path == "/options":
                if isinstance(body.get("hover"), bool):
                    share.hover = body["hover"]
                    if not share.hover and self.server.tooltip:
                        self.server.tooltip.hide()
                if isinstance(body.get("pause"), bool):
                    share.paused = body["pause"]
            elif (share and self.path == f"/present/{share.latest_target}" and share.latest_point and self.server.tooltip
                  and isinstance(body.get("text"), str) and type(body.get("revision")) is int
                  and body["revision"] > share.presentation_revision):
                share.presentation_revision = body["revision"]
                text = " ".join(body["text"].split())[:430]
                self.server.tooltip.show(share.latest_point, share.latest_title, text)
        self.respond(200, {"active": bool(share)})

    def active_share(self):
        candidate = self.server.share
        supplied = self.headers.get("X-Jarvis-Session", "").encode()
        if (candidate and candidate.expires > monotonic() and candidate.origin == self.allowed_origin()
                and secrets.compare_digest(candidate.key.encode(), supplied)):
            return candidate
        return None

    def do_DELETE(self):
        if self.path != "/session":
            self.respond(404, {"detail": "Unknown desktop operation."})
            return
        with self.server.lock:
            share = self.active_share()
            if share:
                self.server.share = None
                if self.server.tooltip:
                    self.server.tooltip.hide()
        self.respond(200 if share else 403, {"stopped": bool(share)})

    def do_GET(self):
        with self.server.lock:
            share = self.active_share()
        if not share:
            self.respond(403, {"detail": "Start a new desktop sharing session first."})
        elif self.path == "/events":
            self.events(share)
        elif self.path.startswith("/frame/"):
            self.frame(share, self.path.removeprefix("/frame/"))
        elif self.path.startswith("/context/"):
            self.frame(share, self.path.removeprefix("/context/"), wide=True)
        else:
            self.respond(404, {"detail": "Unknown desktop operation."})

    def frame(self, share, target, wide=False):
        with self.server.lock:
            event = share.targets.get(target) if self.active_share() is share else None
            mode = "wide" if wide else "crop"
            if event and mode in event.available:
                event.available.remove(mode)
            else:
                event = None
        if not event or monotonic() - event.created_at > 8:
            self.respond(410, {"detail": "That pointer target expired. Point at it again."})
            return
        visual_key = ""
        try:
            if wide and event.image_bounds:
                image, visual_key = self.server.desktop.capture(event.point, wide=True, control_bounds=event.control_bounds,
                                                                image_bounds=event.image_bounds, fingerprint=True)
            elif event.control_bounds or event.image_bounds or event.text_hint:
                image = self.server.desktop.capture(event.point, wide=wide, control_bounds=event.control_bounds,
                                                    image_bounds=event.image_bounds, text_hint=event.text_hint)
            else:
                image = self.server.desktop.capture(event.point, wide=True) if wide else self.server.desktop.capture(event.point)
        except OSError:
            with self.server.lock:
                if self.active_share() is share:
                    event.available.add(mode)
            self.respond(422, {"detail": "Windows could not capture that part of the desktop."})
            return
        if self.active_share() is share:
            self.respond(200, image, "image/jpeg", visual_key=visual_key)
        else:
            self.respond(403, {"detail": "Desktop sharing stopped."})

    def send_event(self, data):
        self.wfile.write((json.dumps(data) + "\n").encode())
        self.wfile.flush()

    def events(self, share):
        with self.server.lock:
            active = not share.streaming and self.active_share() is share
            if active:
                share.streaming = True
                share.expires = monotonic() + SESSION_SECONDS
        if not active:
            self.respond(409, {"detail": "This screen session is already active."})
            return
        self.send_response(200)
        self.cors()
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        tracker = HoverTracker()
        gestures = SelectionGesture()
        heartbeat = 0
        pending_selection = None
        selection_hold = 0
        selection_point = None
        last_selection = ""
        try:
            while self.active_share() is share:
                now = monotonic()
                point, explain, stop = self.server.desktop.sample()
                if stop:
                    break
                mouse_down, selection_key = self.server.desktop.selection_input()
                gesture = gestures.update(point, mouse_down, selection_key, now)
                if gesture and not share.paused:
                    pending_selection = (gesture, now + 0.065)
                selected_text = ""
                selection_view = False
                if pending_selection and point and not mouse_down and now >= pending_selection[1]:
                    source, _ = pending_selection
                    pending_selection = None
                    text_cursor = self.server.desktop.at_text_cursor()
                    lookup_source = "mouse-text" if source == "mouse" and text_cursor else source
                    selected = self.server.lookup.read(point, lookup_source) if self.server.lookup else None
                    selected_text = " ".join((selected or {}).get("text", "").split())[:SELECTION_MAX]
                    selection_view = not selected_text and not (selected or {}).get("protected") and text_cursor
                    if selected_text == last_selection and now < selection_hold:
                        selected_text = ""
                with self.server.lock:
                    if selection_point and point and math.dist(point, selection_point) > 45:
                        selection_hold, selection_point = 0, None
                    near_target = (same_hover_target(share.latest_point, point, share.latest_bounds) if share.latest_kind == "hover"
                                   else point is not None and share.latest_point is not None and (
                                       contains_point(share.latest_bounds, point, padding=6) or math.dist(point, share.latest_point) <= 40))
                    hover_left = False
                    if share.latest_point and not share.paused and now >= selection_hold and not near_target:
                        share.latest_point = None
                        if share.latest_kind == "hover":
                            hover_left = True
                            share.targets.pop(share.latest_target, None)
                        if self.server.tooltip:
                            self.server.tooltip.hide()
                if hover_left:
                    self.send_event({"kind": "hover-left"})
                kind = tracker.update(point, explain, now, allow_hover=share.hover and not share.paused
                                      and not mouse_down and not pending_selection and now >= selection_hold)
                if selected_text or selection_view:
                    kind = "selection"
                    tracker.sent = True
                    tracker.bounds = None
                    last_selection = selected_text
                    selection_hold = now + 2.5
                    selection_point = point
                if kind:
                    target = secrets.token_urlsafe(12)
                    text_hint = kind != "selection" and self.server.desktop.at_text_cursor()
                    control = None if kind == "selection" or not self.server.lookup else self.server.lookup.read(point, prefer_word=text_hint)
                    if (control or {}).get("protected"):
                        continue
                    if text_hint and not (control or {}).get("image_bounds") and not (control or {}).get("word"):
                        control = {"content_type": "text"}
                    visual_text = bool((control or {}).get("word")) or (control or {}).get("content_type") == "text"
                    image_bounds = (control or {}).get("image_bounds")
                    bounds = (control or {}).get("bounds") or image_bounds
                    if visual_text and not (control or {}).get("word"):
                        # A paragraph's rectangle would also contain the next word.
                        bounds = None
                    if kind == "hover":
                        current_point, _, _ = self.server.desktop.sample()
                        if not same_hover_target(point, current_point, bounds):
                            tracker.rearm(current_point, monotonic())
                            continue
                    tracker.bounds = bounds
                    title = "Selected text" if kind == "selection" else (control or {}).get("word") or control_label(control) or "Screen Explainer"
                    with self.server.lock:
                        if self.active_share() is not share:
                            break
                        share.targets = {key: event for key, event in share.targets.items() if now - event.created_at < 8}
                        share.targets[target] = CaptureTarget(point, now, bounds, image_bounds, visual_text)
                        share.latest_target, share.latest_point, share.latest_title = target, point, title
                        share.latest_bounds = bounds
                        share.latest_kind = kind
                        share.presentation_revision = -1
                        if self.server.tooltip:
                            self.server.tooltip.show(point, title, "Finding the meaning…")
                    self.send_event({"kind": kind, "target": target, "control": control, "selected_text": selected_text})
                elif now - heartbeat > 2:
                    self.send_event({"kind": "ready"})
                    heartbeat = now
                sleep(0.04)
            self.send_event({"kind": "stopped"})
        except (BrokenPipeError, ConnectionError, OSError):
            pass
        finally:
            with self.server.lock:
                if self.server.share is share:
                    self.server.share = None
                    if self.server.tooltip:
                        self.server.tooltip.hide()


def web_origin(value):
    url = urlsplit(value)
    can_connect = url.scheme == "https" or (url.scheme == "http" and url.hostname in {"localhost", "127.0.0.1"})
    if can_connect and url.hostname and not url.username and not url.password and not url.query and not url.fragment and url.path in {"", "/"}:
        return f"{url.scheme}://{url.netloc.lower()}"
    raise argparse.ArgumentTypeError("Use the HTTPS origin of your Jarvis app or its localhost URL.")


def windows_message(message, flags):
    box = ctypes.WinDLL("user32").MessageBoxW
    box.argtypes = [wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.UINT]
    box.restype = ctypes.c_int
    return box(None, message, "Jarvis Screen Explainer", flags | 0x00050000)  # Foreground and topmost.


class WindowsApproval:
    registry_key = r"Software\Jarvis\ScreenExplainer"

    def __init__(self):
        self.lock = Lock()

    def __call__(self, origin):
        import winreg

        if origin != LIVE_ORIGIN or not self.lock.acquire(blocking=False):
            return False
        try:
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.registry_key) as key:
                    if winreg.QueryValueEx(key, origin) == (1, winreg.REG_DWORD):
                        return True
            except OSError:
                pass
            result = windows_message(
                f"Allow {LIVE_ORIGIN} to use Screen Explainer on this PC?\n\n"
                "While Screen Explainer is active, Jarvis sends selected text and cropped screenshots "
                "of the items you point at to explain them. Press Shift+F9 to stop a session.",
                0x00000124,  # Yes/No, question icon, No selected by default.
            )
            if result != 6:  # IDYES
                return False
            try:
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, self.registry_key) as key:
                    winreg.SetValueEx(key, origin, 0, winreg.REG_DWORD, 1)
            except OSError:
                pass  # An approved connection can proceed even if Windows cannot remember it.
            return True
        finally:
            self.lock.release()


def claim_installed_instance():
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    kernel.CreateMutexW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.CreateMutexW(None, False, r"Local\JarvisScreenExplainer.App")
    error = ctypes.get_last_error()
    if not handle:
        raise ctypes.WinError(error)
    if error == 183:  # ERROR_ALREADY_EXISTS
        kernel.CloseHandle(handle)
        return None
    # Keep the mutex open for the lifetime of the installed companion process.
    return handle


def verify_installed_runtime():
    import tkinter

    tkinter.Tcl()
    WindowsDesktop()
    lookup = ControlLookup()
    deadline = monotonic() + 15
    while not lookup.available and monotonic() < deadline:
        sleep(0.05)
    return lookup.available


def main():
    installed = getattr(sys, "frozen", False)
    parser = argparse.ArgumentParser(description=__doc__)
    if installed:
        parser.add_argument("launch_url", nargs="?")
        parser.add_argument("--self-test", action="store_true", help=argparse.SUPPRESS)
    else:
        parser.add_argument("--origin", type=web_origin, action="append", help="Exact HTTPS origin of the hosted Jarvis app.")
        parser.add_argument("--trust-local-origin", action="store_true", help="Allow locally running Jarvis on port 8000 or 5173 without a pairing code.")
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("Screen Explainer currently requires Windows.")
    if installed and args.self_test:
        try:
            raise SystemExit(0 if verify_installed_runtime() else 1)
        except Exception:
            raise SystemExit(1)
    origins = {LIVE_ORIGIN} if installed else set(args.origin or LOCAL_ORIGINS)
    trusted = LOCAL_ORIGINS & origins if not installed and args.trust_local_origin else set()
    approve = WindowsApproval() if installed else None
    pairing_code = secrets.token_urlsafe(18)
    try:
        if installed:
            if args.launch_url not in (None, LAUNCH_URL, LAUNCH_URL + "/"):
                return
            if not claim_installed_instance():
                return
        set_process_dpi = ctypes.WinDLL("user32").SetProcessDpiAwarenessContext
        set_process_dpi.argtypes = [ctypes.c_void_p]
        set_process_dpi.restype = wintypes.BOOL
        set_process_dpi(PER_MONITOR_AWARE_V2)
        desktop = WindowsDesktop()
        desktop.user32.SetThreadDpiAwarenessContext(PER_MONITOR_AWARE_V2)
        tooltip = PointerTooltip(desktop)
        server = CompanionServer(desktop, origins, trusted, pairing_code, tooltip=tooltip, lookup=ControlLookup(), approve=approve)
    except ImportError:
        parser.error("Install Pillow with: py -m pip install Pillow")
    except OSError as error:
        if installed:
            windows_message(f"Could not start Screen Explainer.\n\n{error}", 0x00000010)
            return
        parser.error(f"Could not start the companion: {error}")
    print(f"Jarvis Screen Explainer is listening on 127.0.0.1:{PORT}.", flush=True)
    if not installed and origins - trusted:
        print(f"Pairing code: {pairing_code}", flush=True)
    print("Start Screen Explainer in Jarvis. Hover or highlight text to explain it. Shift+F9 stops the session.", flush=True)
    with server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            tooltip.window.mainloop()
        except KeyboardInterrupt:
            pass
        finally:
            server.shutdown()


if __name__ == "__main__":
    main()
