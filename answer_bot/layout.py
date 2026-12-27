# -*- coding: utf-8 -*-
"""RapidOCR 结果整理、当前屏幕最上面的完整题目与选项行检测。"""
from __future__ import annotations

import math
import re
import unicodedata
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image


class LayoutError(RuntimeError):
    pass


def normalize_text(text: str) -> str:
    """全角转半角，压缩空白。"""
    text = unicodedata.normalize("NFKC", str(text or ""))
    text = text.replace("\u3000", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


@dataclass
class OcrLine:
    x0: float
    y0: float
    x1: float
    y1: float
    text: str
    score: float = 1.0
    raw_text: str = ""

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) / 2.0

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2.0

    @property
    def height(self) -> float:
        return max(1.0, self.y1 - self.y0)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "x0": round(self.x0, 1), "y0": round(self.y0, 1),
            "x1": round(self.x1, 1), "y1": round(self.y1, 1),
            "text": self.text, "score": round(self.score, 4),
        }


@dataclass
class OptionBox:
    line: OcrLine
    letters: List[str]

    def as_dict(self) -> Dict[str, Any]:
        return {"line": self.line.as_dict(), "letters": list(self.letters)}


@dataclass
class QuestionLayout:
    stem: str
    options: "OrderedDict[str, str]"
    q1: OcrLine
    q2: Optional[OcrLine]
    header: Optional[OcrLine]
    q_number: Optional[int] = None
    option_boxes: List[OptionBox] = field(default_factory=list)
    lines: List[OcrLine] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def letters(self) -> List[str]:
        return list(self.options.keys())

    @property
    def prompt_text(self) -> str:
        parts = [f"题目：{self.stem}"]
        opts = [f"{k}. {v}".strip() for k, v in self.options.items() if str(v).strip()]
        if opts:
            parts.append("选项：\n" + "\n".join(opts))
        return "\n".join(parts)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "stem": self.stem,
            "options": dict(self.options),
            "letters": self.letters,
            "q_number": self.q_number,
            "q1": self.q1.as_dict(),
            "q2": self.q2.as_dict() if self.q2 else None,
            "header": self.header.as_dict() if self.header else None,
            "option_boxes": [b.as_dict() for b in self.option_boxes],
            "warnings": list(self.warnings),
        }


def _normalize_ocr_output(result: Any) -> Iterable[Tuple[Any, Any, Any]]:
    if result is None:
        return []
    if hasattr(result, "boxes") and hasattr(result, "txts"):
        scores = getattr(result, "scores", None) or []
        for i, (box, text) in enumerate(zip(result.boxes, result.txts)):
            yield box, text, scores[i] if i < len(scores) else 1.0
        return
    for item in result:
        if item is None:
            continue
        try:
            if len(item) >= 3:
                yield item[0], item[1], item[2]
            elif len(item) == 2:
                yield item[0], item[1], 1.0
        except TypeError:
            continue


def _box_to_xyxy(box: Any) -> Optional[Tuple[float, float, float, float]]:
    try:
        if isinstance(box, np.ndarray):
            box = box.tolist()
        first = box[0]
        if isinstance(first, (list, tuple, np.ndarray)):
            xs = [float(p[0]) for p in box]
            ys = [float(p[1]) for p in box]
            return min(xs), min(ys), max(xs), max(ys)
        return float(box[0]), float(box[1]), float(box[2]), float(box[3])
    except Exception:
        return None


