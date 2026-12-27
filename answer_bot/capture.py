# -*- coding: utf-8 -*-
"""窗口/屏幕/Chrome CDP 截图，以及 DPI 与窗口查找。"""
from __future__ import annotations

import base64
import ctypes
import io
import json
import sys
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageGrab

_DPI_DONE = False


def set_dpi_awareness() -> None:
    """必须在导入 pyautogui 之前调用，保证 Win32 坐标与鼠标坐标一致。"""
    global _DPI_DONE
    if _DPI_DONE:
        return
    if sys.platform == "win32":
        try:
            ok = ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
            if ok:
                _DPI_DONE = True
                return
        except Exception:
            pass
        try:
            # 0 = S_OK；若已被设置过（E_ACCESSDENIED）也无需再试
            hr = ctypes.windll.shcore.SetProcessDpiAwareness(2)
            if hr == 0:
                _DPI_DONE = True
                return
        except Exception:
            pass
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
    _DPI_DONE = True


class CaptureError(RuntimeError):
    pass


@dataclass
class WindowInfo:
    hwnd: int
    title: str
    class_name: str
    rect: Tuple[int, int, int, int]
    visible: bool

    @property
    def width(self) -> int:
        return max(0, self.rect[2] - self.rect[0])

    @property
    def height(self) -> int:
        return max(0, self.rect[3] - self.rect[1])

    @property
    def area(self) -> int:
        return self.width * self.height

    def as_dict(self) -> Dict[str, Any]:
        return {
            "hwnd": self.hwnd,
            "title": self.title,
            "class_name": self.class_name,
            "rect": list(self.rect),
            "width": self.width,
            "height": self.height,
            "visible": self.visible,
        }


@dataclass
class CaptureFrame:
    image: Image.Image
    origin_x: int
    origin_y: int
    scale_x: float
    scale_y: float
    source: str
    hwnd: Optional[int] = None
    title: str = ""
    rect: Optional[Tuple[int, int, int, int]] = None
    warnings: List[str] = field(default_factory=list)

    def to_screen(self, img_x: float, img_y: float) -> Tuple[float, float]:
        return (self.origin_x + img_x * self.scale_x,
                self.origin_y + img_y * self.scale_y)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "source": self.source,
            "origin": [self.origin_x, self.origin_y],
            "scale": [self.scale_x, self.scale_y],
            "size": list(self.image.size),
            "hwnd": self.hwnd,
            "title": self.title,
            "rect": list(self.rect) if self.rect else None,
            "warnings": list(self.warnings),
        }


def list_windows(require_visible: bool = True) -> List[WindowInfo]:
    import win32gui

    rows: List[WindowInfo] = []

    def _cb(hwnd: int, _extra: Any) -> None:
        if require_visible and not win32gui.IsWindowVisible(hwnd):
            return
        title = win32gui.GetWindowText(hwnd) or ""
        if not title:
            return
        try:
            l, t, r, b = win32gui.GetWindowRect(hwnd)
        except Exception:
            return
        if r <= l or b <= t:
            return
        rows.append(WindowInfo(
            hwnd=hwnd,
            title=title,
            class_name=win32gui.GetClassName(hwnd) or "",
            rect=(int(l), int(t), int(r), int(b)),
            visible=bool(win32gui.IsWindowVisible(hwnd)),
        ))

    win32gui.EnumWindows(_cb, None)
    return rows


def _pick(windows: Sequence[WindowInfo], pick: str) -> WindowInfo:
    if pick == "first":
        return windows[0]
    return max(windows, key=lambda w: w.area)


def find_window(cfg: Dict[str, Any]) -> Optional[WindowInfo]:
    """按标题关键字、类名、排除词查找窗口；同条件取面积最大者。"""
    target = cfg.get("target", {})
    keywords = [str(x) for x in (target.get("window_keywords") or []) if str(x).strip()]
    excludes = [str(x).lower() for x in (target.get("exclude_keywords") or []) if str(x).strip()]
    class_needle = str(target.get("class_contains") or "").strip().lower()
    pick = str(target.get("pick") or "largest").lower()

    hwnd_override = target.get("hwnd")
    if hwnd_override:
        for win in list_windows(require_visible=False):
            if win.hwnd == int(hwnd_override):
                return win
        return None

    visible = list_windows(require_visible=True)
    all_wins = list_windows(require_visible=False)
    for pool in (visible, all_wins):
        base = []
        for win in pool:
            if class_needle and class_needle not in win.class_name.lower():
                continue
            if any(ex in win.title.lower() for ex in excludes):
                continue
            base.append(win)
        if not base:
            continue
        if keywords:
            for kw in keywords:
                k = kw.lower()
                matches = [w for w in base if k in w.title.lower()]
                if matches:
                    return _pick(matches, pick)
            return _pick(base, pick)
        return _pick(base, pick)
    return None


def _blank_stats(img: Image.Image) -> Tuple[float, float]:
    gray = np.asarray(img.convert("L"), dtype=np.uint8)
    if gray.size == 0:
        return 0.0, 0.0
    return float(gray.mean()), float(gray.std())


