# -*- coding: utf-8 -*-
"""把本地图片真正发给豆包（视觉输入），可附带问题并取回答案。

原理：豆包聊天页有隐藏的 <input type=file multiple accept="...图片...">，
用 CDP 的 DOM.setFileInputFiles 直接塞文件，触发前端上传；再输入问题并发送。

用法：
  python -m doubao_bot.vision_upload --image D:/x.png --question "这张图里是什么"
  python -m doubao_bot.vision_upload --image a.png --image b.png --new --json
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .cdp import CDPError, open_chat
from .chat import (clear_editor, click_send, ensure_conversation, require_login,
                   start_new_chat, type_question, verify_sent, wait_answer)

JS_UPLOAD_STATE = r"""
(() => {
  let blobs = 0;
  document.querySelectorAll('img').forEach(i => {
    const s = i.currentSrc || i.src || '';
    if (s.startsWith('blob:')) blobs += 1;
  });
  const send = document.querySelector('[data-testid="chat_input_send_button"]');
  const editor = document.querySelector('div.ProseMirror[contenteditable="true"]');
  return JSON.stringify({blobs: blobs, sendDisabled: !!(send && send.disabled),
    editor: !!editor, editorText: editor ? (editor.innerText || '') : ''});
})()
"""


def upload_state(session) -> Dict[str, Any]:
    try:
        return json.loads(session.eval(JS_UPLOAD_STATE) or "{}")
    except Exception:
        return {}


def file_input_nodes(session) -> List[int]:
    session.call("DOM.enable")
    doc = session.call("DOM.getDocument", {"depth": 0})
    root = (doc.get("root") or {}).get("nodeId")
    if not root:
        raise CDPError("无法获取页面 DOM 根节点")
    res = session.call("DOM.querySelectorAll", {"nodeId": root,
                                                 "selector": "input[type=file]"})
    return list(res.get("nodeIds") or [])


def attach_images(session, paths: Sequence[str]) -> int:
    paths = [str(Path(p).resolve()) for p in paths]
    for p in paths:
        if not os.path.isfile(p):
            raise FileNotFoundError(p)
    nodes = file_input_nodes(session)
    if not nodes:
        raise CDPError("豆包页面没有找到 input[type=file] 上传入口")
    session.call("DOM.setFileInputFiles", {"files": paths, "nodeId": nodes[0]})
    return len(paths)


def wait_upload(session, expected: int = 1, timeout: float = 30.0) -> Dict[str, Any]:
    base = int(upload_state(session).get("blobs") or 0)
    deadline = time.monotonic() + float(timeout)
    last: Dict[str, Any] = {}
    while time.monotonic() < deadline:
        st = upload_state(session)
        last = st
        if int(st.get("blobs") or 0) >= base + int(expected) and not st.get("sendDisabled"):
            return st
        time.sleep(0.3)
    return last


_UI_LINES = {
    "对话", "项目", "图像生成", "帮我写作", "AI 表格", "PPT 生成", "视频生成",
    "更多技能", "新对话", "发送", "停止", "复制", "重新生成", "分享", "点赞", "点踩",
}


def _is_ts_line(s: str) -> bool:
    t = s.replace("今天", " ").replace("昨天", " ").strip()
    parts = t.split(":")
    if len(parts) != 2:
        return False
    return parts[0].strip().isdigit() and parts[1].strip().isdigit()


def clean_visual_answer(text: str) -> str:
    """去掉看图回答里夹带的时间戳和侧栏 UI 文案。"""
    out: List[str] = []
    for ln in str(text or "").splitlines():
        s = ln.strip()
        if not s or s in _UI_LINES or _is_ts_line(s):
            continue
        if all(ch in "。．.，,！!？?、 " for ch in s):
            continue
        out.append(s)
    return chr(10).join(out).strip()


def ask_image(paths: Sequence[str], prompt: str = "", endpoint: Optional[str] = None,
              timeout: float = 120.0, new_chat: bool = False,
              conversation_title: str = "", conversation_id: str = "",
              require_conversation: bool = False,
              wait_upload_timeout: float = 30.0,
              clear_first: bool = False):
    """上传图片（可多张），可选附带问题，等待并返回 (answer_result, upload_state)。"""
    if isinstance(paths, str):
        paths = [paths]
    paths = [p for p in (paths or []) if str(p).strip()]
    if not paths:
        raise ValueError("没有提供图片路径")
    endpoint = endpoint or os.environ.get("DOUBAO_CDP_ENDPOINT", "http://127.0.0.1:9222")
    if clear_first:
        with open_chat(endpoint, timeout=120.0) as s0:
            s0.call("Page.enable")
            s0.call("Page.reload", {"ignoreCache": False})
            time.sleep(6.0)
    with open_chat(endpoint, timeout=120.0) as session:
        require_login(session)
        if new_chat:
            start_new_chat(session)
        else:
            ensure_conversation(session, title=conversation_title,
                                conversation_id=conversation_id,
                                required=require_conversation)
        clear_editor(session)
        attach_images(session, paths)
        st = wait_upload(session, expected=len(paths), timeout=wait_upload_timeout)
        text = str(prompt or "").strip()
        if text:
            type_question(session, text)
            deadline = time.monotonic() + 10.0
            while time.monotonic() < deadline:
                if not upload_state(session).get("sendDisabled"):
                    break
                time.sleep(0.2)
        else:
            time.sleep(0.5)
        click_send(session)
        if text:
            verify_sent(session, text, timeout=20.0)
        result = wait_answer(session, question=text, timeout=float(timeout))
    result.answer_text = clean_visual_answer(result.answer_text)
    return result, st


def screenshot_to_file(workspace: Optional[str] = None, name: str = "") -> str:
    from PIL import ImageGrab
    base = Path(workspace or os.environ.get("DOUBAO_VISION_DIR") or ".").expanduser().resolve()
    base.mkdir(parents=True, exist_ok=True)
    fp = base / (name or ("vision_" + time.strftime("%Y%m%d_%H%M%S") + ".png"))
    try:
        img = ImageGrab.grab(all_screens=True)
    except Exception:
        img = ImageGrab.grab()
    img.convert("RGB").save(str(fp))
    return str(fp)


def see_and_ask(question: str, workspace: Optional[str] = None, **kwargs):
    """截当前屏幕 -> 直接发给豆包（视觉）-> 按问题回答。"""
    path = screenshot_to_file(workspace)
    result, st = ask_image([path], question, **kwargs)
    st = dict(st or {})
    st["path"] = path
    return result, st


def main(argv: Optional[List[str]] = None) -> int:
    import argparse
    p = argparse.ArgumentParser(description="把图片发给豆包并取回回答（视觉输入）")
    p.add_argument("--image", action="append", required=True,
                   help="图片路径，可重复传多张")
    p.add_argument("--question", "-q", default="请描述这张图片的主要内容。")
    p.add_argument("--endpoint", default=os.environ.get("DOUBAO_CDP_ENDPOINT",
                                                        "http://127.0.0.1:9222"))
    p.add_argument("--timeout", type=float, default=120.0)
    p.add_argument("--new", action="store_true", help="先新建对话")
    p.add_argument("--clear-first", action="store_true",
                   help="先重载页面清空未发送附件（会清掉当前编辑区）")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    try:
        result, st = ask_image(args.image, args.question, endpoint=args.endpoint,
                               timeout=args.timeout, new_chat=args.new,
                               clear_first=args.clear_first)
    except Exception as exc:
        print("失败: " + str(exc))
        return 1
    if args.json:
        print(json.dumps({"answer": result.answer_text,
                          "tokens": result.tokens, "letters": result.letters,
                          "upload": st, "elapsed": result.elapsed},
                         ensure_ascii=False, indent=2))
    else:
        print(result.answer_text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
