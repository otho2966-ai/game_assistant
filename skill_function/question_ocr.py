# -*- coding: utf-8 -*-
"""只做“截图 → OCR → 当前题目+选项”，不调用 AI、不移动鼠标。

这是可复现流水线的第 1 步，输出可以直接作为 doubao_ask.py 的参数 1。

参数：
  1 mode          config | screen | window | cdp（默认 config）
  2 config_path   answer_bot 配置（默认 answer_bot/config.json）
  3 return_mode   text | json（默认 text：题目+选项，多行）
  4 include_coords yes | no（json 模式是否带选项坐标，默认 no）
  5 min_score     OCR 置信度过滤（默认 0.3）
  6 save_capture  yes | no（默认 yes，保存到 doubao_bot/last_question.png）

返回：
  text -> 题目：...\\nA. ...\\nB. ...
  json -> {"prompt":"...","stem":"...","options":{...},"letters":[...],...}

说明：本技能不依赖豆包，也不依赖任何模型；只使用 RapidOCR。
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

from answer_bot.capture import capture_target  # noqa: E402
from answer_bot.config import load_config  # noqa: E402
from answer_bot.layout import layout_problem, parse_layout, run_ocr  # noqa: E402

OUT_DIR = _GA_ROOT / "doubao_bot"


def _arg(argv, i, default=""):
    return str(argv[i]) if len(argv) > i and argv[i] is not None else default


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    mode = (_arg(argv, 0, "config").strip() or "config").lower()
    config_path = _arg(argv, 1, str(_GA_ROOT / "answer_bot" / "config.json")).strip()
    return_mode = (_arg(argv, 2, "text").strip() or "text").lower()
    coords_raw = (_arg(argv, 3, "no").strip() or "no").lower()
    score_raw = _arg(argv, 4, "0.3").strip() or "0.3"
    save_raw = (_arg(argv, 5, "yes").strip() or "yes").lower()

    if mode in ("mode", "模式"):
        mode = "config"
    if config_path in ("config_path", "配置"):
        config_path = str(_GA_ROOT / "answer_bot" / "config.json")
    if return_mode in ("return_mode", "返回模式"):
        return_mode = "text"
    if coords_raw in ("include_coords", "坐标"):
        coords_raw = "no"

    if not Path(config_path).exists():
        default = str(_GA_ROOT / "answer_bot" / "config.json")
        print(f"配置不存在: {config_path}；改用 {default}")
        config_path = default

    try:
        min_score = float(score_raw)
    except Exception:
        min_score = 0.3
    want_coords = coords_raw not in ("no", "n", "false", "0", "off")
    save_capture = save_raw not in ("no", "n", "false", "0", "off")

    cfg = load_config(config_path)
    cfg["_root"] = str(_GA_ROOT / "answer_bot")
    if mode in ("screen", "window", "cdp"):
        cfg.setdefault("target", {})["mode"] = mode

    print("=" * 60)
    print("题目 OCR（第 1 步：截图 + OCR + 版面解析，不调用 AI）")
    print(f"截图模式: {cfg.get('target', {}).get('mode')} | 配置: {config_path}")

    # 1) 截图（也支持用环境变量 QUESTION_OCR_IMAGE 指定已保存图片，便于复现）
    img_path = os.environ.get("QUESTION_OCR_IMAGE", "").strip()
    win = None
    if img_path:
        try:
            from PIL import Image
            from answer_bot.capture import CaptureFrame
            img = Image.open(img_path).convert("RGB")
            frame = CaptureFrame(img, 0, 0, 1.0, 1.0, "image")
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
    print(f"截图: {frame.source} size={frame.image.size} "
          f"origin=({frame.origin_x},{frame.origin_y})")

    if save_capture:
        try:
            OUT_DIR.mkdir(parents=True, exist_ok=True)
            frame.image.save(OUT_DIR / "last_question.png")
            print(f"截图已保存: {OUT_DIR / 'last_question.png'}")
        except Exception as exc:
            print(f"截图保存失败（忽略）: {exc}")

    # 2) OCR + 版面解析
    scale = float((cfg.get("ocr") or {}).get("scale", 3.0) or 1.0)
    try:
        from rapidocr_onnxruntime import RapidOCR
        engine = RapidOCR()
        lines = run_ocr(engine, frame.image, min_score=min_score, scale=max(1.0, scale))
        layout = parse_layout(lines, cfg)
    except Exception as exc:
        print(f"OCR/版面解析失败: {exc}")
        print("RETURN:")
        return 1

    reason = layout_problem(layout)
    if reason:
        print(f"没识别到可信的题目：{reason}")
        print("请确认页面停在答题页（题干+选项完整可见），再重试。")
        print("RETURN:")
        return 1

    prompt = layout.prompt_text
    q_label = f"Q{layout.q_number}" if getattr(layout, "q_number", None) is not None else "Q?"
    print(f"识别题目 {q_label}: {layout.stem[:300]}")
    for k, v in layout.options.items():
        print(f"  {k}. {str(v)[:160]}")
    print(f"题目长度: {len(prompt)} chars | 选项字母: {layout.letters} | OCR放大: {scale:g}x")

    payload = {
        "prompt": prompt,
        "stem": layout.stem,
        "options": dict(layout.options),
        "letters": layout.letters,
        "q_number": getattr(layout, "q_number", None),
        "ocr_scale": scale,
    }

    # 题头（当前题目第一行）的屏幕坐标：供“移动到题头”步骤使用（不移动鼠标）
    try:
        q1 = getattr(layout, "q1", None)
        if q1 is not None:
            hint_pad = float((cfg.get("pointer") or {}).get("hint_pad", 2))
            hx, hy = frame.to_screen(q1.x0 + hint_pad, q1.y0 + hint_pad)
            payload["header"] = {
                "text": q1.text[:120],
                "box": [round(q1.x0, 1), round(q1.y0, 1),
                        round(q1.x1, 1), round(q1.y1, 1)],
                "screen": [int(round(hx)), int(round(hy))],
            }
            print(f"题头坐标（屏幕，未移动鼠标）: "
                  f"({payload['header']['screen'][0]}, {payload['header']['screen'][1]}) "
                  f"text={q1.text[:40]!r}")
    except Exception as exc:
        print(f"题头坐标解析失败（忽略）: {exc}")

    # 3) 可选坐标（不移动鼠标）
    if want_coords:
        try:
            from answer_bot.locate import locate_letters
            loc = locate_letters(frame.image, layout, frame, cfg, engine=engine)
            payload["coords"] = {
                k: [int(round(v.screen_x)), int(round(v.screen_y))]
                for k, v in loc.coords.items()
            }
            payload["coords_reliable"] = {
                k: bool(v.reliable) for k, v in loc.coords.items()
            }
            print("选项坐标（屏幕坐标，未移动鼠标）:")
            for k, xy in payload["coords"].items():
                print(f"  {k} -> ({xy[0]}, {xy[1]}) "
                      f"reliable={payload['coords_reliable'].get(k)}")
        except Exception as exc:
            print(f"坐标解析失败（忽略）: {exc}")

    try:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        (OUT_DIR / "last_question.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass

    if return_mode == "json":
        print("RETURN:" + json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
    else:
        # 只允许一个 RETURN: 标记；文本里的换行会被上层完整保留
        print("RETURN:" + prompt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
