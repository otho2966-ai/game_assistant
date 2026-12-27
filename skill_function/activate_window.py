# -*- coding: utf-8 -*-
"""激活窗口 - 恢复并置为前台（参数1=窗口句柄 hwnd）"""

import sys
import win32gui
import win32con


def activate_window(hwnd):
    try:
        h = int(str(hwnd).strip())
    except (TypeError, ValueError):
        print(f"错误：无效的窗口句柄: {hwnd}")
        return False
    if not win32gui.IsWindow(h):
        print(f"错误：窗口不存在: {h}")
        return False
    try:
        # SW_RESTORE：最小化的会还原，隐藏的会显示，并激活
        win32gui.ShowWindow(h, win32con.SW_RESTORE)
        try:
            win32gui.SetForegroundWindow(h)
        except Exception:
            # 前台锁限制时退而求其次
            win32gui.BringWindowToTop(h)
            win32gui.SetWindowPos(h, win32con.HWND_TOP, 0, 0, 0, 0,
                                  win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_SHOWWINDOW)
        print(f"已激活窗口: {h}")
        return True
    except Exception as e:
        print(f"激活窗口失败: {e}")
        return False


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python activate_window.py <hwnd>")
        sys.exit(1)
    sys.exit(0 if activate_window(sys.argv[1]) else 1)