def run_ocr(engine: Any, image: Image.Image, min_score: float = 0.3,
            scale: float = 1.0, max_pixels: int = 24_000_000) -> List[OcrLine]:
    """调用 RapidOCR，统一成 OcrLine 列表。

    scale>1 会先把图放大再识别，小字号/浅色选项更不容易漏检（实测能找回
    漏掉的 D 选项）；坐标会自动除回原图比例。max_pixels 防止 4K 全屏把
    内存/耗时放大得过多。
    """
    img = image.convert("RGB")
    eff = float(scale or 1.0)
    if eff > 1.0 and max_pixels and img.width * img.height * eff * eff > max_pixels:
        eff = max(1.0, math.sqrt(max_pixels / max(1, img.width * img.height)))
    if eff > 1.01:
        img = img.resize((max(1, int(round(img.width * eff))),
                          max(1, int(round(img.height * eff)))), Image.LANCZOS)
    else:
        eff = 1.0
    arr = np.asarray(img, dtype=np.uint8)[:, :, ::-1].copy()
    call = engine(arr)
    result = call[0] if isinstance(call, tuple) and len(call) == 2 else call

    lines: List[OcrLine] = []
    for box, text, score in _normalize_ocr_output(result):
        xyxy = _box_to_xyxy(box)
        if xyxy is None:
            continue
        raw = str(text or "").strip()
        if not raw:
            continue
        try:
            sc = float(score)
        except Exception:
            sc = 1.0
        if sc < min_score:
            continue
        x0, y0, x1, y1 = xyxy
        if eff != 1.0:
            x0, y0, x1, y1 = x0 / eff, y0 / eff, x1 / eff, y1 / eff
        lines.append(OcrLine(x0, y0, x1, y1, normalize_text(raw), sc, raw))
    lines.sort(key=lambda l: (l.y0, l.x0))
    return lines


QUESTION_PATTERNS = [
    re.compile(r"^\s*(\d{1,3})\s*[、.．:：)]\s*"),
    re.compile(r"^\s*(\d{1,3})\s+[\u4e00-\u9fff]"),
    re.compile(r"^\s*(\d{1,3})(?=[\u4e00-\u9fff])"),
]
# 标题/表头/页眉不是题目
TITLE_BAD_WORDS = ("道题", "题库", "及答案", "姓名", "考号", "分数",
                   "单选题", "多选题", "选择题", "判断题", "试卷")


def _has_cjk(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text))


def _question_number(text: str) -> Optional[int]:
    """识别 "5." / "5、" / "5 汉字" / "5汉字" 的题号。"""
    t = normalize_text(text)
    if not t or not _has_cjk(t):
        return None
    if re.match(r"^\s*\d{1,3}\s*/\s*\d+", t):  # 1/4 页码
        return None
    for p in QUESTION_PATTERNS:
        m = p.match(t)
        if m:
            try:
                return int(m.group(1))
            except Exception:
                return None
    return None


def _find_header(lines: Sequence[OcrLine], keywords: Sequence[str]) -> Optional[OcrLine]:
    for line in lines:
        for kw in keywords:
            if kw and kw in line.text:
                return line
    return None


def _find_first_question(lines: Sequence[OcrLine], header: Optional[OcrLine],
                         marker_re: re.Pattern, cfg: Dict[str, Any],
                         require_number: Optional[int] = None) -> Optional[OcrLine]:
    """找屏幕上最上面的“完整题目”（有 A/B 选项），不再限定题号必须是 1。"""
    lay = cfg.get("layout", {})
    min_chars = int(lay.get("q1_min_chars", 10))
    scan_px = float(lay.get("q1_option_scan_px", 600))
    after_px = float(lay.get("q1_search_after_header", 500))
    first_gap = float(lay.get("q1_first_option_gap_px", 200))
    min_opts = int(lay.get("q1_min_option_count", 2))
    col_scan = float(lay.get("column_scan_px", 600))

    def _candidates(start_y: float, end_y: float) -> List[OcrLine]:
        out: List[OcrLine] = []
        for line in lines:
            if line.y0 < start_y or line.y0 > end_y:
                continue
            if header is not None and line is header:
                continue
            if header is not None and abs(line.x0 - header.x0) > col_scan:
                continue
            t = line.text
            if any(bad in t for bad in TITLE_BAD_WORDS):
                continue
            n = _question_number(t)
            if n is None:
                continue
            if require_number is not None and n != require_number:
                continue
            if len(re.sub(r"\s+", "", t)) < min_chars:
                continue
            # 选项必须和题干处于同一水平列
            opts = [other for other in lines
                    if other is not line
                    and line.y1 - 3 <= other.y0 <= line.y1 + scan_px
                    and abs(other.x0 - line.x0) <= col_scan
                    and marker_re.search(other.text)]
            if len(opts) < min_opts:
                continue
            # 第一行选项不能离题干太远；防止把标题/页眉当成题目
            if min(o.y0 for o in opts) - line.y1 > first_gap:
                continue
            out.append(line)
        out.sort(key=lambda l: (l.y0, l.x0))
        return out

    if header is not None:
        cands = _candidates(header.y0 - 2, header.y0 + after_px)
        if cands:
            return cands[0]
    cands = _candidates(float("-inf"), float("inf"))
    return cands[0] if cands else None


