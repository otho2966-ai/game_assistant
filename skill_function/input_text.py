# -*- coding: utf-8 -*-
"""
输入文字功能 - 输入指定文字
"""

import sys
import pyautogui

def input_text(text, interval=0.01):
    """
    输入文字
    
    Args:
        text (str): 要输入的文字
        interval (float): 输入间隔（秒）
    """
    try:
        pyautogui.write(text, interval=interval)
        print(f"输入文字: {text}")
        return True
    except Exception as e:
        print(f"输入文字失败: {str(e)}")
        return False

if __name__ == "__main__":
    # 命令行调用示例
    if len(sys.argv) < 2:
        print("用法: python input_text.py <text> [interval]")
        print("示例: python input_text.py \"Hello World\" 0.01")
        sys.exit(1)
    
    text = sys.argv[1]
    interval = float(sys.argv[2]) if len(sys.argv) > 2 else 0.01
    
    input_text(text, interval)