def _virtual_screen_rect() -> Tuple[int, int, int, int]:
    if sys.platform != "win32":
        return (0, 0, 0, 0)
    user32 = ctypes.windll.user32
    vx = int(user32.GetSystemMetrics(76))
    vy = int(user32.GetSystemMetrics(77))
    vw = int(user32.GetSystemMetrics(78))
    vh = int(user32.GetSystemMetrics(79))
    return vx, vy, vw, vh


def _grab_bbox(left: int, top: int, right: int, bottom: int) -> Tuple[Image.Image, int, int]:
    """截取屏幕上的矩形（裁剪到虚拟桌面范围），返回图像与左上角屏幕坐标。"""
    if sys.platform != "win32":
        img = ImageGrab.grab(bbox=(left, top, right, bottom))
        return img.convert("RGB"), int(left), int(top)
    vx, vy, vw, vh = _virtual_screen_rect()
    if vw <= 0 or vh <= 0:
        vx, vy, vw, vh = 0, 0, 0, 0
    l2, t2 = max(left, vx), max(top, vy)
    r2, b2 = min(right, vx + vw), min(bottom, vy + vh)
    if r2 <= l2 or b2 <= t2:
        img = ImageGrab.grab()
        return img.convert("RGB"), 0, 0
    try:
        img = ImageGrab.grab(bbox=(l2, t2, r2, b2), all_screens=True)
    except Exception:
        img = ImageGrab.grab(bbox=(l2, t2, r2, b2))
    return img.convert("RGB"), int(l2), int(t2)


def capture_window(hwnd: int,
                   allow_screen_fallback: bool = True,
                   blank_mean_threshold: float = 15.0,
                   blank_std_threshold: float = 0.8) -> CaptureFrame:
    """PrintWindow(PW_RENDERFULLCONTENT) 截窗口；失败/黑屏时可选屏幕回退。"""
    import win32gui
    import win32ui

    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    w, h = int(right - left), int(bottom - top)
    if w <= 1 or h <= 1:
        raise CaptureError(f"窗口尺寸异常: hwnd={hwnd}, rect={(left, top, right, bottom)}")

    title = win32gui.GetWindowText(hwnd) or ""
    warnings: List[str] = []
    img: Optional[Image.Image] = None
    hwnd_dc = save_dc = mfc_dc = bmp = None
    try:
        hwnd_dc = win32gui.GetWindowDC(hwnd)
        mfc_dc = win32ui.CreateDCFromHandle(hwnd_dc)
        save_dc = mfc_dc.CreateCompatibleDC()
        bmp = win32ui.CreateBitmap()
        bmp.CreateCompatibleBitmap(mfc_dc, w, h)
        save_dc.SelectObject(bmp)
        ok = ctypes.windll.user32.PrintWindow(hwnd, save_dc.GetSafeHdc(), 2)
        if not ok:
            warnings.append("PrintWindow 返回 0，继续尝试读取位图")
        info = bmp.GetInfo()
        bits = bmp.GetBitmapBits(True)
        img = Image.frombuffer("RGB", (info["bmWidth"], info["bmHeight"]),
                               bits, "raw", "BGRX", 0, 1).copy()
    except Exception as exc:
        warnings.append(f"PrintWindow 失败: {exc}")
    finally:
        try:
            if bmp is not None:
                win32gui.DeleteObject(bmp.GetHandle())
        except Exception:
            pass
        try:
            if save_dc is not None:
                save_dc.DeleteDC()
        except Exception:
            pass
        try:
            if mfc_dc is not None:
                mfc_dc.DeleteDC()
        except Exception:
            pass
        try:
            if hwnd_dc is not None:
                win32gui.ReleaseDC(hwnd, hwnd_dc)
        except Exception:
            pass

    if img is not None:
        mean, std = _blank_stats(img)
        if mean < blank_mean_threshold or std < blank_std_threshold:
            warnings.append(f"PrintWindow 结果近似空白(mean={mean:.2f}, std={std:.2f})")
            if allow_screen_fallback:
                try:
                    img2, ox, oy = _grab_bbox(int(left), int(top), int(right), int(bottom))
                    warnings.append("已回退到屏幕截图（确保目标窗口可见，或用 CDP 模式）")
                    return CaptureFrame(img2, ox, oy, 1.0, 1.0, "screen-fallback", hwnd,
                                        title, (left, top, right, bottom), warnings)
                except Exception as exc:
                    warnings.append(f"屏幕回退失败: {exc}")
        return CaptureFrame(img, int(left), int(top), 1.0, 1.0, "window", hwnd,
                            title, (left, top, right, bottom), warnings)

    if not allow_screen_fallback:
        raise CaptureError("PrintWindow 失败且未启用屏幕回退")
    img, ox, oy = _grab_bbox(int(left), int(top), int(right), int(bottom))
    warnings.append("PrintWindow 完全失败，已回退到屏幕截图")
    return CaptureFrame(img, ox, oy, 1.0, 1.0, "screen-fallback", hwnd,
                        title, (left, top, right, bottom), warnings)


def capture_screen() -> CaptureFrame:
    img = ImageGrab.grab()
    img = img.convert("RGB")
    return CaptureFrame(img, 0, 0, 1.0, 1.0, "screen")


