# -*- coding: utf-8 -*-
"""全局热键模式：

  F9  = 开始新一轮；如果上一轮还在跑，会排队再跑一轮
  F10 = 暂停；当前轮会在 API 前/鼠标移动前停止，多选移动中也会停

只截当前屏幕（target.mode=screen），不管最前面是 WPS 还是 Chrome。
"""
from __future__ import annotations

import ctypes
import queue
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path
from typing import Any, Dict, Optional

_GA_ROOT = Path(__file__).resolve().parent.parent
if str(_GA_ROOT) not in sys.path:
    sys.path.insert(0, str(_GA_ROOT))

from answer_bot.capture import set_dpi_awareness  # noqa: E402
set_dpi_awareness()

try:
    if sys.stdout is not None:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if sys.stderr is not None:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from answer_bot.config import load_config  # noqa: E402
from answer_bot.runner import Runner, setup_logging  # noqa: E402

VK_F9 = 0x78
VK_F10 = 0x79
WM_HOTKEY = 0x0312
MOD_NOREPEAT = 0x4000
PM_REMOVE = 0x0001


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", wintypes.POINT),
    ]


class HotkeyApp:
    def __init__(self, cfg: Dict[str, Any], root: Path, logger: Any):
        self.cfg = cfg
        self.root = Path(root)
        self.logger = logger
        self.run_queue: "queue.Queue[int]" = queue.Queue()
        self.pause_event = threading.Event()
        self.stop_event = threading.Event()
        self.paused = False
        self.cycle_no = 0
        self.runner: Optional[Runner] = None
        self.worker: Optional[threading.Thread] = None

    # ----- 标志文件 -----
    def _touch_flag(self, name: str) -> None:
        try:
            (self.root / name).touch()
        except Exception:
            pass

    def _remove_flag(self, name: str) -> None:
        try:
            (self.root / name).unlink()
        except FileNotFoundError:
            pass
        except Exception:
            pass

    @staticmethod
    def _beep(freq: int) -> None:
        try:
            ctypes.windll.kernel32.Beep(int(freq), 80)
        except Exception:
            pass

    # ----- 启动 -----
    def start(self) -> None:
        # 热键模式固定全屏截图，不管前台是 WPS 还是 Chrome
        self.cfg.setdefault("target", {})["mode"] = "screen"
        self.logger.info("热键模式启动：只截当前屏幕；F9=开始/新一轮，F10=暂停")
        self.runner = Runner(self.cfg, self.root, logger=self.logger)
        self.runner.pause_check = lambda: self.pause_event.is_set()
        self.worker = threading.Thread(target=self._worker_loop, name="answer_bot_worker", daemon=True)
        self.worker.start()
        self.logger.info("准备就绪：按 F9 开始；按 F10 暂停")

    # ----- 热键动作 -----
    def on_f9(self) -> None:
        self.paused = False
        self.pause_event.clear()
        self._remove_flag("pause.flag")
        self.run_queue.put(1)
        self.logger.info("F9：开始新一轮（如果当前轮还在跑，会在结束后立刻再来一轮）")
        self._beep(880)

    def on_f10(self) -> None:
        self.paused = True
        self.pause_event.set()
        self._touch_flag("pause.flag")
        # 清掉已经排队的 F9，避免暂停后还启动下一轮
        while True:
            try:
                self.run_queue.get_nowait()
            except queue.Empty:
                break
        self.logger.info("F10：已暂停（当前轮会在 API 前/鼠标移动前停止）")
        self._beep(440)

    # ----- 工作线程 -----
    def _worker_loop(self) -> None:
        while not self.stop_event.is_set():
            try:
                self.run_queue.get(timeout=0.3)
            except queue.Empty:
                continue
            if self.paused or self.pause_event.is_set():
                continue
            if self.runner is None:
                continue
            if self.runner.stop_requested():
                self.logger.info("检测到 stop.flag，工作线程退出")
                self.stop_event.set()
                break
            self.cycle_no += 1
            try:
                self.runner.cycle(self.cycle_no)
            except Exception as exc:
                if exc.__class__.__name__ == "FailSafeException":
                    self.logger.info("pyautogui FailSafe 触发，自动暂停")
                    self.on_f10()
                else:
                    self.logger.exception("本轮异常: %s", exc)
        self.logger.info("工作线程退出")

    def shutdown(self) -> None:
        self.stop_event.set()
        self.pause_event.set()
        if self.worker is not None:
            self.worker.join(timeout=2.0)
        self._remove_flag("pause.flag")


