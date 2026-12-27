# -*- coding: utf-8 -*-
"""答题助手入口：CLI、窗口列表、单轮/循环、capture-only 调试。"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

# DPI 感知必须在 pyautogui 之前
from answer_bot.capture import set_dpi_awareness  # noqa: E402
set_dpi_awareness()

from answer_bot.config import deep_merge, load_config  # noqa: E402
from answer_bot.capture import list_windows, find_window, capture_target  # noqa: E402
from answer_bot.runner import run_loop, setup_logging  # noqa: E402

DEFAULT_CONFIG_PATH = _HERE / "config.json"


def _ensure_utf8_stdout() -> None:
    try:
        if sys.stdout is not None and hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        if sys.stderr is not None and hasattr(sys.stderr, "reconfigure"):
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def _parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="练习题辅助（Chrome/WPS 后台截图 + OCR + AI + 鼠标悬停）")
    p.add_argument("--config", default=str(DEFAULT_CONFIG_PATH), help="config.json 路径")
    p.add_argument("--once", action="store_true", help="只跑一轮")
    p.add_argument("--cycles", type=int, default=0, help="循环轮数，0=无限")
    p.add_argument("--interval", type=float, default=None, help="排程间隔秒数，默认 30")
    p.add_argument("--mode", choices=["window", "screen", "cdp"], default=None, help="截图模式")
    p.add_argument("--window-keyword", action="append", default=None,
                   help="窗口标题关键字，可重复；也支持逗号分隔")
    p.add_argument("--hwnd", type=int, default=None, help="直接指定窗口句柄")
    p.add_argument("--class-contains", default=None,
                   help="窗口类名关键字：Chrome=Chrome_WidgetWin_1，WPS=XLMAIN")
    p.add_argument("--cdp-endpoint", default=None, help="Chrome CDP 地址，如 http://127.0.0.1:9222")
    p.add_argument("--source", choices=["api", "file", "fixed"], default=None, help="答题源")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--dry-run", dest="dry_run", action="store_true", help="只标注/打印，不动鼠标（默认）")
    g.add_argument("--live", dest="dry_run", action="store_false", help="真正移动鼠标")
    p.set_defaults(dry_run=None)
    p.add_argument("--capture-only", action="store_true", help="只截图保存，不做 OCR")
    p.add_argument("--list-windows", action="store_true", help="列出可见窗口并退出")
    p.add_argument("--log-level", default=None, help="DEBUG/INFO/WARNING")
    p.add_argument("--version", action="version", version="answer_bot 1.0.0")
    return p.parse_args(argv)


def _build_overrides(args: argparse.Namespace) -> Dict[str, Any]:
    ov: Dict[str, Any] = {}
    if args.interval is not None:
        ov.setdefault("schedule", {})["interval"] = float(args.interval)
    if args.mode:
        ov.setdefault("target", {})["mode"] = args.mode
    if args.hwnd is not None:
        ov.setdefault("target", {})["hwnd"] = int(args.hwnd)
    if args.class_contains:
        ov.setdefault("target", {})["class_contains"] = args.class_contains
    if args.window_keyword:
        kws: List[str] = []
        for raw in args.window_keyword:
            for part in str(raw).split(","):
                if part.strip():
                    kws.append(part.strip())
        ov.setdefault("target", {})["window_keywords"] = kws
    if args.cdp_endpoint:
        ov.setdefault("cdp", {})["endpoint"] = args.cdp_endpoint
    if args.source:
        ov.setdefault("answer", {})["source"] = args.source
    if args.dry_run is not None:
        ov.setdefault("answer", {})["dry_run"] = bool(args.dry_run)
    if args.log_level:
        ov.setdefault("logging", {})["level"] = args.log_level
    return ov


def _print_windows(cfg: Dict[str, Any]) -> None:
    wins = list_windows(require_visible=True)
    wins.sort(key=lambda w: -w.area)
    selected = find_window(cfg)
    print(f"可见窗口 {len(wins)} 个；当前配置会选中: "
          f"{selected.hwnd if selected else '未找到'} "
          f"{(selected.title if selected else '')}")
    print("-" * 120)
    for w in wins:
        mark = "  <== selected" if selected and w.hwnd == selected.hwnd else ""
        print(f"{w.hwnd:>10}  {w.width:>5}x{w.height:<5}  {w.class_name[:30]:<30}  {w.title[:80]}{mark}")


def main(argv: Optional[List[str]] = None) -> int:
    _ensure_utf8_stdout()
    args = _parse_args(argv)
    cfg = load_config(args.config, _build_overrides(args))
    cfg["_root"] = str(_HERE)
    level = str(cfg.get("logging", {}).get("level") or "INFO")
    logger = setup_logging(_HERE, level=level)

    if args.list_windows:
        _print_windows(cfg)
        return 0

    if args.capture_only:
        try:
            frame, win = capture_target(cfg, logger)
        except Exception as exc:
            logger.error("截图失败: %s", exc)
            return 1
        _HERE.joinpath("logs").mkdir(parents=True, exist_ok=True)
        out = _HERE / "logs" / "last_capture.png"
        frame.image.save(out)
        info = frame.as_dict()
        if win is not None:
            info["window"] = win.as_dict()
        print(json.dumps(info, ensure_ascii=False, indent=2))
        logger.info("截图已保存: %s", out)
        return 0

    logger.info("配置: %s", args.config)
    logger.info("模式=%s 关键字=%s 答题源=%s dry_run=%s interval=%ss",
                cfg.get("target", {}).get("mode"),
                cfg.get("target", {}).get("window_keywords"),
                cfg.get("answer", {}).get("source"),
                cfg.get("answer", {}).get("dry_run"),
                cfg.get("schedule", {}).get("interval"))
    try:
        done = run_loop(cfg, _HERE, logger, cycles=int(args.cycles or 0), once=bool(args.once))
        logger.info("退出，共完成 %d 轮", done)
        return 0
    except KeyboardInterrupt:
        logger.info("收到 Ctrl+C，退出")
        return 0
    except Exception as exc:
        if exc.__class__.__name__ == "FailSafeException":
            logger.info("pyautogui FailSafe 触发（鼠标移到左上角），退出")
            return 0
        logger.exception("运行异常: %s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
