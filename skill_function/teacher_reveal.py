# -*- coding: utf-8 -*-
"""老师指答案：F9 一次完成完整流水线。

步骤：
  1. 截图当前屏幕/窗口
  2. RapidOCR 识别
  3. 锁定当前最上面的完整题目，切出 A~E 选项及屏幕坐标
  4. 题库优先匹配；未命中再把 OCR 题目+选项交给 AI
  5. 解析 AI 答案，移动鼠标到对应字母（或只返回坐标）

参数：
  1 mode         screen | window | cdp | config（默认 screen）
  2 move         yes | no（no=只算坐标不移动；默认 yes）
  3 profile      deepseek | local_qwen | ark（AI profile，默认 deepseek）
  4 config_path  answer_bot 配置，默认 answer_bot/config.json
  5 return_mode  coord | json | answer（默认 coord）
  6 rounds       多选轮数覆盖（可选）

返回：
  coord  -> (A,1277,433) / (AC,x1,y1,x2,y2)
  json   -> 完整结果（题目、选项、全部坐标、AI 原文、答案、是否移动）
  answer -> A
"""
from __future__ import annotations

import json
import os
import sys
import time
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

from answer_bot.ai_client import call_ai, load_ai_config, process_output  # noqa: E402
from answer_bot.annotate import annotate  # noqa: E402
from answer_bot.answer_api import build_prompt, normalize_letters  # noqa: E402
from answer_bot.answer_bank import lookup_bank, writeback_bank  # noqa: E402
from answer_bot.capture import capture_target  # noqa: E402
from answer_bot.config import load_config  # noqa: E402
from answer_bot.layout import guess_question_line, layout_problem, parse_layout, run_ocr  # noqa: E402
from answer_bot.locate import locate_letters  # noqa: E402
from answer_bot.pointer import PointerError, hover_answers  # noqa: E402


def _arg(argv, i, default=""):
    return str(argv[i]) if len(argv) > i and argv[i] is not None else default


