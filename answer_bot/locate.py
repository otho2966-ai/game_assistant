# -*- coding: utf-8 -*-
"""行内列投影：把 A/B/C/D/E 字母从 OCR 框里切出来并换算成屏幕坐标。"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image

from .capture import CaptureFrame
from .layout import OcrLine, OptionBox, QuestionLayout


@dataclass
class LetterPos:
    letter: str
    img_x: float
    img_y: float
    screen_x: float
    screen_y: float
    reliable: bool
    method: str
    box: Tuple[float, float, float, float]

    def as_dict(self) -> Dict[str, Any]:
        return {
            "letter": self.letter,
            "img": [round(self.img_x, 1), round(self.img_y, 1)],
            "screen": [round(self.screen_x, 1), round(self.screen_y, 1)],
            "reliable": self.reliable,
            "method": self.method,
            "box": [round(x, 1) for x in self.box],
        }


@dataclass
class LocateResult:
    coords: Dict[str, LetterPos] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)
    details: List[Dict[str, Any]] = field(default_factory=list)
    all_reliable: bool = False

    def as_dict(self) -> Dict[str, Any]:
        return {
            "coords": {k: v.as_dict() for k, v in self.coords.items()},
            "warnings": list(self.warnings),
            "details": list(self.details),
            "all_reliable": self.all_reliable,
        }


def _ink_mask(gray: np.ndarray, cfg: Dict[str, Any]) -> np.ndarray:
    mode = str(cfg.get("ink_mode") or "auto")
    th = int(cfg.get("ink_threshold", 150))
    if mode == "dark_on_light":
        return gray < th
    if mode == "light_on_dark":
        return gray > th
    med = float(np.median(gray)) if gray.size else 255.0
    if med >= 128.0:
        return gray < th
    return gray > (255 - th)


def _runs(mask: np.ndarray, gap: int) -> List[Tuple[int, int]]:
    """1D 布尔列投影 -> 连续 True 段；相邻段间隙 < gap 时合并。"""
    runs: List[List[int]] = []
    start: Optional[int] = None
    for i, v in enumerate(mask):
        if v and start is None:
            start = i
        elif not v and start is not None:
            runs.append([start, i - 1])
            start = None
    if start is not None:
        runs.append([start, len(mask) - 1])
    if not runs:
        return []
    merged = [runs[0]]
    for a, b in runs[1:]:
        if a - merged[-1][1] - 1 < gap:
            merged[-1][1] = b
        else:
            merged.append([a, b])
    return [(int(a), int(b)) for a, b in merged]


def _candidates(runs: Sequence[Tuple[int, int]], cfg: Dict[str, Any]) -> List[Tuple[int, int, str]]:
    """从细粒度 run 中挑出“字母+点”或“字母与点已连在一起”的候选。"""
    lo = int(cfg.get("letter_min_width", 5))
    hi = int(cfg.get("letter_max_width", 18))
    dot_max = int(cfg.get("dot_max_width", 4))
    dot_gap = int(cfg.get("dot_max_gap", 3))
    merged_gap = int(cfg.get("merged_next_gap_min", 5))

    used = set()
    out: List[Tuple[int, int, str]] = []
    for i, (a, b) in enumerate(runs):
        if i in used:
            continue
        w = b - a + 1
        if not (lo <= w <= hi):
            continue
        if i + 1 < len(runs):
            c, d = runs[i + 1]
            wd = d - c + 1
            gap = c - b - 1
            if 1 <= wd <= dot_max and gap <= dot_gap:
                out.append((a, d, "pair"))
                used.add(i)
                used.add(i + 1)
                continue
        next_gap = (runs[i + 1][0] - b - 1) if i + 1 < len(runs) else 999
        if next_gap >= merged_gap:
            out.append((a, b, "merged"))
            used.add(i)
    return out


def _adaptive_segments(col_mask: np.ndarray, expected: int, cfg: Dict[str, Any]) -> Optional[List[Tuple[int, int]]]:
    """用户原方案的自适应 G：试 4/5/6/8/10/3，直到窄段数量匹配。"""
    nmin = int(cfg.get("narrow_min_width", 6))
    nmax = int(cfg.get("narrow_max_width", 24))
    for gap in (cfg.get("adaptive_gaps") or [4, 5, 6, 8, 10, 3]):
        segs = _runs(col_mask, int(gap))
        narrow = [(a, b) for a, b in segs if nmin <= b - a + 1 <= nmax]
        if len(narrow) == expected:
            return narrow
    return None


def _rec_confirm(engine: Any, crop_rgb: Image.Image, span: Tuple[int, int],
                 cfg: Dict[str, Any]) -> Tuple[Optional[str], float]:
    """rec-only 辅助确认：只认 A~E 单字母；失败返回 (None, 0)。"""
    if engine is None:
        return None, 0.0
    try:
        x0, x1 = span
        w, h = crop_rgb.size
        pad = 1
        l = max(0, int(x0) - pad)
        r = min(w, int(x1) + pad)
        if r <= l:
            return None, 0.0
        sub = crop_rgb.crop((l, 0, r, h))
        scale = int(cfg.get("rec_scale", 4))
        if scale > 1:
            sub = sub.resize((sub.width * scale, sub.height * scale), Image.LANCZOS)
        arr = np.asarray(sub, dtype=np.uint8)[:, :, ::-1].copy()
        call = engine.text_recognizer([arr])
        result = call[0] if isinstance(call, tuple) and len(call) == 2 else call
        if not result:
            return None, 0.0
        item = result[0]
        if isinstance(item, (list, tuple)) and len(item) >= 2:
            text, score = str(item[0]), float(item[1])
        else:
            text, score = str(item), 0.0
        text = text.strip().upper().replace(".", "").replace("。", "").replace("、", "")
        for ch in text:
            if ch in "ABCDE":
                return ch, score
    except Exception:
        return None, 0.0
    return None, 0.0


def locate_letters(image: Image.Image, layout: QuestionLayout, frame: CaptureFrame,
                   cfg: Dict[str, Any], engine: Any = None) -> LocateResult:
    """对每个选项 OCR 框做列投影，返回 A~E 的屏幕悬停坐标。"""
    loc_cfg = cfg.get("locate", {})
    pad = int(loc_cfg.get("crop_pad", 3))
    fine_gap = int(loc_cfg.get("fine_gap", 2))
    confirm_rec = bool(loc_cfg.get("confirm_with_rec", True))
    fallback_factor = float(loc_cfg.get("fallback_estimate_factor", 0.55))

    img = image.convert("RGB")
    W, H = img.size
    result = LocateResult()

    def _put(pos: LetterPos) -> None:
        old = result.coords.get(pos.letter)
        if old is None or (not old.reliable and pos.reliable):
            result.coords[pos.letter] = pos

    for ob in layout.option_boxes:
        line = ob.line
        expected = [l for l in ob.letters if l in layout.options]
        if not expected:
            continue

        left = max(0, int(round(line.x0)) - pad)
        top = max(0, int(round(line.y0)) - pad)
        right = min(W, int(round(line.x1)) + pad + 1)
        bottom = min(H, int(round(line.y1)) + pad + 1)
        if right <= left or bottom <= top:
            result.warnings.append(f"选项框裁剪为空: {ob.letters} box={line.as_dict()}")
            continue

        crop = img.crop((left, top, right, bottom))
        gray = np.asarray(crop.convert("L"), dtype=np.uint8)
        mask = _ink_mask(gray, loc_cfg)
        col_mask = mask.sum(axis=0) > 0
        runs = _runs(col_mask, fine_gap)
        cands = _candidates(runs, loc_cfg)

        method = "fine"
        chosen: Optional[List[Tuple[int, int, str]]] = None
        if len(cands) == len(expected):
            chosen = cands
        elif len(cands) > len(expected) and confirm_rec and engine is not None:
            by_letter: Dict[str, Tuple[Tuple[int, int, str], float]] = {}
            for cand in cands:
                letter, score = _rec_confirm(engine, crop, (cand[0], cand[1]), loc_cfg)
                if letter in expected:
                    old = by_letter.get(letter)
                    if old is None or score > old[1]:
                        by_letter[letter] = (cand, score)
            if len(by_letter) == len(expected) and all(l in by_letter for l in expected):
                chosen = [by_letter[l][0] for l in expected]
                method = "fine+rec"

        if chosen is None:
            segs = _adaptive_segments(col_mask, len(expected), loc_cfg)
            if segs is not None:
                chosen = [(a, b, "adaptive") for a, b in segs]
                method = "adaptive"

        # 横排、无标点（如 "C2012年5月1日"）的单独选项框：
        # 字母就在框的最左侧，直接取第一个窄墨迹段，不再依赖 A. 的点。
        if chosen is None and len(expected) == 1:
            lo = int(loc_cfg.get("letter_min_width", 5))
            hi = int(loc_cfg.get("letter_max_width", 18))
            for a, b in runs:
                w = b - a + 1
                if a <= 30 and lo <= w <= hi:
                    chosen = [(a, b, "first-run")]
                    method = "first-run"
                    break

        detail: Dict[str, Any] = {
            "letters": expected,
            "box": [round(line.x0, 1), round(line.y0, 1), round(line.x1, 1), round(line.y1, 1)],
            "runs": len(runs),
            "candidates": len(cands),
            "candidate_spans": [[a, b, m] for a, b, m in cands],
            "method": method,
        }

        if chosen is None:
            # 兜底：估算第一个字母位置，但标记不可靠；本轮不会移动鼠标
            est_x = line.x0 + fallback_factor * line.height
            est_y = line.cy
            sx, sy = frame.to_screen(est_x, est_y)
            pos = LetterPos(expected[0], est_x, est_y, sx, sy, False, "estimate",
                            (line.x0, line.y0, line.x1, line.y1))
            _put(pos)
            msg = f"选项 {expected} 列投影数量不匹配，估算首字母位置但不移动鼠标"
            result.warnings.append(msg)
            detail["warning"] = msg
            detail["estimate"] = pos.as_dict()
            result.details.append(detail)
            continue

        if method != "fine+rec":
            chosen = sorted(chosen, key=lambda c: c[0])
        if len(chosen) != len(expected):
            msg = f"选项 {expected} 匹配数量异常: {len(chosen)} != {len(expected)}"
            result.warnings.append(msg)
            detail["warning"] = msg
            result.details.append(detail)
            continue

        centers = []
        for letter, (a, b, m) in zip(expected, chosen):
            img_x = left + (a + b) / 2.0
            img_y = line.cy
            sx, sy = frame.to_screen(img_x, img_y)
            pos = LetterPos(letter, img_x, img_y, sx, sy, True, method,
                            (line.x0, line.y0, line.x1, line.y1))
            _put(pos)
            centers.append(pos.as_dict())
        detail["centers"] = centers
        result.details.append(detail)

    # 校验所有检测到的选项字母是否都有可靠坐标
    missing = [l for l in layout.options if l not in result.coords]
    unreliable = [l for l, p in result.coords.items() if not p.reliable]
    if missing:
        result.warnings.append(f"未定位到选项字母: {missing}")
    if unreliable:
        result.warnings.append(f"以下字母坐标不可靠: {unreliable}")
    result.all_reliable = not missing and not unreliable
    return result
