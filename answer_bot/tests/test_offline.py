# -*- coding: utf-8 -*-
"""离线回归测试：用 logs/_ocr_*.json + 截图验证版面与字母坐标。"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from PIL import Image
from answer_bot.capture import CaptureFrame
from answer_bot.config import load_config
from answer_bot.layout import OcrLine, parse_layout
from answer_bot.locate import locate_letters
from answer_bot.runner import next_slot_index
from answer_bot.answer_api import extract_letters_from_response

BOT = _ROOT / "answer_bot"


def _load(name: str, image_name: str, origin):
    rows_path = BOT / "logs" / f"_ocr_{name}.json"
    image_path = BOT / "logs" / f"_probe_win_{image_name}.png"
    if not rows_path.exists() or not image_path.exists():
        raise unittest.SkipTest(f"缺少离线标定文件: {rows_path} / {image_path}")
    rows = json.loads(rows_path.read_text(encoding="utf-8"))
    lines = [OcrLine(r["x0"], r["y0"], r["x1"], r["y1"], r["text"], r.get("score", 1.0)) for r in rows]
    img = Image.open(image_path).convert("RGB")
    cfg = load_config(str(BOT / "config.json"))
    layout = parse_layout(lines, cfg)
    frame = CaptureFrame(img, origin[0], origin[1], 1.0, 1.0, "test")
    loc = locate_letters(img, layout, frame, cfg, engine=None)
    return layout, loc


class LayoutLocateTest(unittest.TestCase):
    def test_wps(self):
        layout, loc = _load("wps", "6177682", (0, 0))
        self.assertIn("职业健康检查", layout.stem)
        self.assertEqual(list(layout.options.keys()), ["A", "B", "C", "D", "E"])
        expected = {"A": (1421.5, 455.5), "B": (1582.5, 455.5), "C": (1674.5, 454.0),
                    "D": (1774.0, 454.0), "E": (1904.0, 454.5)}
        for letter, (x, y) in expected.items():
            pos = loc.coords[letter]
            self.assertTrue(pos.reliable, letter)
            self.assertAlmostEqual(pos.screen_x, x, delta=1.5, msg=letter)
            self.assertAlmostEqual(pos.screen_y, y, delta=1.5, msg=letter)

    def test_chrome(self):
        layout, loc = _load("chrome", "18169454", (853, 0))
        self.assertIn("噪声", layout.stem)
        self.assertEqual(list(layout.options.keys()), ["A", "B", "C", "D"])
        # 正文列过滤：不能把左侧目录/右侧 AI 面板拼进来
        joined = layout.stem + " " + " ".join(layout.options.values())
        for bad in ("下载", "知识库", "AI", "阅读"):
            self.assertNotIn(bad, joined)
        expected = {"A": (1277.0, 633.0), "B": (1276.5, 681.5),
                    "C": (1276.5, 727.0), "D": (1277.0, 776.5)}
        for letter, (x, y) in expected.items():
            pos = loc.coords[letter]
            self.assertTrue(pos.reliable, letter)
            self.assertAlmostEqual(pos.screen_x, x, delta=1.5, msg=letter)
            self.assertAlmostEqual(pos.screen_y, y, delta=1.5, msg=letter)


class ScheduleTest(unittest.TestCase):
    def test_next_slot(self):
        cases = {0: 1, 5: 1, 29.9: 1, 30: 2, 30.1: 2, 45: 2, 59.9: 2, 60: 3, 75: 3}
        for elapsed, expected in cases.items():
            self.assertEqual(next_slot_index(elapsed, 30.0), expected, elapsed)


class AnswerParseTest(unittest.TestCase):
    def test_json(self):
        self.assertEqual(extract_letters_from_response('{"answer":["C"]}', "ABCDE"), ["C"])
        self.assertEqual(extract_letters_from_response('思考...\n{"answer":["A","C"]}', "ABCDE"), ["A", "C"])

    def test_fullwidth_and_fallback(self):
        self.assertEqual(extract_letters_from_response('答案是 Ａ', "ABCDE"), ["A"])
        self.assertEqual(extract_letters_from_response('C', "ABCDE"), ["C"])
        self.assertEqual(extract_letters_from_response('{"answer":["C"]}', "ABD"), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
