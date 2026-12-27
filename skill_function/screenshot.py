# -*- coding: utf-8 -*-
"""
截图功能 - 截取指定区域并保存
"""

import sys
import os
import datetime
import pyautogui

def screenshot(save_path, x=0, y=0, width=1920, height=1080):
    """
    截取指定区域并保存
    
    Args:
        save_path (str): 保存路径
        x (int): 起始X坐标
        y (int): 起始Y坐标
        width (int): 宽度
        height (int): 高度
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
        screenshot = pyautogui.screenshot(region=(x, y, width, height))
        screenshot.save(save_path)
        print(f"截图保存至: {save_path}")
        print(f"RETURN:{save_path}")
        return True
    except Exception as e:
        print(f"截图失败: {str(e)}")
        return False

if __name__ == "__main__":
    # 命令行调用示例
    if len(sys.argv) < 2:
        print("用法: python screenshot.py <save_path> [x] [y] [width] [height]")
        print("示例: python screenshot.py D:\\test.png 0 0 1920 1080")
        sys.exit(1)
    
    save_path = sys.argv[1]
    x = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    y = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    width = int(sys.argv[4]) if len(sys.argv) > 4 else 1920
    height = int(sys.argv[5]) if len(sys.argv) > 5 else 1080
    
    screenshot(save_path, x, y, width, height)