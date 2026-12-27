# -*- coding: utf-8 -*-
"""根据已有答案字母，OCR 当前屏幕/窗口的选项坐标，并把鼠标移动到对应字母。

参数：
  1 answer       答案字母，如 A / AC（可直接写上一行的 answer 变量）
  2 mode         screen | window | cdp | config（默认 screen）
  3 move         yes | no（no=只算坐标，不移动鼠标；默认 yes）
  4 return_mode  coord | json | answer（默认 coord）
  5 config_path  answer_bot 配置文件（默认 answer_bot/config.json）
  6 rounds       多选轮数覆盖（可选）

返回：
  coord  -> (A,1277,633) / (AC,1277,633,1276,727)
  json   -> {"answer":["A"],"coords":{"A":[...],...},...}
  answer -> A

说明：本技能不调用 AI，只做 OCR/坐标/移动；
      答案来自“与AI对话”或固定值。想一步完成 OCR+AI+移动，请用“答题助手(一轮)”。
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

from answer_bot.answer_api import normalize_letters  # noqa: E402
from answer_bot.capture import capture_target  # noqa: E402
from answer_bot.config import load_config  # noqa: E402
from answer_bot.layout import layout_problem, parse_layout, run_ocr  # noqa: E402
from answer_bot.locate import locate_letters  # noqa: E402
from answer_bot.pointer import PointerError, hover_answers  # noqa: E402


def _arg(argv, i, default=""):
    return str(argv[i]) if len(argv) > i and argv[i] is not None else default


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    answer_raw = _arg(argv, 0).strip()
    mode = (_arg(argv, 1, "screen").strip() or "screen").lower()
    move_raw = (_arg(argv, 2, "yes").strip() or "yes").lower()
    return_mode = (_arg(argv, 3, "coord").strip() or "coord").lower()
    config_path = _arg(argv, 4, str(_GA_ROOT / "answer_bot" / "config.json")).strip()
    rounds_raw = _arg(argv, 5).strip()

    if answer_raw in ("answer", "答案"):
        answer_raw = ""
    if mode in ("mode", "模式"):
        mode = "screen"
    if return_mode in ("return_mode", "返回模式"):
        return_mode = "coord"
    if config_path in ("config_path", "配置"):
        config_path = str(_GA_ROOT / "answer_bot" / "config.json")

    if not answer_raw:
        print("错误：参数1“答案字母”为空")
        print("RETURN:")
        return 1

    cfg = load_config(config_path)
    cfg["_root"] = str(_GA_ROOT / "answer_bot")
    if mode in ("screen", "window", "cdp"):
        cfg.setdefault("target", {})["mode"] = mode
    if rounds_raw:
        try:
            cfg.setdefault("pointer", {})["rounds"] = max(1, int(float(rounds_raw)))
        except Exception:
            pass

    win = None
    img_path = os.environ.get("QUESTION_OCR_IMAGE", "").strip()
    if img_path:
        try:
            from PIL import Image
            from answer_bot.capture import CaptureFrame
            frame = CaptureFrame(Image.open(img_path).convert("RGB"),
                                 0, 0, 1.0, 1.0, "image")
            print(f"使用图片: {img_path}")
        except Exception as exc:
            print(f"读取图片失败: {exc}")
            print("RETURN:")
            return 1
    else:
        try:
            frame, win = capture_target(cfg)
        except Exception as exc:
            print(f"截图失败: {exc}")
            print("RETURN:")
            return 1
    if win is not None:
        print(f"目标窗口: hwnd={win.hwnd} title={win.title} rect={win.rect}")
    print(f"截图: {frame.source} size={frame.image.size} origin=({frame.origin_x},{frame.origin_y})")

    try:
        from rapidocr_onnxruntime import RapidOCR
        engine = RapidOCR()
        ocr_cfg = cfg.get("ocr", {}) or {}
        lines = run_ocr(engine, frame.image,
                        min_score=float(ocr_cfg.get("min_score", 0.3)),
                        scale=float(ocr_cfg.get("scale", 1.0)))
        layout = parse_layout(lines, cfg)
        problem = layout_problem(layout)
        if problem:
            raise ValueError(f"没识别到可信题目（{problem}）")
        loc = locate_letters(frame.image, layout, frame, cfg, engine=engine)
    except Exception as exc:
        print(f"OCR/版面解析失败: {exc}")
        print("RETURN:")
        return 1

    q_label = f"Q{layout.q_number}" if getattr(layout, "q_number", None) is not None else "Q?"
    print(f"识别题目 {q_label}: {layout.stem[:200]}")
    for k, v in layout.options.items():
        print(f"  {k}. {str(v)[:100]}")
    print("OCR 字母坐标（屏幕坐标）:")
    for letter in layout.letters:
        pos = loc.coords.get(letter)
        if pos is None:
            print(f"  {letter} -> 未定位")
        else:
            print(f"  {letter} -> ({pos.screen_x:.1f}, {pos.screen_y:.1f}) "
                  f"[{pos.method}] reliable={pos.reliable}")

    answer = normalize_letters(answer_raw, allowed=layout.letters)
    if not answer:
        print(f"答案 {answer_raw!r} 不在本轮识别到的选项 {layout.letters} 中")
        print("RETURN:")
        return 1
    missing = [a for a in answer if a not in loc.coords]
    unreliable = [a for a in answer if a in loc.coords and not loc.coords[a].reliable]
    if missing or unreliable:
        print(f"无法移动：missing={missing} unreliable={unreliable}")
        print("RETURN:")
        return 1

    print(f"答案: {''.join(answer)}")
    dry_run = move_raw in ("no", "n", "false", "0", "dry", "dry-run")
    try:
        hover_info = hover_answers(answer, loc, cfg, logger=None, dry_run=dry_run)
        print(f"鼠标结果: {hover_info}")
    except PointerError as exc:
        print(f"鼠标未移动: {exc}")
        print("RETURN:")
        return 1
    except Exception as exc:
        print(f"鼠标移动异常: {exc}")
        print("RETURN:")
        return 1

    coords = {a: [int(round(loc.coords[a].screen_x)), int(round(loc.coords[a].screen_y))]
              for a in answer}
    if return_mode == "json":
        payload = {
            "answer": list(answer),
            "coords": coords,
            "all_coords": {k: [int(round(v.screen_x)), int(round(v.screen_y))]
                           for k, v in loc.coords.items()},
            "question": layout.stem,
            "options": dict(layout.options),
            "moved": bool(hover_info.get("moved")),
            "dry_run": dry_run,
        }
        print("RETURN:" + json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
    elif return_mode == "answer":
        print("RETURN:" + "".join(answer))
    else:
        parts = ["".join(answer)]
        for a in answer:
            parts.extend(str(v) for v in coords[a])
        print("RETURN:(" + ",".join(parts) + ")")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