def _find_next_question(lines: Sequence[OcrLine], q: OcrLine,
                        cfg: Dict[str, Any]) -> Optional[OcrLine]:
    """找当前题目下方、同一列的第一道新题，作为块边界；题号不限。"""
    lay = cfg.get("layout", {})
    col_scan = float(lay.get("column_scan_px", 600))
    min_chars = int(lay.get("q1_min_chars", 10))
    for line in sorted(lines, key=lambda l: (l.y0, l.x0)):
        if line.y0 <= q.y0 + 3 or line is q:
            continue
        if line.x0 < q.x0 - col_scan or line.x0 > q.x1 + col_scan:
            continue
        if any(bad in line.text for bad in TITLE_BAD_WORDS):
            continue
        # 选项值常以数字开头（如“2小时”“4小时”），不能当成下一题。
        if len(re.sub(r"\s+", "", line.text)) < min_chars:
            continue
        if _question_number(line.text) is not None:
            return line
    return None


def _join(a: str, b: str) -> str:
    a = str(a or "").strip()
    b = str(b or "").strip()
    if not a:
        return b
    if not b:
        return a
    return f"{a} {b}"


def _merge_row(line: OcrLine, lines: Sequence[OcrLine], tol: float,
               max_gap: float) -> OcrLine:
    """把同一行被 OCR 拆开的相邻片段合成一条（如分栏排版的题干）。"""
    row = [line]
    ids = {id(line)}
    changed = True
    while changed:
        changed = False
        cy = sum(x.cy for x in row) / len(row)
        x0 = min(x.x0 for x in row)
        x1 = max(x.x1 for x in row)
        for other in lines:
            if id(other) in ids or abs(other.cy - cy) > tol:
                continue
            if other.x1 < x0 - max_gap or other.x0 > x1 + max_gap:
                continue
            row.append(other)
            ids.add(id(other))
            changed = True
    row.sort(key=lambda l: l.x0)
    text = " ".join(l.text.strip() for l in row if l.text.strip())
    return OcrLine(
        x0=min(l.x0 for l in row), y0=min(l.y0 for l in row),
        x1=max(l.x1 for l in row), y1=max(l.y1 for l in row),
        text=text, score=min(float(l.score) for l in row),
    )


def _find_unlabeled_question(lines: Sequence[OcrLine], header: Optional[OcrLine],
                             cfg: Dict[str, Any]) -> Optional[OcrLine]:
    """无题号、无 A/B 标记的页面：找页头下方最上面的题干行。"""
    lay = cfg.get("layout", {})
    min_chars = int(lay.get("q1_min_chars", 10))
    scan_px = float(lay.get("q1_option_scan_px", 600))
    after_px = float(lay.get("q1_search_after_header", 500))
    first_gap = float(lay.get("q1_first_option_gap_px", 200))
    gap = float(lay.get("unlabeled_option_gap_px", 24))
    tol = float(lay.get("unlabeled_row_tolerance_px", 16))
    merge_gap = float(lay.get("unlabeled_merge_gap_px", 60))
    col_scan = float(lay.get("column_scan_px", 600))
    stop_words = [str(x) for x in (lay.get("option_stop_keywords") or [
        "提交答案", "下一题", "上一题", "查看结果", "重新抽题", "错题重练", "返回首页",
    ])]

    def _collect(start_y: float, end_y: float) -> List[Tuple[int, float, OcrLine]]:
        found: List[Tuple[int, float, OcrLine]] = []
        seen = set()
        for raw in sorted(lines, key=lambda l: (l.y0, l.x0)):
            if raw.y0 < start_y or raw.y0 > end_y:
                continue
            line = _merge_row(raw, lines, tol, merge_gap)
            key = (round(line.y0), round(line.x0), round(line.x1))
            if key in seen:
                continue
            seen.add(key)
            text = line.text.strip()
            if not text or not _has_cjk(text):
                continue
            if len(re.sub(r"\s+", "", text)) < min_chars:
                continue
            if any(bad in text for bad in TITLE_BAD_WORDS):
                continue
            if any(word and word in text for word in stop_words):
                continue
            below = [
                other for other in lines
                if id(other) != id(raw)
                and other.y0 >= line.y1 + gap
                and other.y0 <= line.y1 + scan_px
                and line.x0 - col_scan <= other.x0 <= line.x1 + col_scan
                and other.text.strip()
                and not any(word and word in other.text for word in stop_words)
            ]
            rows: List[float] = []
            for other in sorted(below, key=lambda l: (l.cy, l.x0)):
                if not rows or abs(other.cy - rows[-1]) > tol:
                    rows.append(other.cy)
            if len(rows) < 2:
                continue
            if min(other.y0 for other in below) - line.y1 > first_gap:
                continue
            looks_like_question = any(x in text for x in ("（）", "()", "?", "？"))
            found.append((0 if looks_like_question else 1, line.y0, line))
        return found

    candidates: List[Tuple[int, float, OcrLine]] = []
    if header is not None:
        candidates = _collect(header.y0 - 2, header.y0 + after_px)
        if not candidates:
            # 页头找到了，但题目更靠下：至少排除页头上方的工具栏/导航。
            candidates = _collect(header.y0 - 2, float("inf"))
    if not candidates:
        candidates = _collect(float("-inf"), float("inf"))
    if not candidates:
        return None
    candidates.sort(key=lambda x: (x[0], x[1]))
    return candidates[0][2]


