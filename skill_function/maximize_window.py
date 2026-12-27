# -*- coding: utf-8 -*-
"""窗口最大化 - 参数1=hwnd"""

import sys
import win32gui
import win32con


def maximize_window(hwnd):
    try:
        h = int(str(hwnd).strip())
    except (TypeError, ValueError):
        print(f"错误：无效的窗口句柄: {hwnd}")
        return False
    if not win32gui.IsWindow(h):
        print(f"错误：窗口不存在: {h}")
        return False
    win32gui.ShowWindow(h, win32con.SW_MAXIMIZE)
    print(f"窗口 {h} 已最大化")
    return True


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python maximize_window.py <hwnd>")
        sys.exit(1)
    sys.exit(0 if maximize_window(sys.argv[1]) else 1)
