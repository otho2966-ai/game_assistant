# -*- coding: utf-8 -*-
"""OCR 找字公共工具（文件名以 _ 开头，不会出现在功能按钮里）"""

import ctypes
import numpy as np
import win32gui
import win32ui
from PIL import Image


def capture_window(hwnd):
    """截取窗口（含标题栏/边框），返回 (PIL图像, (窗口左上角屏幕坐标))"""
    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    w, h = right - left, bottom - top
    hwnd_dc = win32gui.GetWindowDC(hwnd)
    mfc_dc = win32ui.CreateDCFromHandle(hwnd_dc)
    save_dc = mfc_dc.CreateCompatibleDC()
    bmp = win32ui.CreateBitmap()
    bmp.CreateCompatibleBitmap(mfc_dc, w, h)
    save_dc.SelectObject(bmp)
    # PrintWindow + PW_RENDERFULLCONTENT，即使窗口被遮挡也能截到内容
    ctypes.windll.user32.PrintWindow(hwnd, save_dc.GetSafeHdc(), 2)
    info = bmp.GetInfo()
    bits = bmp.GetBitmapBits(True)
    img = Image.frombuffer('RGB', (info['bmWidth'], info['bmHeight']), bits, 'raw', 'BGRX', 0, 1)
    win32gui.DeleteObject(bmp.GetHandle())
    save_dc.DeleteDC()
    mfc_dc.DeleteDC()
    win32gui.ReleaseDC(hwnd, hwnd_dc)
    return img, (left, top)


def capture_screen():
    """截取整个屏幕，返回 (PIL图像, (0,0))"""
    from PIL import ImageGrab
    img = ImageGrab.grab().convert('RGB')
    return img, (0, 0)


def ocr_find(image, keyword):
    """在图像中查找包含 keyword 的文字，返回 (中心x, 中心y, 命中文本)，找不到返回 None"""
    from rapidocr_onnxruntime import RapidOCR
    engine = RapidOCR()
    arr = np.array(image)
    arr = arr[:, :, ::-1].copy()  # RGB -> BGR
    result, _ = engine(arr)
    if not result:
        return None
    for item in result:
        box = item[0]
        text = str(item[1])
        if keyword in text:
            xs = [p[0] for p in box]
            ys = [p[1] for p in box]
            cx = int(sum(xs) / len(xs))
            cy = int(sum(ys) / len(ys))
            return cx, cy, text
    return None
