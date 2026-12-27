# -*- coding: utf-8 -*-
"""移动/调整窗口 - 参数 hwnd,x,y,width,height"""

import sys
import win32gui
import win32con


def move_window(hwnd, x, y, width, height):
    try:
        h = int(str(hwnd).strip())
        x, y, width, height = int(float(x)), int(float(y)), int(float(width)), int(float(height))
    except (TypeError, ValueError):
        print("错误：参数必须是数字 (hwnd,x,y,width,height)")
        return False
    if not win32gui.IsWindow(h):
        print(f"错误：窗口不存在: {h}")
        return False
    win32gui.SetWindowPos(h, 0, x, y, width, height, win32con.SWP_NOZORDER)
    print(f"窗口 {h} 移动到 ({x},{y}) 尺寸 {width}x{height}")
    return True


if __name__ == "__main__":
    if len(sys.argv) < 6:
        print("用法: python move_window.py <hwnd> <x> <y> <width> <height>")
        sys.exit(1)
    ok = move_window(*sys.argv[1:6])
    sys.exit(0 if ok else 1)
