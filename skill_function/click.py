# -*- coding: utf-8 -*-
"""
点击功能 - 在指定坐标点击
"""

import sys
import pyautogui

def click(x, y, button='left', clicks=1, interval=0.0):
    """
    在指定坐标点击
    
    Args:
        x (int): X坐标
        y (int): Y坐标
        button (str): 鼠标按钮 ('left', 'right', 'middle')
        clicks (int): 点击次数
        interval (float): 点击间隔（秒）
    """
    try:
        pyautogui.click(x, y, button=button, clicks=clicks, interval=interval)
        print(f"点击: ({x}, {y}), 按钮: {button}, 次数: {clicks}")
        return True
    except Exception as e:
        print(f"点击失败: {str(e)}")
        return False

if __name__ == "__main__":
    # 命令行调用示例
    if len(sys.argv) < 3:
        print("用法: python click.py <x> <y> [button] [clicks] [interval]")
        print("示例: python click.py 100 200 left 1 0.0")
        sys.exit(1)
    
    x = int(sys.argv[1])
    y = int(sys.argv[2])
    button = sys.argv[3] if len(sys.argv) > 3 else 'left'
    clicks = int(sys.argv[4]) if len(sys.argv) > 4 else 1
    interval = float(sys.argv[5]) if len(sys.argv) > 5 else 0.0
    
    click(x, y, button, clicks, interval)