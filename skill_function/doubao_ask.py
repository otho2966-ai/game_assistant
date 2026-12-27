# -*- coding: utf-8 -*-
"""豆包问答（后台、纯文字）：把题目发给豆包桌面版，返回答案字母。

参数：
  1 question   题目文本；也接受 JSON（question_ocr 的输出）或 @文件路径
  2 timeout    等待回答秒数（默认 120）
  3 output_mode  letters | tokens | text | json（默认 letters）
  4 new_chat    yes | no（默认 yes：每题开新对话，避免上下文干扰）
  5 endpoint    CDP 端点（默认 http://127.0.0.1:9222）
  6 style       exam | plain（默认 exam）

返回：
  letters -> A / AC
  tokens  -> A,AC / 对
  text    -> 豆包回答原文
  json    -> {"letters":[...],"answer_text":"...","elapsed":1.2,...}

前置条件：豆包桌面版必须用调试端口启动（运行 start_doubao_debug.bat）。
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

_GA_ROOT = Path(__file__).resolve().parent.parent
if str(_GA_ROOT) not in sys.path:
    sys.path.insert(0, str(_GA_ROOT))

try:
    if sys.stdout is not None:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if sys.stderr is not None:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from answer_bot.ai_client import load_ai_config
from doubao_bot.chat import ask, build_exam_prompt


def _arg(argv, i, default=""):
    return str(argv[i]) if len(argv) > i and argv[i] is not None else default


_OPT_RE = re.compile(r"^\s*([A-E])\s*[.．、:：]\s*(.+?)\s*$")


def _parse_options(text: str):
    """从“A. xxx / B. xxx”多行文本里提取选项；提取不到返回 None。"""
    options = {}
    for line in str(text or "").splitlines():
        m = _OPT_RE.match(line)
        if m:
            options[m.group(1).upper()] = m.group(2)
    return options or None


def _load_question(raw: str):
    """返回 (题目文本, 选项字典或 None, 允许字母列表或 None)。"""
    raw = str(raw or "").strip()
    if raw.startswith("@"):
        text = Path(raw[1:]).expanduser().read_text(encoding="utf-8-sig")
        opts = _parse_options(text)
        return text, opts, (list(opts) if opts else None)
    if raw.startswith("{"):
        try:
            obj = json.loads(raw)
            if isinstance(obj, dict):
                text = obj.get("prompt") or obj.get("text") or obj.get("question") or ""
                options = obj.get("options") if isinstance(obj.get("options"), dict) else None
                letters = obj.get("letters") if isinstance(obj.get("letters"), list) else None
                if options is None:
                    options = _parse_options(text)
                if letters is None and options:
                    letters = list(options)
                return str(text), options, letters
        except Exception:
            pass
    opts = _parse_options(raw)
    return raw, opts, (list(opts) if opts else None)


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    question_raw = _arg(argv, 0).strip()
    timeout_raw = _arg(argv, 1, "120").strip() or "120"
    output_mode = (_arg(argv, 2, "letters").strip() or "letters").lower()
    new_chat_raw = (_arg(argv, 3, "no").strip() or "no").lower()
    endpoint = (_arg(argv, 4, "http://127.0.0.1:9222").strip()
                or "http://127.0.0.1:9222")
    style = (_arg(argv, 5, "exam").strip() or "exam").lower()

    # GUI 占位符原样传进来时视为空
    if question_raw in ("question", "题目", "内容", "prompt"):
        question_raw = ""
    if output_mode in ("output_mode", "输出模式"):
        output_mode = "letters"
    if endpoint in ("endpoint", "端点"):
        endpoint = "http://127.0.0.1:9222"
    if style not in ("exam", "plain"):
        style = "exam"

    if not question_raw:
        print("错误：参数1“题目”为空")
        print("RETURN:")
        return 1

    question, options, allowed = _load_question(question_raw)
    if not question.strip():
        print("错误：题目内容为空")
        print("RETURN:")
        return 1

    try:
        timeout = float(timeout_raw)
    except Exception:
        timeout = 120.0
    new_chat = new_chat_raw not in ("no", "n", "false", "0", "off")

    # 专用话题：new_chat=no 时优先切到 ai_chat_config.json 里配置的话题
    profile = {}
    try:
        profile = (load_ai_config().get("profiles") or {}).get("doubao_cdp") or {}
    except Exception:
        profile = {}
    conversation_title = (os.environ.get("DOUBAO_CONVERSATION_TITLE")
                          or str(profile.get("conversation_title") or ""))
    conversation_id = (os.environ.get("DOUBAO_CONVERSATION_ID")
                       or str(profile.get("conversation_id") or ""))
    require_conversation = (bool(profile.get("require_conversation", False))
                            or os.environ.get("DOUBAO_REQUIRE_CONVERSATION") == "1")

    prompt = build_exam_prompt(question, options=options, style=style)
    print("=" * 60)
    print("豆包后台问答（CDP，纯文字）")
    print(f"端点: {endpoint} | 超时: {timeout:.0f}s | 新对话: {new_chat} | 风格: {style}")
    if not new_chat:
        print(f"专用话题: title={conversation_title!r} id={conversation_id!r} "
              f"required={require_conversation}")
    print(f"题目长度: {len(question)} chars | 选项: {sorted(options) if options else '从文本解析'}")
    print("--- 发给豆包 ---")
    print(prompt[:2000])

    try:
        result = ask(question, options=options, endpoint=endpoint, timeout=timeout,
                     new_chat=new_chat, style=style, allowed=allowed,
                     conversation_title=conversation_title,
                     conversation_id=conversation_id,
                     require_conversation=require_conversation)
    except Exception as exc:
        print(f"豆包调用失败: {exc}")
        print("提示: 运行 python -m doubao_bot.cli status；"
              "端口没开就双击 start_doubao_debug.bat 重启豆包。")
        print("RETURN:")
        return 1

    print("--- 豆包回答（截断） ---")
    print(result.answer_text[:2500])
    print(f"--- 解析: letters={result.letters} judgement={result.judgement} "
          f"elapsed={result.elapsed:.2f}s stop_seen={result.stop_seen} ---")

    if result.error:
        print(f"[警告] {result.error}")

    if output_mode == "json":
        print("RETURN:" + json.dumps(result.as_dict(), ensure_ascii=False, separators=(",", ":")))
    elif output_mode == "text":
        print("RETURN:" + result.answer_text)
    elif output_mode == "tokens":
        print("RETURN:" + ",".join(result.tokens))
    else:
        answer = "".join(result.letters) or (result.judgement[0] if result.judgement else "")
        if not answer:
            print("豆包没有给出可解析的答案")
            print("RETURN:")
            return 1
        print("RETURN:" + answer)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
