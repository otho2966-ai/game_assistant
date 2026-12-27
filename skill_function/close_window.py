# -*- coding: utf-8 -*-
"""关闭窗口 - 参数1=hwnd"""

import sys
import win32gui
import win32con


def close_window(hwnd):
    try:
        h = int(str(hwnd).strip())
    except (TypeError, ValueError):
        print(f"错误：无效的窗口句柄: {hwnd}")
        return False
    if not win32gui.IsWindow(h):
        print(f"错误：窗口不存在: {h}")
        return False
    win32gui.PostMessage(h, win32con.WM_CLOSE, 0, 0)
    print(f"已发送关闭信号到窗口: {h}")
    return True


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python close_window.py <hwnd>")
        sys.exit(1)
    sys.exit(0 if close_window(sys.argv[1]) else 1)
