# -*- coding: utf-8 -*-
"""移动到题头：把鼠标移到当前题目第一行（题头）的位置，作为“已经开始”的提示。

默认读取“题目OCR”步骤写出的 doubao_bot/last_question.json 里的题头屏幕坐标，
不重复 OCR；如果该文件缺失/没有题头坐标，则自动重新截图 + OCR 定位一次。

参数：
  1 json_path    题目OCR 的结果文件（默认 doubao_bot/last_question.json）
  2 move         yes | no（no=只算坐标不移动鼠标；默认 yes）
  3 return_mode  coord | json（默认 coord）
  4 config_path  answer_bot 配置（仅在需要兜底 OCR 时使用）
  5 mode         config | window | screen | cdp（兜底 OCR 的截图模式，默认 window）

返回：
  coord -> (x,y)
  json  -> {"x":..,"y":..,"text":"...","source":"json|ocr","moved":true}

说明：只做 moveTo，不点击、不按键；鼠标停在题头，让人一眼看出脚本已开始。
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

_GA_ROOT = Path(__file__).resolve().parent.parent
if str(_GA_ROOT) not in sys.path:
    sys.path.insert(0, str(_GA_ROOT))

try:
    if sys.stdout is not None:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if sys.stderr is not None:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from answer_bot.capture import set_dpi_awareness  # noqa: E402
set_dpi_awareness()


def _arg(argv, i, default=""):
    return str(argv[i]) if len(argv) > i and argv[i] is not None else default


def _load_cfg(config_path, mode):
    from answer_bot.config import load_config
    path = config_path if (config_path and os.path.exists(config_path)) else None
    cfg = load_config(path)
    cfg["_root"] = str(_GA_ROOT / "answer_bot")
    if mode in ("screen", "window", "cdp"):
        cfg.setdefault("target", {})["mode"] = mode
    return cfg


def _header_from_json(path):
    """读取题目OCR结果里的题头屏幕坐标；没有则返回 None。"""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except Exception as exc:
        print(f"读取题目结果失败: {exc}")
        return None
    header = data.get("header") or {}
    screen = header.get("screen") or []
    if len(screen) >= 2:
        try:
            return (int(round(float(screen[0]))),
                    int(round(float(screen[1]))),
                    str(header.get("text") or ""))
        except Exception:
            return None
    return None


def _header_from_ocr(cfg):
    """兜底：重新截图 + OCR，返回题目第一行左上角的屏幕坐标。"""
    from answer_bot.capture import capture_target
    from answer_bot.layout import parse_layout, run_ocr

    frame, win = capture_target(cfg)
    if win is not None:
        print(f"兜底截图: hwnd={win.hwnd} title={win.title}")
    from rapidocr_onnxruntime import RapidOCR
    engine = RapidOCR()
    ocr_cfg = cfg.get("ocr", {}) or {}
    lines = run_ocr(engine, frame.image,
                    min_score=float(ocr_cfg.get("min_score", 0.3)),
                    scale=float(ocr_cfg.get("scale", 1.0)))
    layout = parse_layout(lines, cfg)
    q1 = getattr(layout, "q1", None)
    if q1 is None:
        raise ValueError("未定位到题头")
    hint_pad = float((cfg.get("pointer") or {}).get("hint_pad", 2))
    hx, hy = frame.to_screen(q1.x0 + hint_pad, q1.y0 + hint_pad)
    return int(round(hx)), int(round(hy)), q1.text


def _move_to_header(x, y, move_raw, cfg):
    dry_run = move_raw in ("no", "n", "false", "0", "dry", "dry-run")
    if dry_run:
        print(f"题头坐标: ({x}, {y}) [dry_run 不移动]")
        return False
    import pyautogui
    sw, sh = pyautogui.size()
    if not (-sw <= x <= 2 * sw and -sh <= y <= 2 * sh):
        raise ValueError(f"题头坐标超出合理范围: ({x}, {y}) screen={sw}x{sh}")
    pointer_cfg = (cfg or {}).get("pointer", {}) or {}
    pyautogui.FAILSAFE = bool(pointer_cfg.get("failsafe", True))
    pyautogui.PAUSE = 0.05
    duration = float(pointer_cfg.get("duration", 0.25))
    pyautogui.moveTo(int(round(x)), int(round(y)), duration=duration)
    print(f"鼠标已移动到题头: ({int(round(x))}, {int(round(y))})")
    return True


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    default_json = str(_GA_ROOT / "doubao_bot" / "last_question.json")
    default_config = str(_GA_ROOT / "answer_bot" / "config.json")

    json_path = _arg(argv, 0, default_json).strip() or default_json
    move_raw = (_arg(argv, 1, "yes").strip() or "yes").lower()
    return_mode = (_arg(argv, 2, "coord").strip() or "coord").lower()
    config_path = _arg(argv, 3, default_config).strip() or default_config
    mode = (_arg(argv, 4, "window").strip() or "window").lower()

    # 参数占位符容错（CSV 里可能留的是参数名）
    if json_path in ("json_path", "路径", "题目结果", "题目OCR"):
        json_path = default_json
    if return_mode in ("return_mode", "返回模式"):
        return_mode = "coord"
    if config_path in ("config_path", "配置"):
        config_path = default_config
    if mode in ("mode", "模式"):
        mode = "window"

    if not os.path.isabs(json_path) and not os.path.exists(json_path):
        cand = _GA_ROOT / json_path
        if cand.exists():
            json_path = str(cand)
    if not os.path.exists(json_path):
        print(f"题目OCR结果不存在: {json_path}（将改用兜底 OCR）")

    print("=" * 60)
    print("移动到题头（把鼠标放到当前题目第一行，作为已开始的提示）")
    print(f"题目OCR结果: {json_path} | move: {move_raw} | 模式: {mode}")

    cfg = _load_cfg(config_path, mode)

    found = _header_from_json(json_path) if os.path.exists(json_path) else None
    if found is None:
        print("题目OCR结果里没有题头坐标，改为重新截图 + OCR 定位…")
        try:
            x, y, text = _header_from_ocr(cfg)
            source = "ocr"
        except Exception as exc:
            print(f"定位题头失败: {exc}")
            print("RETURN:")
            return 1
    else:
        x, y, text = found
        source = "json"

    print(f"题头: ({x}, {y}) text={text[:60]!r} [来源={source}]")
    try:
        moved = _move_to_header(x, y, move_raw, cfg)
    except Exception as exc:
        print(f"鼠标移动失败: {exc}")
        print("RETURN:")
        return 1

    if return_mode == "json":
        print("RETURN:" + json.dumps(
            {"x": x, "y": y, "text": text, "source": source, "moved": moved},
            ensure_ascii=False, separators=(",", ":")))
    else:
        print(f"RETURN:({x},{y})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
