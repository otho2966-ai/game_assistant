# -*- coding: utf-8 -*-
"""
延迟功能 - 延迟指定时间
"""

import sys
import time

def delay(seconds):
    """
    延迟指定秒数
    
    Args:
        seconds (float): 延迟秒数
    """
    try:
        time.sleep(seconds)
        print(f"延迟: {seconds}秒")
        return True
    except Exception as e:
        print(f"延迟失败: {str(e)}")
        return False

if __name__ == "__main__":
    # 命令行调用示例
    if len(sys.argv) < 2:
        print("用法: python delay.py <seconds>")
        print("示例: python delay.py 1.5")
        sys.exit(1)
    
    seconds = float(sys.argv[1])
    delay(seconds)