def _infer_unlabeled_options(q1: OcrLine, block: Sequence[OcrLine],
                             lay: Dict[str, Any]):
    """当页面把 A/B/C 放在圆角框里、OCR 没识别出字母时，按行顺序推断选项。"""
    gap = float(lay.get("unlabeled_option_gap_px", 24))
    tol = float(lay.get("unlabeled_row_tolerance_px", 16))
    label_pad = float(lay.get("unlabeled_label_pad_px", 60))
    col_scan = float(lay.get("column_scan_px", 600))
    stop_words = [str(x) for x in (lay.get("option_stop_keywords") or [
        "提交答案", "下一题", "上一题", "查看结果", "重新抽题", "错题重练", "返回首页",
    ])]

    candidates: List[OcrLine] = []
    for line in block:
        if line is q1:
            continue
        if line.x0 < q1.x0 - col_scan or line.x0 > q1.x1 + col_scan:
            continue
        if line.y0 < q1.y1 + gap:
            continue
        text = line.text.strip()
        if not text:
            continue
        if any(word and word in text for word in stop_words):
            break
        candidates.append(line)
    if len(candidates) < 2:
        return None

    groups: List[Dict[str, Any]] = []
    for line in sorted(candidates, key=lambda l: (l.cy, l.x0)):
        if groups and abs(line.cy - groups[-1]["cy"]) <= tol:
            group = groups[-1]
            group["lines"].append(line)
            group["cy"] = (group["cy"] + line.cy) / 2.0
            group["y0"] = min(group["y0"], line.y0)
            group["y1"] = max(group["y1"], line.y1)
        else:
            groups.append({"lines": [line], "cy": line.cy, "y0": line.y0, "y1": line.y1})
    groups = groups[:5]
    if len(groups) < 2:
        return None

    options: "OrderedDict[str, str]" = OrderedDict()
    boxes: List[OptionBox] = []
    for idx, group in enumerate(groups):
        letter = chr(ord("A") + idx)
        parts = [l.text.strip() for l in sorted(group["lines"], key=lambda l: l.x0) if l.text.strip()]
        text = " ".join(parts).strip()
        if not text:
            continue
        x0 = max(0.0, min(l.x0 for l in group["lines"]) - label_pad)
        x1 = max(l.x1 for l in group["lines"])
        synthetic = OcrLine(
            x0=x0, y0=group["y0"], x1=x1, y1=group["y1"], text=text,
            score=min(float(l.score) for l in group["lines"]),
        )
        options[letter] = text
        boxes.append(OptionBox(synthetic, [letter]))
    if len(options) < 2:
        return None
    return options, boxes


