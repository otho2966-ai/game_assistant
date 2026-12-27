# -*- coding: utf-8 -*-
"""鼠标拖拽 - 参数 x1,y1,x2,y2[,duration]"""

import sys
import pyautogui


def drag_mouse(x1, y1, x2, y2, duration=0.3):
    try:
        pyautogui.moveTo(int(float(x1)), int(float(y1)))
        pyautogui.dragTo(int(float(x2)), int(float(y2)), duration=float(duration), button='left')
        print(f"拖拽 ({int(float(x1))},{int(float(y1))}) -> ({int(float(x2))},{int(float(y2))})")
        return True
    except Exception as e:
        print(f"拖拽失败: {e}")
        return False


if __name__ == "__main__":
    if len(sys.argv) < 5:
        print("用法: python drag_mouse.py <x1> <y1> <x2> <y2> [duration]")
        sys.exit(1)
    ok = drag_mouse(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4],
                    sys.argv[5] if len(sys.argv) > 5 else 0.3)
    sys.exit(0 if ok else 1)
