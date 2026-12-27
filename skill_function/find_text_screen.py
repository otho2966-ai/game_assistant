# -*- coding: utf-8 -*-
"""全屏找字 - 在整个屏幕查找文字，返回中心坐标

参数1=要查找的文字（关键字）；返回中心坐标 x,y（同时写入 $x/$y）
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _ocr_util import capture_screen, ocr_find


def find_text_screen(keyword):
    if not str(keyword).strip():
        print("错误：未指定要查找的文字")
        return False
    try:
        img, (left, top) = capture_screen()
        hit = ocr_find(img, str(keyword))
        if hit:
            cx, cy, text = hit
            sx, sy = left + cx, top + cy
            print(f"找到文字 '{text}'：屏幕({sx},{sy})")
            print(f"RETURN:({sx}, {sy})")
            return True
        print(f"未找到文字: {keyword}")
        return False
    except Exception as e:
        print(f"全屏找字失败: {e}")
        return False


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python find_text_screen.py <文字>")
        sys.exit(1)
    sys.exit(0 if find_text_screen(sys.argv[1]) else 1)
