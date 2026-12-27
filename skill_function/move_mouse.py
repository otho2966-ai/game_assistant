# -*- coding: utf-8 -*-
"""鼠标移动 - 参数 x,y[,duration]"""

import sys
import pyautogui


def move_mouse(x, y, duration=0.2):
    try:
        pyautogui.moveTo(int(float(x)), int(float(y)), duration=float(duration))
        print(f"鼠标移动到 ({int(float(x))}, {int(float(y))})")
        return True
    except Exception as e:
        print(f"鼠标移动失败: {e}")
        return False


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("用法: python move_mouse.py <x> <y> [duration]")
        sys.exit(1)
    ok = move_mouse(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else 0.2)
    sys.exit(0 if ok else 1)