import argparse
import os


def _register_hotkeys(user32: Any, logger: Any) -> bool:
    try:
        user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int,
                                          wintypes.UINT, wintypes.UINT]
        user32.RegisterHotKey.restype = wintypes.BOOL
        user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.UnregisterHotKey.restype = wintypes.BOOL
        user32.PeekMessageW.argtypes = [ctypes.POINTER(MSG), wintypes.HWND,
                                        wintypes.UINT, wintypes.UINT, wintypes.UINT]
        user32.PeekMessageW.restype = wintypes.BOOL
    except Exception:
        pass

    ok9 = bool(user32.RegisterHotKey(None, 1, MOD_NOREPEAT, VK_F9))
    ok10 = bool(user32.RegisterHotKey(None, 2, MOD_NOREPEAT, VK_F10))
    if not ok9:
        logger.error("F9 注册失败：可能被其他程序占用")
    if not ok10:
        logger.error("F10 注册失败：可能被其他程序占用")
    if not (ok9 and ok10):
        try:
            user32.UnregisterHotKey(None, 1)
            user32.UnregisterHotKey(None, 2)
        except Exception:
            pass
        return False
    logger.info("全局热键注册成功：F9=开始/新一轮，F10=暂停")
    return True


def _active_api(cfg: Dict[str, Any]):
    api = cfg.get("api", {})
    kind = str(api.get("kind") or "anthropic").lower()
    if kind == "openai":
        o = cfg.get("openai", {})
        base = str(o.get("base_url") or os.environ.get(str(o.get("base_url_env") or "")) or "")
        model = str(o.get("model") or os.environ.get(str(o.get("model_env") or "")) or "")
        key_env = str(o.get("api_key_env") or "OPENAI_API_KEY")
    else:
        base = str(api.get("base_url") or os.environ.get(str(api.get("base_url_env") or "")) or "")
        model = str(api.get("model") or os.environ.get(str(api.get("model_env") or "")) or "")
        key_env = str(api.get("api_key_env") or "ANTHROPIC_API_KEY")
    return kind, base, model, key_env


def _log_ai_target(cfg: Dict[str, Any], logger: Any) -> None:
    source = str(cfg.get("answer", {}).get("source") or "api")
    if source != "api":
        logger.info("答题源: %s（不调用大模型）", source)
        return
    kind, base, model, key_env = _active_api(cfg)
    logger.info("当前 AI：kind=%s base=%s model=%s key_env=%s（不是豆包 UI）",
                kind, base or "-", model or "-", key_env)


def _check_api(cfg: Dict[str, Any]):
    """启动时做一次轻量连通性检查，避免 F9 后才发现模型服务没开。"""
    import requests
    kind, base, model, key_env = _active_api(cfg)
    if not base:
        return False, "base_url 为空"
    key = os.environ.get(key_env) or ""
    if kind == "openai":
        url = base.rstrip("/") + "/models"
        headers = {"Authorization": f"Bearer {key}"} if key else {}
    else:
        url = base
        headers = {"x-api-key": key} if key else {}
    try:
        resp = requests.get(url, headers=headers, timeout=4)
        return True, f"HTTP {resp.status_code}"
    except Exception as exc:
        return False, str(exc)


def _popup(title: str, text: str) -> None:
    try:
        ctypes.windll.user32.MessageBoxW(0, text, title, 0x40)
    except Exception:
        pass


def _parse_args(argv):
    p = argparse.ArgumentParser(description="F9 开始 / F10 暂停，只截当前屏幕")
    p.add_argument("--config", default=str(_GA_ROOT / "answer_bot" / "config.json"))
    g = p.add_mutually_exclusive_group()
    g.add_argument("--live", dest="dry_run", action="store_false", help="真正移动鼠标")
    g.add_argument("--dry-run", dest="dry_run", action="store_true", help="只标注/打印")
    p.set_defaults(dry_run=None)
    p.add_argument("--no-popup", action="store_true", help="API 不可达时不弹窗（调试用）")
    p.add_argument("--log-level", default=None)
    return p.parse_args(argv)