# ---------------------------------------------------------------------------
# Chrome DevTools Protocol 截图（可选；需要 Chrome 以 --remote-debugging-port 启动）
# ---------------------------------------------------------------------------

def _cdp_targets(endpoint: str, timeout: float = 8.0) -> List[Dict[str, Any]]:
    import requests
    endpoint = endpoint.rstrip("/")
    resp = requests.get(f"{endpoint}/json/list", timeout=timeout)
    resp.raise_for_status()
    data = resp.json()
    if not isinstance(data, list):
        raise CaptureError("CDP /json/list 返回格式异常")
    return data


def _cdp_pick_target(endpoint: str, title_keyword: str = "", timeout: float = 8.0) -> Dict[str, Any]:
    targets = _cdp_targets(endpoint, timeout=timeout)
    pages = [t for t in targets
             if t.get("type") == "page"
             and str(t.get("url", "")).startswith(("http://", "https://", "file://"))]
    if title_keyword:
        k = title_keyword.lower()
        pages = [t for t in pages if k in str(t.get("title", "")).lower()]
    if not pages:
        raise CaptureError("CDP 未找到可用 page target")
    return pages[0]


def _ws_call(ws_url: str, method: str, params: Optional[Dict[str, Any]] = None,
             timeout: float = 10.0) -> Dict[str, Any]:
    import websocket  # websocket-client

    ws = websocket.create_connection(ws_url, timeout=timeout)
    try:
        msg = {"id": 1, "method": method}
        if params:
            msg["params"] = params
        ws.send(json.dumps(msg))
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            raw = ws.recv()
            if not raw:
                continue
            data = json.loads(raw)
            if data.get("id") == 1:
                if "error" in data:
                    raise CaptureError(f"CDP {method} 失败: {data['error']}")
                return data.get("result", {})
        raise CaptureError(f"CDP {method} 超时")
    finally:
        try:
            ws.close()
        except Exception:
            pass


def capture_cdp(cfg: Dict[str, Any]) -> CaptureFrame:
    cdp = cfg.get("cdp", {})
    endpoint = str(cdp.get("endpoint") or "http://127.0.0.1:9222")
    title_keyword = str(cdp.get("title_keyword") or "")
    target = _cdp_pick_target(endpoint, title_keyword=title_keyword)
    ws_url = target.get("webSocketDebuggerUrl")
    if not ws_url:
        raise CaptureError("CDP target 缺少 webSocketDebuggerUrl")
    result = _ws_call(ws_url, "Page.captureScreenshot",
                      {"format": "png", "fromSurface": True, "captureBeyondViewport": False},
                      timeout=float(cdp.get("timeout") or 10.0))
    data = result.get("data")
    if not data:
        raise CaptureError("CDP 截图返回空数据")
    img = Image.open(io.BytesIO(base64.b64decode(data))).convert("RGB")

    warnings: List[str] = []
    origin = cdp.get("origin")
    scale = cdp.get("scale")
    if origin is not None and scale is not None:
        ox, oy = int(origin[0]), int(origin[1])
        sx, sy = float(scale), float(scale)
    elif cdp.get("assume_fullscreen", True):
        user32 = ctypes.windll.user32
        sw, sh = int(user32.GetSystemMetrics(0)), int(user32.GetSystemMetrics(1))
        sx = sw / max(1, img.width)
        sy = sh / max(1, img.height)
        ox, oy = 0, 0
        if abs(sx - 1.0) < 0.01 and abs(sy - 1.0) < 0.01:
            sx = sy = 1.0
        else:
            warnings.append(f"CDP 截图尺寸 {img.size} 与屏幕 {sw}x{sh} 不一致，已按比例映射；建议全屏 F11 或手填 cdp.origin/scale")
    else:
        ox, oy = 0, 0
        sx = sy = 1.0
        warnings.append("CDP 非全屏模式未标定 origin/scale，鼠标坐标可能不准确")

    return CaptureFrame(img, ox, oy, sx, sy, "cdp", None,
                        str(target.get("title", "")), None, warnings)


def capture_target(cfg: Dict[str, Any], logger: Any = None) -> Tuple[CaptureFrame, Optional[WindowInfo]]:
    """根据配置截图；window 模式返回目标窗口信息。"""
    mode = str(cfg.get("target", {}).get("mode") or "window").lower()
    if mode == "screen":
        return capture_screen(), None
    if mode == "cdp":
        return capture_cdp(cfg), None
    if mode != "window":
        raise CaptureError(f"未知截图模式: {mode}")

    win = find_window(cfg)
    if win is None:
        raise CaptureError("未找到目标窗口（检查 target.window_keywords / class_contains）")
    target_cfg = cfg.get("target", {})
    frame = capture_window(
        win.hwnd,
        allow_screen_fallback=bool(target_cfg.get("allow_screen_fallback", True)),
        blank_mean_threshold=float(target_cfg.get("blank_mean_threshold", 15.0)),
        blank_std_threshold=float(target_cfg.get("blank_std_threshold", 0.8)),
    )
    return frame, win
