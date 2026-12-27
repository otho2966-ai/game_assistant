# -*- coding: utf-8 -*-
"""
全屏截图功能 - 截取全屏并保存
"""

import sys
import os
import datetime
import pyautogui

def screenshot_fullscreen(save_path):
    """
    截取全屏并保存
    
    Args:
        save_path (str): 保存路径
    """
    # 处理路径
    if not save_path:
        print("错误：未指定保存路径")
        return False
    
    # 处理@符号
    save_path = save_path.lstrip('@')
    
    # 如果是目录路径，添加默认文件名
    if os.path.isdir(save_path) or save_path.endswith('\\') or save_path.endswith('/'):
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        save_path = os.path.join(save_path, f"screenshot_{timestamp}.png")
    elif not os.path.splitext(save_path)[1]:
        save_path = save_path + ".png"
    
    try:
        screenshot = pyautogui.screenshot()
        screenshot.save(save_path)
        print(f"全屏截图保存至: {save_path}")
        print(f"RETURN:{save_path}")
        return True
    except Exception as e:
        print(f"全屏截图失败: {str(e)}")
        return False

if __name__ == "__main__":
    # 命令行调用示例
    if len(sys.argv) < 2:
        print("用法: python screenshot_fullscreen.py <save_path>")
        print("示例: python screenshot_fullscreen.py D:\\test.png")
        sys.exit(1)
    
    save_path = sys.argv[1]
    screenshot_fullscreen(save_path)