def main(argv=None) -> int:
    args = _parse_args(argv)
    root = _GA_ROOT / "answer_bot"
    cfg = load_config(args.config)
    cfg["_root"] = str(root)
    if args.dry_run is not None:
        cfg.setdefault("answer", {})["dry_run"] = bool(args.dry_run)
    if args.log_level:
        cfg.setdefault("logging", {})["level"] = args.log_level
    logger = setup_logging(root, level=str(cfg.get("logging", {}).get("level") or "INFO"))

    # 单实例：避免多次双击产生多个热键进程（第二个会抢不到 F9/F10）
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    _mutex = kernel32.CreateMutexW(None, False, "Local\\answer_bot_hotkey")
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        logger.warning("已有答题助手热键进程在运行，本次退出")
        if not args.no_popup:
            _popup("答题助手", "已有一个热键进程在运行。\n"
                              "直接按 F9/F10 使用它；\n"
                              "如需重启，先运行 stop_answer_bot.bat。")
        return 0

    # 启动即视为新会话：清掉上一次遗留的停止/暂停标志
    for name in ("stop.flag", "pause.flag"):
        try:
            (root / name).unlink()
        except FileNotFoundError:
            pass
        except Exception:
            pass

    logger.info("=" * 60)
    logger.info("热键模式启动 | 只截当前屏幕 | dry_run=%s", cfg.get("answer", {}).get("dry_run"))
    _log_ai_target(cfg, logger)

    app = HotkeyApp(cfg, root, logger)
    try:
        app.start()
    except Exception as exc:
        logger.exception("启动失败: %s", exc)
        return 1

    # 先注册热键，再做 API 检查/弹窗；这样用户在弹窗期间按 F9 也会被排队
    user32 = ctypes.windll.user32
    if not _register_hotkeys(user32, logger):
        app.shutdown()
        if not args.no_popup:
            _popup("答题助手：热键注册失败",
                   "F9/F10 注册失败：可能已有另一个热键进程，或按键被其他程序占用。\n"
                   "请看 answer_bot\\logs\\run.log。")
        return 1
    HotkeyApp._beep(660)  # 启动成功提示音

    if str(cfg.get("answer", {}).get("source") or "api") == "api":
        ok, detail = _check_api(cfg)
        kind, base, model, key_env = _active_api(cfg)
        if ok:
            logger.info("API 连通性: %s | %s model=%s", detail, base, model)
        else:
            text = (f"模型服务连接失败：\n{base}\nmodel={model}\n\n{detail}\n\n"
                    "请先启动本地模型服务（例如 LM Studio 的 localhost:12345），"
                    "或在 config.json 中切换到 DeepSeek/Ark。\n"
                    "程序仍会继续监听 F9；服务启动后可直接按 F9 重试。")
            logger.error(text.replace("\n", " "))
            if not args.no_popup:
                _popup("答题助手：模型服务不可用", text)

    msg = MSG()
    try:
        while not app.stop_event.is_set():
            if (root / "stop.flag").exists():
                logger.info("检测到 stop.flag，退出热键模式")
                break
            # 也支持 pause_answer_bot.bat 创建的外部 pause.flag
            if (root / "pause.flag").exists() and not app.paused:
                app.on_f10()
            if user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_REMOVE):
                if msg.message == WM_HOTKEY:
                    try:
                        hotkey_id = int(msg.wParam)
                    except Exception:
                        hotkey_id = 0
                    if hotkey_id == 1:
                        app.on_f9()
                    elif hotkey_id == 2:
                        app.on_f10()
            else:
                time.sleep(0.05)
    except KeyboardInterrupt:
        logger.info("Ctrl+C，退出")
    finally:
        try:
            user32.UnregisterHotKey(None, 1)
            user32.UnregisterHotKey(None, 2)
        except Exception:
            pass
        app.shutdown()
        logger.info("热键模式已退出")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
