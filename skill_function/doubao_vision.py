# -*- coding: utf-8 -*-
"""豆包看图 - 把图片真正发给豆包（视觉输入）并提问。

参数：
  1 image_path   图片路径（必填）
  2 question     问题（默认“请描述这张图片的主要内容。”）
  3 new_chat     yes | no（是否先新建对话，默认 no）
  4 timeout      等待回答秒数（默认 120）
  5 clear_first  yes | no（先重载页面清空未发送附件，默认 no）
返回：豆包的回答
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from doubao_bot.vision_upload import ask_image


def main(argv):
    img = argv[0] if argv else ""
    question = argv[1] if len(argv) > 1 and argv[1] else "请描述这张图片的主要内容。"
    new_chat = len(argv) > 2 and str(argv[2]).lower() in ("yes", "1", "true")
    timeout = float(argv[3]) if len(argv) > 3 and argv[3] else 120.0
    clear_first = len(argv) > 4 and str(argv[4]).lower() in ("yes", "1", "true")
    if not img.strip():
        print("错误：参数1 图片路径为空")
        print("RETURN:")
        return 1
    if not Path(img).is_file():
        print("错误：图片不存在: " + img)
        print("RETURN:")
        return 1
    try:
        result, st = ask_image([img], question, timeout=timeout,
                               new_chat=new_chat, clear_first=clear_first)
    except Exception as exc:
        print("失败: " + str(exc))
        print("RETURN:")
        return 1
    print(result.answer_text)
    print("RETURN:" + result.answer_text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
