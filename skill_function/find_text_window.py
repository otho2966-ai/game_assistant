# -*- coding: utf-8 -*-
"""窗口找字 - 在指定窗口内查找文字，返回中心坐标

参数1=窗口句柄 hwnd，参数2=要查找的文字（关键字）
返回：命中文字在屏幕上的中心坐标 x,y（同时写入 $x/$y）
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import win32gui
from _ocr_util import capture_window, ocr_find


def find_text_window(hwnd, keyword):
    try:
        h = int(str(hwnd).strip())
    except (TypeError, ValueError):
        print(f"错误：无效的窗口句柄: {hwnd}")
        return False
    if not win32gui.IsWindow(h):
        print(f"错误：窗口不存在: {h}")
        return False
    if not str(keyword).strip():
        print("错误：未指定要查找的文字")
        return False
    try:
        # 窗口若最小化则先恢复（最小化状态无法截取到画面）
        if win32gui.IsIconic(h):
            print("提示：窗口已最小化，先自动恢复...")
            win32gui.ShowWindow(h, 9)  # SW_RESTORE
            import time
            time.sleep(0.3)
        img, (left, top) = capture_window(h)
        hit = ocr_find(img, str(keyword))
        if hit:
            cx, cy, text = hit
            sx, sy = left + cx, top + cy
            print(f"找到文字 '{text}'：窗口内({cx},{cy}) 屏幕({sx},{sy})")
            print(f"RETURN:({sx}, {sy})")
            return True
        print(f"未找到文字: {keyword}")
        return False
    except Exception as e:
        print(f"窗口找字失败: {e}")
        return False


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("用法: python find_text_window.py <hwnd> <文字>")
        sys.exit(1)
    sys.exit(0 if find_text_window(sys.argv[1], sys.argv[2]) else 1)
