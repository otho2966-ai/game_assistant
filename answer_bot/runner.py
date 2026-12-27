# -*- coding: utf-8 -*-
"""单轮流水线与 30 秒 start-to-start 调度。"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import shutil
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from .annotate import annotate
from .answer_api import AnswerResult, ask_ai, normalize_letters
from .capture import CaptureError, CaptureFrame, capture_target
from .layout import LayoutError, QuestionLayout, OcrLine, layout_problem, parse_layout, run_ocr
from .locate import LocateResult, locate_letters
from .pointer import PointerError, hover_answers


def setup_logging(root: Path, level: str = "INFO") -> logging.Logger:
    logger = logging.getLogger("answer_bot")
    logger.setLevel(getattr(logging, str(level).upper(), logging.INFO))
    logger.propagate = False
    if logger.handlers:
        return logger
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S")
    logs = root / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    try:
        fh = logging.FileHandler(logs / "run.log", encoding="utf-8")
        fh.setFormatter(fmt)
        logger.addHandler(fh)
    except Exception:
        pass
    try:
        if sys.stdout is not None:
            sh = logging.StreamHandler(sys.stdout)
            sh.setFormatter(fmt)
            logger.addHandler(sh)
    except Exception:
        pass
    if not logger.handlers:
        logger.addHandler(logging.NullHandler())
    return logger


def _atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


@dataclass
class CycleResult:
    ok: bool
    cycle: int
    elapsed: float = 0.0
    error: Optional[str] = None
    warnings: List[str] = field(default_factory=list)
    answer: List[str] = field(default_factory=list)
    moved: bool = False
    dry_run: bool = True
    coords: Dict[str, Any] = field(default_factory=dict)
    question: Optional[Dict[str, Any]] = None
    capture: Optional[Dict[str, Any]] = None
    timings: Dict[str, float] = field(default_factory=dict)
    hover: Optional[Dict[str, Any]] = None
    next_wait: Optional[float] = None

    def as_dict(self) -> Dict[str, Any]:
        return {
            "time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "ok": self.ok,
            "cycle": self.cycle,
            "elapsed": round(self.elapsed, 3),
            "error": self.error,
            "warnings": list(self.warnings),
            "answer": list(self.answer),
            "moved": self.moved,
            "dry_run": self.dry_run,
            "coords": dict(self.coords),
            "question": self.question,
            "capture": self.capture,
            "timings": {k: round(v, 3) for k, v in self.timings.items()},
            "hover": self.hover,
            "next_wait": None if self.next_wait is None else round(self.next_wait, 2),
        }


class Runner:
    def __init__(self, cfg: Dict[str, Any], root: Path, logger: Optional[logging.Logger] = None,
                 dry_run: Optional[bool] = None, source: Optional[str] = None):
        self.cfg = cfg
        self.root = Path(root)
        self.logger = logger or setup_logging(self.root)
        if dry_run is not None:
            cfg.setdefault("answer", {})["dry_run"] = bool(dry_run)
        if source:
            cfg.setdefault("answer", {})["source"] = str(source)
        self.logs_dir = self.root / "logs"
        self.queue_dir = self.root / "queue"
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self.queue_dir.mkdir(parents=True, exist_ok=True)
        self.engine = None
        self.load_seconds = 0.0
        self.last_hash: Optional[str] = None
        self.last_answer: List[str] = []
        # 热键模式用：返回 True 时在 API 前/鼠标移动前尽快暂停
        self.pause_check: Optional[Callable[[], bool]] = None
        self._load_engine()

    def _load_engine(self) -> None:
        t = time.monotonic()
        from rapidocr_onnxruntime import RapidOCR
        self.engine = RapidOCR()
        self.load_seconds = time.monotonic() - t
        self.logger.info("RapidOCR 初始化完成，用时 %.2fs", self.load_seconds)

    # ------------------------------------------------------------------
    # 标志文件
    # ------------------------------------------------------------------
    def stop_requested(self) -> bool:
        return (self.root / "stop.flag").exists()

    def pause_requested(self) -> bool:
        return (self.root / "pause.flag").exists()

    def _save_capture(self, frame: CaptureFrame) -> None:
        try:
            frame.image.save(self.logs_dir / "last_capture.png")
            shutil.copyfile(self.logs_dir / "last_capture.png", self.queue_dir / "last_capture.png")
        except Exception as exc:
            self.logger.warning("保存截图失败: %s", exc)

    def _save_ocr(self, lines: Sequence[OcrLine], layout: Optional[QuestionLayout]) -> None:
        if not self.cfg.get("logging", {}).get("save_ocr_json", True):
            return
        try:
            payload = {
                "time": time.strftime("%Y-%m-%d %H:%M:%S"),
                "lines": [l.as_dict() for l in lines],
                "layout": layout.as_dict() if layout else None,
            }
            _atomic_write_json(self.logs_dir / "last_ocr.json", payload)
        except Exception as exc:
            self.logger.warning("保存 OCR 结果失败: %s", exc)

    def _write_result(self, result: CycleResult) -> None:
        try:
            _atomic_write_json(self.logs_dir / "last_result.json", result.as_dict())
        except Exception as exc:
            self.logger.warning("保存 last_result.json 失败: %s", exc)
        if self.cfg.get("logging", {}).get("history", True):
            try:
                with open(self.logs_dir / "history.jsonl", "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(result.as_dict(), ensure_ascii=False) + "\n")
            except Exception as exc:
                self.logger.warning("写 history.jsonl 失败: %s", exc)

    # ------------------------------------------------------------------
    # 单轮流水线
    # ------------------------------------------------------------------
    def cycle(self, idx: int) -> CycleResult:
        t0 = time.monotonic()
        timings: Dict[str, float] = {}
        warnings: List[str] = []
        dry_run = bool(self.cfg.get("answer", {}).get("dry_run", True))

        if self.stop_requested():
            self.logger.info("检测到 stop.flag，结束")
            return CycleResult(ok=True, cycle=idx, error="stop", dry_run=dry_run)
        if self.pause_requested():
            self.logger.info("检测到 pause.flag，本轮跳过")
            return CycleResult(ok=True, cycle=idx, error="paused", dry_run=dry_run)

        self.logger.info("=" * 72)
        self.logger.info("第 %d 轮开始 | %s | dry_run=%s source=%s", idx,
                         time.strftime("%Y-%m-%d %H:%M:%S"), dry_run,
                         self.cfg.get("answer", {}).get("source", "api"))

        # 1) 后台截图
        t = time.monotonic()
        try:
            frame, win = capture_target(self.cfg, self.logger)
        except Exception as exc:
            timings["capture"] = time.monotonic() - t
            msg = f"截图失败: {exc}"
            self.logger.error(msg)
            res = CycleResult(ok=False, cycle=idx, error=msg, dry_run=dry_run,
                              timings=timings, elapsed=time.monotonic() - t0)
            self._write_result(res)
            return res
        timings["capture"] = time.monotonic() - t
        warnings.extend(frame.warnings)
        if win is not None:
            self.logger.info("目标窗口: hwnd=%s class=%s title=%s rect=%s",
                             win.hwnd, win.class_name, win.title, win.rect)
        self.logger.info("截图: %s size=%s origin=(%s,%s) scale=(%.3f,%.3f) 用时 %.2fs",
                         frame.source, frame.image.size, frame.origin_x, frame.origin_y,
                         frame.scale_x, frame.scale_y, timings["capture"])
        for w in frame.warnings:
            self.logger.warning("截图提示: %s", w)
        if self.cfg.get("logging", {}).get("save_capture", True):
            self._save_capture(frame)

        # 2) OCR
        t = time.monotonic()
        try:
            ocr_cfg = self.cfg.get("ocr", {}) or {}
            lines = run_ocr(self.engine, frame.image,
                            min_score=float(ocr_cfg.get("min_score", 0.3)),
                            scale=float(ocr_cfg.get("scale", 1.0)))
        except Exception as exc:
            timings["ocr"] = time.monotonic() - t
            msg = f"OCR 失败: {exc}"
            self.logger.error(msg)
            res = CycleResult(ok=False, cycle=idx, error=msg, dry_run=dry_run,
                              warnings=warnings, capture=frame.as_dict(),
                              timings=timings, elapsed=time.monotonic() - t0)
            self._write_result(res)
            return res
        timings["ocr"] = time.monotonic() - t
        self.logger.info("OCR: %d 行，用时 %.2fs", len(lines), timings["ocr"])
        if not lines:
            msg = "OCR 没有识别到任何文字"
            self.logger.error(msg)
            self._save_ocr(lines, None)
            res = CycleResult(ok=False, cycle=idx, error=msg, dry_run=dry_run,
                              warnings=warnings, capture=frame.as_dict(),
                              timings=timings, elapsed=time.monotonic() - t0)
            self._write_result(res)
            return res

        # 3) 锁定第 1 题 + 选项
        layout: Optional[QuestionLayout] = None
        try:
            layout = parse_layout(lines, self.cfg)
            problem = layout_problem(layout)
            if problem:
                raise LayoutError(problem)
        except LayoutError as exc:
            msg = f"题目解析失败: {exc}"
            self.logger.error(msg)
            self._save_ocr(lines, None)
            try:
                if self.cfg.get("logging", {}).get("save_annotated", True):
                    from .annotate import annotate_raw
                    ann = annotate_raw(frame.image, lines, frame=frame, note=msg)
                    ann.save(self.logs_dir / "last_annotated.png")
            except Exception:
                try:
                    frame.image.save(self.logs_dir / "last_annotated.png")
                except Exception:
                    pass
            res = CycleResult(ok=False, cycle=idx, error=msg, dry_run=dry_run,
                              warnings=warnings, capture=frame.as_dict(),
                              timings=timings, elapsed=time.monotonic() - t0)
            self._write_result(res)
            return res

        self._save_ocr(lines, layout)
        warnings.extend(layout.warnings)
        self.logger.info("题目 %s: %s", layout.q_number if layout.q_number is not None else "?",
                         layout.stem[:300])
        for letter, text in layout.options.items():
            self.logger.info("  %s. %s", letter, str(text)[:200])
        for w in layout.warnings:
            self.logger.warning("版面提示: %s", w)

        # 4) 字母坐标
        t = time.monotonic()
        loc = locate_letters(frame.image, layout, frame, self.cfg, engine=self.engine)
        timings["locate"] = time.monotonic() - t
        warnings.extend(loc.warnings)
        for letter in layout.letters:
            pos = loc.coords.get(letter)
            if pos is None:
                self.logger.warning("  %s -> 未定位", letter)
            else:
                self.logger.info("  %s -> 图像(%.0f,%.0f) 屏幕(%.0f,%.0f) [%s]%s",
                                 letter, pos.img_x, pos.img_y, pos.screen_x, pos.screen_y,
                                 pos.method, "" if pos.reliable else " (不可靠)")
        for w in loc.warnings:
            self.logger.warning("定位提示: %s", w)

        # 5) 答题
        if self.pause_check and self.pause_check():
            answer_result = AnswerResult(error="paused", source="paused")
            msg = "收到暂停请求：跳过本轮 API 与鼠标移动"
            warnings.append(msg)
            self.logger.info(msg)
        else:
            qhash = hashlib.sha1((layout.stem + "|" + json.dumps(dict(layout.options),
                                                                 ensure_ascii=False)).encode("utf-8")).hexdigest()
            skip_unchanged = bool(self.cfg.get("answer", {}).get("skip_unchanged", False))
            if skip_unchanged and self.last_hash == qhash and self.last_answer:
                answer_result = AnswerResult(answer=list(self.last_answer), source="cache")
                self.logger.info("题干未变化，复用上一轮答案: %s", answer_result.answer)
            else:
                t = time.monotonic()
                try:
                    answer_result = ask_ai(layout, self.cfg, logger=self.logger)
                except Exception as exc:
                    answer_result = AnswerResult(error=f"答题源异常: {exc}", source="api")
                timings["answer"] = time.monotonic() - t
                self.logger.info("答题源: %s model=%s 用时 %.2fs", answer_result.source,
                                 answer_result.model or "-", timings["answer"])
                if answer_result.error:
                    self.logger.warning("答题失败: %s", answer_result.error)
            if answer_result.answer:
                self.last_hash = qhash
                self.last_answer = list(answer_result.answer)

        answer = normalize_letters(answer_result.answer, allowed=layout.letters)
        if answer_result.answer and not answer:
            warnings.append(f"模型答案 {answer_result.answer} 不在本轮检测到的选项中，已丢弃")
            self.logger.warning(warnings[-1])
        if not answer:
            self.logger.warning("本轮没有可用答案，不移动鼠标")

        # 6) 鼠标悬停（dry-run 只校验并打印；热键暂停可在移动中途生效）
        hover_info: Optional[Dict[str, Any]] = None
        moved = False
        if answer and self.pause_check and self.pause_check():
            msg = "收到暂停请求：跳过鼠标移动"
            warnings.append(msg)
            self.logger.info(msg)
        elif answer:
            try:
                hover_info = hover_answers(answer, loc, self.cfg, self.logger, dry_run=dry_run,
                                           should_pause=self.pause_check)
                moved = bool(hover_info.get("moved"))
                if hover_info.get("paused"):
                    warnings.append("鼠标移动过程中收到暂停请求，已停止后续移动")
                    self.logger.info(warnings[-1])
            except PointerError as exc:
                warnings.append(str(exc))
                self.logger.warning("鼠标未移动: %s", exc)
            except Exception as exc:
                if exc.__class__.__name__ == "FailSafeException":
                    raise
                warnings.append(f"鼠标移动异常: {exc}")
                self.logger.warning("鼠标移动异常: %s", exc)

        # 7) 标注图 + 结果
        try:
            if self.cfg.get("logging", {}).get("save_annotated", True):
                ann = annotate(frame.image, layout, loc, frame, answer=answer)
                ann.save(self.logs_dir / "last_annotated.png")
        except Exception as exc:
            self.logger.warning("生成标注图失败: %s", exc)

        elapsed = time.monotonic() - t0
        result = CycleResult(
            ok=True,
            cycle=idx,
            elapsed=elapsed,
            warnings=warnings,
            answer=answer,
            moved=moved,
            dry_run=dry_run,
            coords={k: v.as_dict() for k, v in loc.coords.items()},
            question=layout.as_dict(),
            capture=frame.as_dict(),
            timings=timings,
            hover=hover_info,
        )
        self._write_result(result)
        self.logger.info("第 %d 轮结束：答案=%s moved=%s 总耗时 %.2fs", idx, answer, moved, elapsed)
        return result


# ----------------------------------------------------------------------
# 30 秒 start-to-start 调度
# ----------------------------------------------------------------------

def next_slot_index(elapsed: float, interval: float) -> int:
    """给定本轮已耗时，返回下一个严格晚于现在的槽位编号。

    elapsed=5  -> 1（下一槽在 t0+30）
    elapsed=29 -> 1
    elapsed=30 -> 2（t0+30 已到，使用再下一个槽）
    elapsed=45 -> 2（跳过已经错过的 t0+30，使用 t0+60）
    """
    interval = float(interval)
    if interval <= 0:
        return 1
    k = int(math.ceil(max(0.0, elapsed) / interval))
    if k * interval <= elapsed + 1e-6:
        k += 1
    return max(1, k)


def _state_path(root: Path) -> Path:
    return Path(root) / "state" / "schedule.json"


def _read_state(root: Path) -> Dict[str, Any]:
    path = _state_path(root)
    try:
        with open(path, "r", encoding="utf-8-sig") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_state(root: Path, state: Dict[str, Any]) -> None:
    try:
        _atomic_write_json(_state_path(root), state)
    except Exception:
        pass


def begin_schedule_cycle(root: Path, interval: float, reset: bool = False,
                         reset_after: float = 3600.0) -> Tuple[float, int]:
    """game_assistant 每轮调用一次 skill 时使用：返回 (t0_epoch, cycle_no)。"""
    now = time.time()
    state = _read_state(root)
    t0 = state.get("t0")
    try:
        t0 = float(t0) if t0 is not None else None
    except Exception:
        t0 = None
    if reset or t0 is None or now - t0 > reset_after or now < t0 - 5:
        t0 = now
        state = {"t0": t0, "cycle_no": 0}
    state["cycle_no"] = int(state.get("cycle_no", 0)) + 1
    state["t0"] = t0
    state["interval"] = float(interval)
    state["last_begin"] = now
    _write_state(root, state)
    return float(t0), int(state["cycle_no"])


def end_schedule_cycle(root: Path, t0: float, interval: float,
                       load_seconds: float = 0.0) -> float:
    """计算距离下一个 30s 槽位的等待秒数；超过 30s 会自动跳到下一个槽。"""
    now = time.time()
    elapsed = now - t0
    k = next_slot_index(elapsed, interval)
    next_t = t0 + k * interval
    wait = max(0.0, next_t - now)
    # 下一轮 skill 是新的 Python 进程，会重新加载 OCR 模型；把这段耗时从延迟里扣掉
    if load_seconds > 0:
        wait = max(0.0, wait - min(load_seconds, interval * 0.8))
    state = _read_state(root)
    state.update({
        "t0": float(t0),
        "interval": float(interval),
        "last_end": now,
        "last_load_seconds": float(load_seconds),
        "next_slot_epoch": next_t,
        "last_wait": wait,
    })
    _write_state(root, state)
    return wait


def run_loop(cfg: Dict[str, Any], root: Path, logger: logging.Logger,
             cycles: int = 0, once: bool = False) -> int:
    """独立主循环：按开始到开始排程；超过 interval 自动跳过错过的槽位。"""
    runner = Runner(cfg, root, logger=logger)
    interval = float(cfg.get("schedule", {}).get("interval", 30.0))
    max_cycles = int(cycles or cfg.get("schedule", {}).get("max_cycles", 0) or 0)
    t0 = time.monotonic()
    k = 0
    done = 0
    logger.info("调度启动：interval=%.1fs max_cycles=%s once=%s", interval, max_cycles or "∞", once)

    while True:
        if runner.stop_requested():
            logger.info("检测到 stop.flag，退出调度")
            break
        target = t0 + k * interval
        now = time.monotonic()
        if now < target:
            time.sleep(target - now)
        if runner.stop_requested():
            break

        if runner.pause_requested():
            logger.info("检测到 pause.flag，本槽位跳过")
        else:
            res = runner.cycle(done + 1)
            done += 1
            if res.error == "stop":
                break
            if res.error == "paused":
                pass
            if res.next_wait is None:
                # 独立循环里不写 next_wait；这里补日志
                pass
            if max_cycles and done >= max_cycles:
                break
            if once:
                break

        if once:
            break
        now = time.monotonic()
        elapsed = now - t0
        new_k = next_slot_index(elapsed, interval)
        if new_k > k + 1:
            logger.warning("本轮耗时 %.1fs，已超过 %.0fs；跳到下一个 30s 槽位（跳过 %d 个槽）",
                           elapsed, interval, new_k - k - 1)
        k = new_k
        wait = max(0.0, t0 + k * interval - now)
        logger.info("下一次启动等待 %.1fs（槽位 %d）", wait, k)
    return done