def guess_question_line(lines: Sequence[OcrLine],
                        cfg: Dict[str, Any]) -> Optional[OcrLine]:
    """解析失败时尽力猜出题目第一行，用于失败提示（不保证选项完整）。"""
    lay = cfg.get("layout", {})
    marker_re = re.compile(str(lay.get("option_marker_regex") or
                               r"(?<![A-Za-z0-9])([A-Ea-e])(?:\s*[.．、:：。）)]|\s*[,，;；]\s*(?=[0-9\u4e00-\u9fff])|\s*(?=[0-9\u4e00-\u9fff]))"))
    header = _find_header(lines, [str(x) for x in (lay.get("header_keywords") or [])])
    q1 = _find_first_question(lines, header, marker_re, cfg)
    if q1 is not None:
        return q1
    return _find_unlabeled_question(lines, header, cfg)


def parse_layout(lines: Sequence[OcrLine], cfg: Dict[str, Any]) -> QuestionLayout:
    """锁定当前屏幕最上面的完整题目，组装题干与 A~E 选项。

    - 默认不限定题号：滚动到第 5 题，就答第 5 题
    - layout.require_q1=true 时才强制只找第 1 题
    """
    lay = cfg.get("layout", {})
    marker_re = re.compile(str(lay.get("option_marker_regex") or
                               r"(?<![A-Za-z0-9])([A-Ea-e])(?:\s*[.．、:：。）)]|\s*[,，;；]\s*(?=[0-9\u4e00-\u9fff])|\s*(?=[0-9\u4e00-\u9fff]))"))
    header_keywords = [str(x) for x in (lay.get("header_keywords") or [])]
    warnings: List[str] = []

    header = _find_header(lines, header_keywords)
    require_q1 = bool(lay.get("require_q1", False))
    require_number = 1 if require_q1 else None
    q1 = _find_first_question(lines, header, marker_re, cfg, require_number=require_number)
    if q1 is None and bool(lay.get("unlabeled_options", True)):
        q1 = _find_unlabeled_question(lines, header, cfg)
        if q1 is not None:
            warnings.append("未找到题号/A~E 标记，按无编号页面解析")
    if q1 is None:
        raise LayoutError("未找到当前屏幕上的完整题目（题干 + 至少 2 个选项）")
    q_number = _question_number(q1.text)

    q2 = _find_next_question(lines, q1, cfg)
    q2_y = q2.y0 if q2 is not None else q1.y1 + float(lay.get("q2_fallback_px", 500))
    if q2 is None:
        warnings.append("未找到下一题，使用当前题下方固定距离作为块边界")

    block = [l for l in lines
             if l is not q1 and l.y0 >= q1.y0 - 1 and l.y0 < q2_y]

    # Chrome 页面常带左侧目录/右侧 AI 面板。用 Q1 与选项行的横向范围锁定正文列，
    # 避免把侧栏文字拼进题干或选项。
    marker_lines = [l for l in block if marker_re.search(l.text)]
    if bool(lay.get("column_filter", True)) and marker_lines:
        margin = float(lay.get("column_margin_px", 40))
        col_scan = float(lay.get("column_scan_px", 600))
        # 只把“和 Q1 同一水平列”的选项行用于估计正文列；屏幕模式下终端里的
        # "A -> ..." / "D. ..." 等日志行不会把正文列拉到左边去。
        near_markers = [l for l in marker_lines
                        if l.x0 >= q1.x0 - col_scan and l.x0 <= q1.x1 + col_scan]
        use_markers = near_markers or marker_lines
        xs0 = [q1.x0] + [l.x0 for l in use_markers]
        xs1 = [q1.x1] + [l.x1 for l in use_markers]
        col_left = min(xs0) - margin
        col_right = max(xs1) + margin
        block = [l for l in block if l.x0 >= col_left - 10 and l.x0 <= col_right]

    block.sort(key=lambda l: (round(l.cy / 8.0), l.x0))

    stem_parts: List[str] = [q1.text]
    options: "OrderedDict[str, str]" = OrderedDict()
    option_boxes: List[OptionBox] = []
    seen_option = False
    current_letter: Optional[str] = None
    stem_continuation = bool(lay.get("stem_include_continuation", True))

    for line in block:
        text = line.text
        markers = list(marker_re.finditer(text))
        if markers:
            letters = [m.group(1).upper() for m in markers]
            prefix = text[:markers[0].start()].strip()
            if prefix:
                if not seen_option:
                    if stem_continuation:
                        stem_parts.append(prefix)
                elif current_letter:
                    options[current_letter] = _join(options.get(current_letter, ""), prefix)
            seen_option = True
            for i, m in enumerate(markers):
                letter = letters[i]
                seg_end = markers[i + 1].start() if i + 1 < len(markers) else len(text)
                seg = text[m.end():seg_end].strip()
                if seg:
                    options[letter] = _join(options.get(letter, ""), seg)
                else:
                    options.setdefault(letter, "")
                current_letter = letter
            option_boxes.append(OptionBox(line, letters))
        else:
            if not seen_option:
                if stem_continuation:
                    stem_parts.append(text)
            elif current_letter:
                options[current_letter] = _join(options.get(current_letter, ""), text)

    stem = " ".join(x for x in stem_parts if str(x).strip()).strip()
    stem = re.sub(r"^\s*\d{1,3}\s*[、.．:：)]\s*", "", stem)
    stem = re.sub(r"^\s*\d{1,3}(?=[\u4e00-\u9fff])", "", stem).strip()

    ordered: "OrderedDict[str, str]" = OrderedDict()
    for letter in "ABCDE":
        if letter in options:
            ordered[letter] = options[letter].strip()
    if not ordered and bool(lay.get("unlabeled_options", True)):
        inferred = _infer_unlabeled_options(q1, block, lay)
        if inferred:
            ordered, option_boxes = inferred
            stem = q1.text.strip()
            warnings.append("未识别到 A~E 标记，按行顺序推断选项 A/B/C")
    if not ordered:
        raise LayoutError("识别到题目，但没有解析出任何选项（A~E）")

    deduped: List[OptionBox] = []
    seen_boxes = set()
    for ob in option_boxes:
        key = (round(ob.line.x0 / 3), round(ob.line.y0 / 3),
               round(ob.line.x1 / 3), round(ob.line.y1 / 3), tuple(ob.letters))
        if key in seen_boxes:
            continue
        seen_boxes.add(key)
        deduped.append(ob)

    if not stem:
        stem = q1.text
    return QuestionLayout(
        stem=stem,
        options=ordered,
        q1=q1,
        q2=q2,
        header=header,
        q_number=q_number,
        option_boxes=deduped,
        lines=list(lines),
        warnings=warnings,
    )


