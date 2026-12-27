# -*- coding: utf-8 -*-
"""
寻找窗口功能 - 根据窗口标题查找窗口句柄(hwnd)

优先匹配可见窗口；若没有，再匹配被最小化/隐藏的窗口（如最小化到托盘的窗口）。
"""

import sys
import win32gui


def find_window(title_keyword):
    keyword = str(title_keyword or "").strip()
    if not keyword:
        print("错误：未指定窗口名")
        return None

    visible, hidden = [], []

    def _enum(hwnd, _):
        title = win32gui.GetWindowText(hwnd)
        if not title or keyword not in title:
            return
        (visible if win32gui.IsWindowVisible(hwnd) else hidden).append((hwnd, title))

    win32gui.EnumWindows(_enum, None)

    matches = visible or hidden
    if matches:
        hwnd, title = matches[0]
        note = "" if visible else "（最小化/隐藏，建议先『激活窗口』）"
        print(f"找到窗口: {title} (hwnd={hwnd}){note}")
        print(f"RETURN:{hwnd}")
        return hwnd

    print(f"未找到窗口: {keyword}")
    return None


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python find_window.py <窗口名关键字>")
        print("示例: python find_window.py 向日葵")
        sys.exit(1)
    sys.exit(0 if find_window(sys.argv[1]) else 1)
