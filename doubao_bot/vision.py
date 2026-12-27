# -*- coding: utf-8 -*-
"""给豆包当“眼睛”：截图 + OCR，返回屏幕上的文字。

用法：
  python -m doubao_bot.vision see-screen
  python -m doubao_bot.vision see-screen --json --save
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, Optional

try:
    if sys.stdout is not None:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if sys.stderr is not None:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def see_screen(workspace: Optional[str] = None, save: bool = True,
               scale: float = 2.0, min_score: float = 0.3) -> Dict[str, Any]:
    """截当前屏幕并 OCR，返回 {path, size, text, lines, error?}。"""
    try:
        from PIL import ImageGrab
        try:
            img = ImageGrab.grab(all_screens=True)
        except Exception:
            img = ImageGrab.grab()
        img = img.convert("RGB")
    except Exception as exc:
        return {"error": f"截图失败: {exc}"}

    path = ""
    if save and workspace:
        try:
            ws = Path(workspace).expanduser().resolve()
            ws.mkdir(parents=True, exist_ok=True)
            path = str(ws / f"screen_{time.strftime('%Y%m%d_%H%M%S')}.png")
            img.save(path)
        except Exception as exc:
            path = ""
            save_error = str(exc)
        else:
            save_error = ""
    else:
        save_error = ""

    try:
        from answer_bot.layout import run_ocr
        from rapidocr_onnxruntime import RapidOCR
        engine = RapidOCR()
        lines = run_ocr(engine, img, min_score=min_score, scale=max(1.0, scale))
        text = "\n".join(l.text for l in lines if l.text)
        return {
            "path": path,
            "size": list(img.size),
            "lines": len(lines),
            "text": text[:40000],
            "save_error": save_error,
        }
    except Exception as exc:
        return {"path": path, "size": list(img.size), "error": f"OCR 失败: {exc}", "save_error": save_error}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="豆包的眼睛：截图 + OCR")
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("see-screen", help="截当前屏幕并 OCR")
    s.add_argument("--workspace", default="", help="截图保存目录")
    s.add_argument("--no-save", action="store_true")
    s.add_argument("--scale", type=float, default=2.0)
    s.add_argument("--min-score", type=float, default=0.3)
    s.add_argument("--json", action="store_true")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "see-screen":
        result = see_screen(args.workspace, save=not args.no_save,
                            scale=args.scale, min_score=args.min_score)
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            if result.get("path"):
                print(f"[截图] {result['path']}")
            if result.get("error"):
                print(f"[错误] {result['error']}", file=sys.stderr)
            print(result.get("text") or "")
        return 0 if not result.get("error") else 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
