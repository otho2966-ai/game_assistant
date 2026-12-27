# -*- coding: utf-8 -*-
"""
识字功能 - 识别图片中的文字
"""

import sys
import os

def ocr(image_path):
    """
    识别图片中的文字

    Args:
        image_path (str): 图片路径

    Returns:
        str: 识别的文字，失败返回None
    """
    if not os.path.exists(image_path):
        print(f"错误：图片不存在: {image_path}")
        return None

    # 引擎1：RapidOCR（轻量，基于 onnxruntime，中英文均可）
    try:
        from rapidocr_onnxruntime import RapidOCR
        engine = RapidOCR()
        result, _ = engine(image_path)
        lines = [str(item[1]) for item in (result or []) if len(item) > 1 and item[1]]
        if lines:
            text = "\n".join(lines)
            print(f"识字结果(RapidOCR):\n{text}")
            print(f"RETURN:{text}")
            return text
    except Exception:
        pass

    # 引擎2：PaddleOCR（需要额外安装 paddlepaddle）
    try:
        from paddleocr import PaddleOCR
        engine = PaddleOCR(use_angle_cls=True, lang="ch", show_log=False)
        result = engine.ocr(image_path, cls=True)
        lines = []
        for block in (result or []):
            for line in (block or []):
                if line and len(line) > 1 and line[1]:
                    lines.append(str(line[1][0]))
        if lines:
            text = "\n".join(lines)
            print(f"识字结果(PaddleOCR):\n{text}")
            print(f"RETURN:{text}")
            return text
    except Exception:
        pass

    # 引擎3：Tesseract（需要系统安装 tesseract 可执行文件）
    try:
        import pytesseract
        from PIL import Image
        text = pytesseract.image_to_string(Image.open(image_path), lang="chi_sim+eng").strip()
        if text:
            print(f"识字结果(Tesseract):\n{text}")
            print(f"RETURN:{text}")
            return text
    except Exception:
        pass

    print("识字失败: 未检测到可用的 OCR 引擎（可安装 rapidocr-onnxruntime / paddlepaddle，或系统级 tesseract）")
    return None

if __name__ == "__main__":
    # 命令行调用示例
    if len(sys.argv) < 2:
        print("用法: python ocr.py <image_path>")
        print("示例: python ocr.py D:\\screenshot.png")
        print("注意: 需要先安装OCR库，如: pip install paddleocr")
        sys.exit(1)
    
    image_path = sys.argv[1]
    ocr(image_path)