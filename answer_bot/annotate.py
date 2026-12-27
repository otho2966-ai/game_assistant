# -*- coding: utf-8 -*-
"""生成 last_annotated.png：当前题目框、选项框、字母圆圈。"""
from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Sequence

from PIL import Image, ImageDraw, ImageFont

from .capture import CaptureFrame
from .layout import QuestionLayout
from .locate import LocateResult


def _font(size: int = 20) -> ImageFont.ImageFont:
    for path in (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\segoeui.ttf"):
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            pass
    return ImageFont.load_default()


def annotate(image: Image.Image, layout: Optional[QuestionLayout],
             loc: Optional[LocateResult], frame: Optional[CaptureFrame],
             answer: Optional[Sequence[str]] = None,
             draw_all_ocr: bool = True) -> Image.Image:
    img = image.convert("RGB").copy()
    draw = ImageDraw.Draw(img)
    font = _font(20)
    small = _font(14)

    if draw_all_ocr and layout is not None:
        for line in layout.lines:
            try:
                draw.rectangle([line.x0, line.y0, line.x1, line.y1], outline=(200, 200, 200), width=1)
            except Exception:
                pass

    if layout is not None:
        q = layout.q1
        q_label = f"Q{layout.q_number}" if getattr(layout, "q_number", None) is not None else "Q"
        draw.rectangle([q.x0 - 3, q.y0 - 3, q.x1 + 3, q.y1 + 3], outline=(0, 120, 255), width=2)
        draw.text((max(2, q.x0 - 3), max(2, q.y0 - 22)), q_label, fill=(0, 120, 255), font=small)
        if layout.q2 is not None:
            q2 = layout.q2
            draw.rectangle([q2.x0 - 2, q2.y0 - 2, q2.x1 + 2, q2.y1 + 2], outline=(160, 160, 160), width=1)
            draw.text((max(2, q2.x0 - 2), max(2, q2.y0 - 18)), "NEXT", fill=(160, 160, 160), font=small)
        for ob in layout.option_boxes:
            line = ob.line
            draw.rectangle([line.x0 - 2, line.y0 - 2, line.x1 + 2, line.y1 + 2],
                           outline=(0, 170, 80), width=1)

    if loc is not None:
        r = 14
        for letter, p in loc.coords.items():
            x, y = p.img_x, p.img_y
            color = (230, 30, 30) if p.reliable else (230, 140, 0)
            draw.ellipse([x - r, y - r, x + r, y + r], outline=color, width=3)
            draw.line([x - 6, y, x + 6, y], fill=color, width=1)
            draw.line([x, y - 6, x, y + 6], fill=color, width=1)
            label = f"{letter}"
            try:
                bbox = draw.textbbox((0, 0), label, font=font)
                tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
            except Exception:
                tw, th = 12, 16
            tx = x - tw / 2
            ty = y - r - th - 4
            draw.rectangle([tx - 2, ty - 1, tx + tw + 2, ty + th + 1], fill=(255, 255, 255))
            draw.text((tx, ty), label, fill=color, font=font)

    header = time.strftime("%Y-%m-%d %H:%M:%S")
    if frame is not None:
        header += f" | {frame.source} {frame.image.size} origin=({frame.origin_x},{frame.origin_y}) scale=({frame.scale_x:.2f},{frame.scale_y:.2f})"
    if answer:
        header += " | answer=" + ",".join(answer)
    draw.rectangle([4, 4, min(img.width - 1, 900), 26], fill=(0, 0, 0))
    draw.text((8, 6), header, fill=(255, 255, 255), font=small)
    return img


def annotate_raw(image: Image.Image, lines: Sequence[Any], frame: Optional[CaptureFrame] = None,
                 note: str = "") -> Image.Image:
    """版面解析失败时的调试图：把所有 OCR 框画出来。"""
    img = image.convert("RGB").copy()
    draw = ImageDraw.Draw(img)
    small = _font(14)
    for line in lines:
        try:
            draw.rectangle([line.x0, line.y0, line.x1, line.y1], outline=(220, 80, 80), width=1)
        except Exception:
            pass
    header = time.strftime("%Y-%m-%d %H:%M:%S")
    if frame is not None:
        header += f" | {frame.source} {frame.image.size}"
    if note:
        header += " | " + note[:120]
    draw.rectangle([4, 4, min(img.width - 1, 1200), 26], fill=(0, 0, 0))
    draw.text((8, 6), header, fill=(255, 255, 255), font=small)
    return img
