# -*- coding: utf-8 -*-
"""窗口置顶 - 参数1=hwnd，参数2=1置顶/0取消(默认1)"""

import sys
import win32gui
import win32con


def set_topmost(hwnd, topmost=1):
    try:
        h = int(str(hwnd).strip())
    except (TypeError, ValueError):
        print(f"错误：无效的窗口句柄: {hwnd}")
        return False
    if not win32gui.IsWindow(h):
        print(f"错误：窗口不存在: {h}")
        return False
    on = str(topmost).strip() not in ('0', 'false', 'False', '')
    flag = win32con.HWND_TOPMOST if on else win32con.HWND_NOTOPMOST
    win32gui.SetWindowPos(h, flag, 0, 0, 0, 0,
                          win32con.SWP_NOMOVE | win32con.SWP_NOSIZE)
    print(f"窗口 {h} " + ("已置顶" if on else "已取消置顶"))
    return True


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python set_topmost.py <hwnd> [1/0]")
        sys.exit(1)
    ok = set_topmost(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else 1)
    sys.exit(0 if ok else 1)