# 页面导航/课程卡片/按钮文案，出现两个以上就认为不是题目
_UI_WORDS = (
    "网址导航", "百度一下", "淘宝", "京东", "谷歌", "热门游戏", "爱奇艺",
    "系统重装", "我的班级", "人学习", "门课", "已结束", "未开始", "考试",
    "课程", "公告", "登录", "注册", "首页", "更多", "刷新", "下载", "设置",
    "搜索", "返回", "提交答案", "上一题", "下一题", "重新抽题", "错题重练",
    "学员", "平台", "工作台", "工具栏", "书签",
)
_QUESTION_HINTS = (
    "什么", "哪", "多长", "多少", "是否", "下列", "以下", "属于", "最",
    "正确", "错误", "可能", "原因", "机制", "诊断", "治疗", "处理", "应",
    "？", "（）", "()", "____", "___", "如何", "怎样", "哪项", "哪种",
    "主要", "损害", "表现", "症状", "特点", "原则", "标准", "措施",
    "预防", "分级", "分类", "浓度", "时间", "剂量", "作用", "影响",
    "需要", "应该", "宜", "指", "目的", "意义", "禁忌", "适应",
)


def layout_problem(layout: Any) -> str:
    """返回空串表示“像一道题”；否则返回原因，供各技能拒绝误识别。"""
    stem = str(getattr(layout, "stem", "") or "").strip()
    options = dict(getattr(layout, "options", {}) or {})
    if len(stem) < 8:
        return "题干太短"
    if not 2 <= len(options) <= 5:
        return f"选项数量异常（{len(options)} 个）"
    ui_hits = sum(1 for w in _UI_WORDS if w in stem)
    if ui_hits >= 2:
        return "题干里混入了页面导航/课程卡片文字"
    ui_opts = sum(1 for v in options.values()
                  if sum(1 for w in _UI_WORDS if w in str(v)) >= 1)
    if ui_opts >= 2:
        return "选项里混入了页面导航/课程卡片文字"
    has_question_signal = (getattr(layout, "q_number", None) is not None
                           or any(h in stem for h in _QUESTION_HINTS))
    if not has_question_signal:
        return "题干不像问句（没有题号/疑问词）"
    return ""

