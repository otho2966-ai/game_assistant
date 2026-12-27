# -*- coding: utf-8 -*-
"""鼠标双击 - 参数 x,y[,interval]"""

import sys
import pyautogui


def double_click(x, y, interval=0.05):
    try:
        pyautogui.doubleClick(int(float(x)), int(float(y)), interval=float(interval))
        print(f"双击 ({int(float(x))}, {int(float(y))})")
        return True
    except Exception as e:
        print(f"双击失败: {e}")
        return False


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("用法: python double_click.py <x> <y> [interval]")
        sys.exit(1)
    ok = double_click(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else 0.05)
    sys.exit(0 if ok else 1)
