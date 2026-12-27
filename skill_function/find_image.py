# -*- coding: utf-8 -*-
"""
找图功能 - 在屏幕上查找图片
"""

import sys
import os
import pyautogui

def find_image(template_path, region=None, confidence=0.8):
    """
    在屏幕上查找图片
    
    Args:
        template_path (str): 模板图片路径
        region (tuple): 搜索区域 (x, y, width, height)，None表示全屏
        confidence (float): 匹配置信度 (0-1)
    
    Returns:
        tuple: (找到的坐标 (x, y), None) 或 (None, None)
    """
    if not os.path.exists(template_path):
        print(f"错误：模板图片不存在: {template_path}")
        return None, None
    
    try:
        try:
            if region:
                location = pyautogui.locateOnScreen(
                    template_path,
                    region=region,
                    confidence=confidence
                )
            else:
                location = pyautogui.locateOnScreen(template_path, confidence=confidence)
        except Exception as find_err:
            # 新版 pyautogui/pyscreeze 未找到图片时会抛出 ImageNotFoundException
            if type(find_err).__name__ == 'ImageNotFoundException':
                location = None
            else:
                raise

        if location:
            x, y = pyautogui.center(location)
            print(f"找到图片: ({x}, {y})")
            print(f"RETURN:({x}, {y})")
            return (x, y), location
        else:
            print(f"未找到图片: {template_path}")
            return None, None
    except Exception as e:
        print(f"找图失败: {str(e)}")
        return None, None

if __name__ == "__main__":
    # 命令行调用示例
    if len(sys.argv) < 2:
        print("用法: python find_image.py <template_path> [x] [y] [width] [height] [confidence]")
        print("示例（全屏）: python find_image.py D:\\template.png")
        print("示例（区域）: python find_image.py D:\\template.png 0 0 1920 1080 0.8")
        sys.exit(1)
    
    template_path = sys.argv[1]
    
    # 检查是否指定了区域
    if len(sys.argv) >= 6:
        x = int(sys.argv[2])
        y = int(sys.argv[3])
        width = int(sys.argv[4])
        height = int(sys.argv[5])
        region = (x, y, width, height)
        confidence = float(sys.argv[6]) if len(sys.argv) > 6 else 0.8
    else:
        region = None
        confidence = float(sys.argv[2]) if len(sys.argv) > 2 else 0.8
    
    # 找到图片返回 0（成功），未找到返回 1（失败），便于脚本条件判断
    result, _ = find_image(template_path, region, confidence)
    sys.exit(0 if result else 1)