def _hint_move(x, y, cfg, label, dry_run):
    pointer_cfg = cfg.get("pointer", {})
    if dry_run:
        print(f"[提示] {label}: ({x:.1f}, {y:.1f}) [dry_run 不移动]")
        return
    try:
        import pyautogui
        pyautogui.FAILSAFE = bool(pointer_cfg.get("failsafe", True))
        pyautogui.PAUSE = 0.05
        duration = float(pointer_cfg.get("duration", 0.25))
        pyautogui.moveTo(int(round(x)), int(round(y)), duration=duration)
        print(f"[提示] 鼠标移动到{label}: ({x:.1f}, {y:.1f})")
    except Exception as exc:
        print(f"[提示] 鼠标移动失败（{label}）: {exc}")


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    mode = (_arg(argv, 0, "screen").strip() or "screen").lower()
    move_raw = (_arg(argv, 1, "yes").strip() or "yes").lower()
    profile = (_arg(argv, 2, "deepseek").strip() or "deepseek").lower()
    default_config = str(_GA_ROOT / "answer_bot" / "config.json")
    config_path = _arg(argv, 3, "").strip()
    return_mode = (_arg(argv, 4, "coord").strip() or "coord").lower()
    rounds_raw = _arg(argv, 5).strip()
    dry_run = move_raw in ("no", "n", "false", "0", "dry", "dry-run")

    if mode in ("mode", "模式"):
        mode = "screen"
    if return_mode in ("return_mode", "返回模式"):
        return_mode = "coord"
    if config_path in ("config_path", "配置"):
        config_path = default_config
    # 兼容 CSV 参数4留空：GUI 可能把后面的 param5 左移到 param4。
    if config_path.lower() in ("coord", "json", "answer"):
        if not _arg(argv, 4, "").strip():
            return_mode = config_path.lower()
        config_path = default_config
    elif not config_path:
        config_path = default_config
    elif not os.path.isabs(config_path) and not os.path.exists(config_path):
        candidate = _GA_ROOT / config_path
        if candidate.exists():
            config_path = str(candidate)
    if not os.path.exists(config_path):
        print(f"[配置] 配置文件不存在: {config_path}；改用 {default_config}")
        config_path = default_config

    cfg = load_config(config_path)
    cfg["_root"] = str(_GA_ROOT / "answer_bot")
    if mode in ("screen", "window", "cdp"):
        cfg.setdefault("target", {})["mode"] = mode
    if rounds_raw:
        try:
            cfg.setdefault("pointer", {})["rounds"] = max(1, int(float(rounds_raw)))
        except Exception:
            pass

    ai_cfg = load_ai_config()
    if profile in (ai_cfg.get("profiles") or {}):
        ai_cfg["profile"] = profile

    print("=" * 60)
    print("老师指答案：完整流水线")
    if str(ai_cfg.get("profile") or "") == "doubao_cdp":
        print("老师只按 F9；豆包后台文字问答（默认跳过题库）；多选按 pointer.rounds 走两遍鼠标")
    else:
        print("老师只按 F9；题库优先，未命中再调 AI；"
              "本技能没有 answer 参数，不使用老师指定的答案")
    print(f"截图模式: {mode} | AI profile: {ai_cfg.get('profile')} | move: {move_raw}")

    # 1) 截图（也支持 QUESTION_OCR_IMAGE 指定图片，便于离线复现）
    t0 = time.monotonic()
    win = None
    img_path = os.environ.get("QUESTION_OCR_IMAGE", "").strip()
    if img_path:
        try:
            from PIL import Image
            from answer_bot.capture import CaptureFrame
            frame = CaptureFrame(Image.open(img_path).convert("RGB"),
                                 0, 0, 1.0, 1.0, "image")
            print(f"[1/5] 使用图片: {img_path}")
        except Exception as exc:
            print(f"[1/5] 读取图片失败: {exc}")
            print("RETURN:")
            return 1
    else:
        try:
            frame, win = capture_target(cfg)
        except Exception as exc:
            print(f"[1/5] 截图失败: {exc}")
            print("RETURN:")
            return 1
    if win is not None:
        print(f"[1/5] 目标窗口: hwnd={win.hwnd} title={win.title} rect={win.rect}")
    print(f"[1/5] 截图完成: {frame.source} size={frame.image.size} "
          f"origin=({frame.origin_x},{frame.origin_y}) 用时 {time.monotonic()-t0:.2f}s")

    # 2) OCR
    t = time.monotonic()
    try:
        from rapidocr_onnxruntime import RapidOCR
        engine = RapidOCR()
        ocr_cfg = cfg.get("ocr", {}) or {}
        lines = run_ocr(engine, frame.image,
                        min_score=float(ocr_cfg.get("min_score", 0.3)),
                        scale=float(ocr_cfg.get("scale", 1.0)))
    except Exception as exc:
        print(f"[2/5] OCR 失败: {exc}")
        print("RETURN:")
        return 1
    print(f"[2/5] OCR 完成: {len(lines)} 行，用时 {time.monotonic()-t:.2f}s")

    # 3) 题目 + 选项 + 坐标
    t = time.monotonic()
    try:
        layout = parse_layout(lines, cfg)
        problem = layout_problem(layout)
        if problem:
            raise ValueError(f"没识别到可信题目（{problem}）")
        loc = locate_letters(frame.image, layout, frame, cfg, engine=engine)
    except Exception as exc:
        print(f"[3/5] 题目/坐标解析失败: {exc}")
        # 解析失败也给出失败提示：尽量找到题干第一行，把鼠标移到它右上角。
        if bool(cfg.get("pointer", {}).get("failure_hint", True)):
            try:
                guess = guess_question_line(lines, cfg)
            except Exception:
                guess = None
            if guess is not None:
                hint_pad = float(cfg.get("pointer", {}).get("hint_pad", 2))
                fx, fy = frame.to_screen(guess.x1 - hint_pad, guess.y0 + hint_pad)
                _hint_move(fx, fy, cfg, "题目第一行右上角（失败）", dry_run)
        print("RETURN:")
        return 1
    q_label = f"Q{layout.q_number}" if getattr(layout, "q_number", None) is not None else "Q?"
    print(f"[3/5] 识别题目 {q_label}: {layout.stem[:200]}")
    for k, v in layout.options.items():
        print(f"       {k}. {str(v)[:120]}")
    print("[3/5] 选项坐标（屏幕坐标）:")
    for letter in layout.letters:
        pos = loc.coords.get(letter)
        if pos is None:
            print(f"       {letter} -> 未定位")
        else:
            print(f"       {letter} -> ({pos.screen_x:.1f}, {pos.screen_y:.1f}) "
                  f"[{pos.method}] reliable={pos.reliable}")
    print(f"[3/5] 坐标定位用时 {time.monotonic()-t:.2f}s")

    q1 = getattr(layout, "q1", None)
    hint_pad = float(cfg.get("pointer", {}).get("hint_pad", 2))
    start_xy = fail_xy = None
    if q1 is not None:
        start_xy = frame.to_screen(q1.x0 + hint_pad, q1.y0 + hint_pad)
        fail_xy = frame.to_screen(q1.x1 - hint_pad, q1.y0 + hint_pad)
    if start_xy and bool(cfg.get("pointer", {}).get("start_hint", True)):
        _hint_move(start_xy[0], start_xy[1], cfg, "题目第一行左上角", dry_run)

    def show_failure_hint():
        if fail_xy and bool(cfg.get("pointer", {}).get("failure_hint", True)):
            _hint_move(fail_xy[0], fail_xy[1], cfg, "题目第一行右上角（失败）", dry_run)

    # 4) 题库优先 → AI 兜底
    # 用豆包时默认绕开题库，避免旧题库的错答案覆盖豆包的判断。
    t = time.monotonic()
    bank_hit = None
    bank_enabled = bool(cfg.get("answer", {}).get("bank_first", False))
    if (str(ai_cfg.get("profile") or "") == "doubao_cdp"
            and not bool(cfg.get("answer", {}).get("doubao_bank_first", False))):
        bank_enabled = False
        print("[4/5] profile=doubao_cdp：跳过题库，直接问豆包")
    if bank_enabled:
        try:
            bank_hit = lookup_bank(layout, cfg)
        except Exception as exc:
            print(f"[4/5] 题库查询失败（忽略）: {exc}")

    if bank_hit:
        answer = normalize_letters(bank_hit.get("answer"), allowed=layout.letters)
        if answer:
            raw = ""
            model = "bank"
            meta = {
                "profile": "bank",
                "bank_id": bank_hit.get("id"),
                "score": bank_hit.get("score"),
                "optionScore": bank_hit.get("optionScore"),
            }
            print(
                f"[4/5] 题库命中: id={bank_hit.get('id')} "
                f"score={bank_hit.get('score')} optionScore={bank_hit.get('optionScore')} "
                f"答案={''.join(answer)} 用时 {time.monotonic()-t:.3f}s"
            )
        else:
            bank_hit = None

    if not bank_hit:
        prompt = build_prompt(layout)
        try:
            raw, model, meta = call_ai(prompt, ai_cfg, logger=None)
        except Exception as exc:
            print(f"[4/5] AI 调用失败: {exc}")
            if str(ai_cfg.get("profile") or "") == "doubao_cdp":
                print("提示: 先运行 restart_doubao_debug.bat，并确认豆包已登录；"
                      "再执行 python -m doubao_bot.cli status")
            print("本轮不移动鼠标。")
            print("RETURN:")
            return 1
        raw_answer = process_output(raw, "letters", "只给出答案，不要任何分析", "这道题的答案是什么？")
        answer = normalize_letters(raw_answer, allowed=layout.letters)
        print(f"[4/5] AI: model={model} profile={meta.get('profile')} 用时 {time.monotonic()-t:.2f}s")
        print("[4/5] AI 原始回答（截断）:")
        print(raw.replace("RETURN:", "RETURN_")[:1200])
        print(f"[4/5] 解析答案: {answer}")
        if not answer:
            print(f"[4/5] AI 答案 {raw_answer!r} 不在本轮识别到的选项 {layout.letters} 中。")
            print("[4/5] 很可能是 OCR 漏识别了该选项，本轮不移动鼠标。")
            print("[4/5] 可先运行 teacher_answer_dry.csv 看 last_annotated.png 里选项是否完整。")
            print("RETURN:")
            return 1
        if bool(cfg.get("answer", {}).get("bank_writeback", False)):
            try:
                if writeback_bank(layout, answer, cfg):
                    print("[4/5] AI 答案已回写题库（未验证）")
            except Exception as exc:
                print(f"[4/5] 答案回写题库失败（忽略）: {exc}")

    # 保存标注图（便于老师/调试查看圆圈）
    try:
        logs = _GA_ROOT / "answer_bot" / "logs"
        logs.mkdir(parents=True, exist_ok=True)
        annotate(frame.image, layout, loc, frame, answer=answer).save(logs / "last_annotated.png")
    except Exception:
        pass

    # 5) 鼠标
    t = time.monotonic()
    dry_run = move_raw in ("no", "n", "false", "0", "dry", "dry-run")
    try:
        hover_info = hover_answers(answer, loc, cfg, logger=None, dry_run=dry_run)
    except PointerError as exc:
        print(f"[5/5] 鼠标未移动: {exc}")
        print("[5/5] 本轮不改动鼠标位置。")
        print("RETURN:")
        return 1
    except Exception as exc:
        print(f"[5/5] 鼠标移动异常: {exc}")
        print("[5/5] 本轮不改动鼠标位置。")
        print("RETURN:")
        return 1
    print(f"[5/5] 鼠标: moved={hover_info.get('moved')} dry_run={dry_run} "
          f"用时 {time.monotonic()-t:.2f}s")
    print(f"[5/5] 计划/落点: {hover_info.get('planned')}")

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
            "model": model,
            "profile": meta.get("profile"),
            "raw": raw,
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
