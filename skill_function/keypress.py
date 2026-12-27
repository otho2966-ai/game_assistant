# -*- coding: utf-8 -*-
"""
按键功能 - 按下键盘按键
"""

import sys
import pyautogui

def keypress(key, presses=1, interval=0.0):
    """
    按下键盘按键
    
    Args:
        key (str): 按键名称
        presses (int): 按下次数
        interval (float): 按键间隔（秒）
    """
    try:
        pyautogui.press(key, presses=presses, interval=interval)
        print(f"按键: {key}, 次数: {presses}")
        return True
    except Exception as e:
        print(f"按键失败: {str(e)}")
        return False

if __name__ == "__main__":
    # 命令行调用示例
    if len(sys.argv) < 2:
        print("用法: python keypress.py <key> [presses] [interval]")
        print("示例: python keypress.py enter 1 0.0")
        sys.exit(1)
    
    key = sys.argv[1]
    presses = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    interval = float(sys.argv[3]) if len(sys.argv) > 3 else 0.0
    
    keypress(key, presses, interval)