# -*- coding: utf-8 -*-
"""只用 moveTo 的鼠标悬停：单击不点击、不切前台、不按键。"""
from __future__ import annotations

import time
from typing import Any, Callable, Dict, List, Optional, Sequence

from .locate import LocateResult, LetterPos


class PointerError(RuntimeError):
    pass


def _screen_size() -> tuple[int, int]:
    import pyautogui
    w, h = pyautogui.size()
    return int(w), int(h)


def hover_answers(letters: Sequence[str], loc: LocateResult, cfg: Dict[str, Any],
                  logger: Any = None, dry_run: bool = False,
                  should_pause: Optional[Callable[[], bool]] = None) -> Dict[str, Any]:
    """按答案字母依次悬停。多选走 rounds 轮；任何字母不可靠则整轮放弃。"""
    pointer_cfg = cfg.get("pointer", {})
    duration = float(pointer_cfg.get("duration", 0.25))
    dwell = float(pointer_cfg.get("dwell", 1.0))
    rounds = max(1, int(pointer_cfg.get("rounds", 2)))
    failsafe = bool(pointer_cfg.get("failsafe", True))

    letters = [str(x).upper() for x in letters if str(x).strip()]
    if not letters:
        raise PointerError("答案为空，拒绝移动鼠标")

    missing = [l for l in letters if l not in loc.coords]
    if missing:
        raise PointerError(f"答案字母未定位到: {missing}；整轮放弃移动")
    unreliable = [l for l in letters if not loc.coords[l].reliable]
    if unreliable:
        raise PointerError(f"答案字母坐标不可靠: {unreliable}；整轮放弃移动")

    points: List[LetterPos] = [loc.coords[l] for l in letters]
    for p in points:
        if not (p.screen_x == p.screen_x and p.screen_y == p.screen_y):
            raise PointerError(f"{p.letter} 坐标不是有效数字: {p.as_dict()}")

    sw, sh = _screen_size()
    for p in points:
        # 允许多显示器负坐标，但拒绝明显离谱的坐标
        if not (-sw <= p.screen_x <= 2 * sw and -sh <= p.screen_y <= 2 * sh):
            raise PointerError(f"{p.letter} 坐标超出合理范围: ({p.screen_x:.0f}, {p.screen_y:.0f}) screen={sw}x{sh}")

    planned = [{"letter": p.letter, "x": round(p.screen_x), "y": round(p.screen_y)} for p in points]
    if dry_run:
        if logger:
            logger.info("[dry-run] 不移动鼠标；计划悬停: %s", planned)
        return {"moved": False, "dry_run": True, "planned": planned}

    import pyautogui
    pyautogui.FAILSAFE = failsafe
    pyautogui.PAUSE = 0.05

    if len(points) == 1:
        p = points[0]
        if should_pause and should_pause():
            if logger:
                logger.info("收到暂停请求，取消本次鼠标移动")
            return {"moved": False, "dry_run": False, "planned": planned, "paused": True}
        if logger:
            logger.info("单选：移动鼠标到 %s (%d, %d)", p.letter, round(p.screen_x), round(p.screen_y))
        pyautogui.moveTo(round(p.screen_x), round(p.screen_y), duration=duration)
        return {"moved": True, "dry_run": False, "planned": planned, "rounds": 1}

    if logger:
        logger.info("多选：%s，%d 轮，每点停留 %.2fs", letters, rounds, dwell)
    total = rounds * len(points)
    k = 0
    moved_any = False
    for r in range(rounds):
        for p in points:
            if should_pause and should_pause():
                if logger:
                    logger.info("收到暂停请求，停止后续鼠标移动")
                return {"moved": moved_any, "dry_run": False, "planned": planned,
                        "rounds": rounds, "paused": True}
            k += 1
            if logger:
                logger.info("轮 %d/%d：移动到 %s (%d, %d)", r + 1, rounds, p.letter,
                            round(p.screen_x), round(p.screen_y))
            pyautogui.moveTo(round(p.screen_x), round(p.screen_y), duration=duration)
            moved_any = True
            if k < total:
                end = time.monotonic() + max(0.0, dwell)
                while time.monotonic() < end:
                    if should_pause and should_pause():
                        if logger:
                            logger.info("收到暂停请求，停止后续鼠标移动")
                        return {"moved": moved_any, "dry_run": False, "planned": planned,
                                "rounds": rounds, "paused": True}
                    time.sleep(min(0.05, max(0.0, end - time.monotonic())))
    return {"moved": True, "dry_run": False, "planned": planned, "rounds": rounds}
