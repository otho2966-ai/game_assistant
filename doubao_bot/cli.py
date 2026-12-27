# -*- coding: utf-8 -*-
"""豆包后台问答命令行。

用法：
  python -m doubao_bot.cli status
  python -m doubao_bot.cli ask --question "1. ...\nA. ...\nB. ..."
  python -m doubao_bot.cli ask --question-file q.txt --json
  python -m doubao_bot.cli ask --question-file q.txt --quiet   # 只输出一行答案
  python -m doubao_bot.cli raw --question "你好"
  python -m doubao_bot.cli launch
  python -m doubao_bot.cli dedicated --title 答题专用 --new
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

if sys.stdout is not None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
if sys.stderr is not None:
    try:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from .cdp import CDPError, endpoint_alive, list_targets, open_chat, pick_chat_target
from .chat import (JS_STATE, ask, build_exam_prompt, conversation_id_from_url,
                   current_conversation_id, parse_answer, select_conversation)

DEFAULT_ENDPOINT = os.environ.get("DOUBAO_CDP_ENDPOINT", "http://127.0.0.1:9222")
DEFAULT_EXE = os.environ.get("DOUBAO_EXE", r"D:\programs\Doubao\app\Doubao.exe")
CONFIG_PATH = Path(__file__).resolve().parents[1] / "ai_chat_config.json"


def _read_question(args: argparse.Namespace) -> str:
    if args.question:
        return str(args.question)
    if args.question_file:
        return Path(args.question_file).read_text(encoding="utf-8-sig")
    if not sys.stdin.isatty():
        return sys.stdin.read()
    return ""


def _doubao_profile() -> Dict[str, Any]:
    """读取 ai_chat_config.json 的 doubao_cdp，让 CLI 默认也走专用话题。"""
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
        return (data.get("profiles") or {}).get("doubao_cdp") or {}
    except Exception:
        return {}


def cmd_status(args: argparse.Namespace) -> int:
    endpoint = args.endpoint
    print(f"CDP 端点: {endpoint}")
    if not endpoint_alive(endpoint):
        print("状态: 不可用（豆包没有带 --remote-debugging-port 启动）")
        print("解决: 运行 start_doubao_debug.bat（会先关闭豆包，再用调试端口启动）")
        return 2
    targets = list_targets(endpoint)
    print(f"状态: 可用，page target {len(targets)} 个")
    for t in targets:
        if t.get("type") == "page":
            print(f"  - {t.get('title','')!r} {t.get('url','')}")
    try:
        target = pick_chat_target(endpoint)
        with open_chat(endpoint) as session:
            st = session.eval(JS_STATE) or {}
            print(f"聊天页: {st.get('url')} title={st.get('title')!r}")
            print(f"输入框: {'有' if st.get('editor') else '无'} | "
                  f"发送按钮: {'有' if st.get('send') else '无'} | "
                  f"停止按钮: {'有' if st.get('stop') else '无'}")
            from .chat import login_state
            ls = login_state(session) or {}
            print("登录状态: " + ("未登录（请先在豆包窗口登录）" if ls.get("loggedOut")
                                  else "已登录/未发现登录提示"))
            try:
                prof = (json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
                        .get("profiles") or {}).get("doubao_cdp") or {}
                cur_id = conversation_id_from_url(st.get("url") or "")
                print(f"专用话题: title={prof.get('conversation_title')!r} "
                      f"id={prof.get('conversation_id')!r} "
                      f"new_chat={prof.get('new_chat')} "
                      f"require={prof.get('require_conversation')}")
                print(f"当前话题 ID: {cur_id or '(未知)'}"
                      + ("  <= 已经是专用话题" if cur_id and cur_id == str(prof.get("conversation_id")) else ""))
            except Exception:
                pass
    except Exception as exc:
        print(f"连接聊天页失败: {exc}")
        return 1
    return 0


def cmd_launch(args: argparse.Namespace) -> int:
    endpoint = args.endpoint
    if endpoint_alive(endpoint):
        print(f"豆包调试端口已可用: {endpoint}")
        return 0
    exe = Path(args.exe or DEFAULT_EXE)
    if not exe.exists():
        print(f"找不到豆包: {exe}；请用 --exe 指定 Doubao.exe")
        return 2
    port = endpoint.rstrip("/").rsplit(":", 1)[-1]
    print(f"启动豆包: {exe} --remote-debugging-port={port}")
    # 如果豆包已经在运行但没有调试端口，单实例机制会把新进程转交给旧进程。
    subprocess.Popen([str(exe), f"--remote-debugging-port={port}"],
                     cwd=str(exe.parent), close_fds=True)
    deadline = time.monotonic() + float(args.wait)
    while time.monotonic() < deadline:
        if endpoint_alive(endpoint, timeout=1.0):
            print("调试端口已就绪")
            return 0
        time.sleep(0.5)
    print("等待调试端口超时。若豆包本来就在运行，它不会接受新的调试参数；"
          "请先退出豆包，或运行 restart_doubao_debug.bat。")
    return 3


def cmd_ask(args: argparse.Namespace) -> int:
    def _err(msg: str) -> None:
        # --quiet 时把诊断写到 stderr，stdout 只留一行答案给“运行命令”取回
        print(msg, file=sys.stderr if args.quiet else sys.stdout)

    question = _read_question(args).strip()
    if not question:
        _err("错误：没有题目。用 --question / --question-file / stdin 传入。")
        return 2
    options = None
    if args.options:
        try:
            options = json.loads(args.options)
        except Exception as exc:
            _err(f"错误：--options 不是合法 JSON: {exc}")
            return 2
    allowed: Optional[List[str]] = None
    if args.allowed:
        allowed = [c.strip().upper() for c in str(args.allowed).split(",") if c.strip()]

    profile = _doubao_profile()
    if args.new_chat is None:
        new_chat = bool(profile.get("new_chat", False))
    else:
        new_chat = bool(args.new_chat)
    conversation_title = (args.conversation_title
                          or str(profile.get("conversation_title") or ""))
    conversation_id = (args.conversation_id
                       or str(profile.get("conversation_id") or ""))
    require_conversation = (bool(args.require_conversation)
                            or bool(profile.get("require_conversation", False)))

    try:
        result = ask(question, options=options, endpoint=args.endpoint,
                     timeout=float(args.timeout), new_chat=new_chat,
                     style=args.style, allowed=allowed,
                     conversation_title=conversation_title,
                     conversation_id=conversation_id,
                     require_conversation=require_conversation)
    except CDPError as exc:
        _err(f"豆包调用失败: {exc}")
        _err("提示: 先运行 python -m doubao_bot.cli status；"
             "如果端口没开，用 start_doubao_debug.bat 重启豆包。")
        return 1
    except Exception as exc:
        _err(f"豆包调用异常: {exc}")
        return 1

    if args.quiet:
        if result.letters:
            print("".join(result.letters))
            return 0
        if result.judgement:
            print(result.judgement[0])
            return 0
        return 1

    if args.json:
        print(json.dumps(result.as_dict(), ensure_ascii=False, indent=2))
    else:
        if result.letters:
            print("".join(result.letters))
        elif result.judgement:
            print(result.judgement[0])
        else:
            print("")
        if args.verbose:
            print("--- 豆包原文 ---")
            print(result.answer_text)
        if result.error:
            print(f"[警告] {result.error}", file=sys.stderr)
    return 0 if (result.letters or result.judgement) else 1


def cmd_raw(args: argparse.Namespace) -> int:
    question = _read_question(args).strip()
    if not question:
        print("错误：没有问题内容")
        return 2
    prompt = build_exam_prompt(question, style=args.style)
    profile = _doubao_profile()
    new_chat = args.new_chat if args.new_chat is not None else bool(profile.get("new_chat", False))
    conversation_title = (args.conversation_title
                          or str(profile.get("conversation_title") or ""))
    conversation_id = (args.conversation_id
                       or str(profile.get("conversation_id") or ""))
    require_conversation = (bool(args.require_conversation)
                            or bool(profile.get("require_conversation", False)))
    try:
        with open_chat(args.endpoint) as session:
            from .chat import (clear_editor, click_send, ensure_conversation,
                               require_login, start_new_chat, type_question,
                               verify_sent, wait_answer)
            require_login(session)
            if new_chat:
                start_new_chat(session)
            else:
                ensure_conversation(session, title=conversation_title,
                                    conversation_id=conversation_id,
                                    required=require_conversation)
            clear_editor(session)
            type_question(session, prompt)
            click_send(session)
            verify_sent(session, question)
            result = wait_answer(session, question=question, timeout=float(args.timeout))
    except Exception as exc:
        print(f"失败: {exc}")
        return 1
    print("--- 豆包原文 ---")
    print(result.answer_text)
    print("--- 解析 ---")
    print(json.dumps({"tokens": result.tokens, "letters": result.letters,
                      "judgement": result.judgement, "elapsed": result.elapsed},
                     ensure_ascii=False))
    return 0


def _sidebar_titles(session) -> List[str]:
    return session.eval(
        "Array.from(document.querySelectorAll('[data-testid=\"conversation-list-v2-item\"]'))"
        ".map(e => (e.innerText || '').trim()).filter(Boolean)"
    ) or []


def _write_dedicated_profile(title: str, conversation_id: str, endpoint: str) -> None:
    data: Dict[str, Any] = {}
    if CONFIG_PATH.exists():
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
        except Exception:
            data = {}
    profile = data.setdefault("profiles", {}).setdefault("doubao_cdp", {})
    profile.update({
        "kind": "doubao_cdp",
        "endpoint": endpoint,
        "new_chat": False,
        "conversation_title": title,
        "conversation_id": conversation_id,
        "require_conversation": True,
        "timeout": 120,
    })
    CONFIG_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def cmd_dedicated(args: argparse.Namespace) -> int:
    """创建（或复用）一个专用话题，并把标题/ID 写入 ai_chat_config.json。"""
    from .chat import (clear_editor, click_send, require_login, start_new_chat,
                       type_question, wait_answer)
    title = (args.title or "答题专用").strip() or "答题专用"
    try:
        with open_chat(args.endpoint) as session:
            require_login(session)
            if not args.new:
                sel = select_conversation(session, title=title,
                                          conversation_id=args.conversation_id or "")
                if sel.get("ok"):
                    cid = sel.get("id") or current_conversation_id(session)
                    print(f"已有专用话题: title={title!r} id={cid} how={sel.get('how')}")
                    _write_dedicated_profile(title, cid, args.endpoint)
                    print(f"已写入 {CONFIG_PATH} 的 profiles.doubao_cdp")
                    return 0
            start_new_chat(session)
            time.sleep(0.6)
            clear_editor(session)
            type_question(session, title)
            click_send(session)
            wait_answer(session, title, timeout=60)
            time.sleep(2.0)
            cid = current_conversation_id(session)
            titles = _sidebar_titles(session)
            actual = next((t for t in titles if title in t), titles[0] if titles else title)
            print(f"专用话题已创建: title={actual!r} id={cid}")
            print("最近话题:", titles[:8])
            _write_dedicated_profile(actual, cid, args.endpoint)
            print(f"已写入 {CONFIG_PATH} 的 profiles.doubao_cdp")
            return 0
    except Exception as exc:
        print(f"创建专用话题失败: {exc}")
        return 1


def cmd_topic(args: argparse.Namespace) -> int:
    """创建/复用 qa 或 code 专用话题，写入 doubao_bot/agent_config.json。"""
    from .agent_core import load_agent_config, save_agent_config
    from .chat import (clear_editor, click_send, require_login, start_new_chat,
                       type_question, wait_answer)
    key = str(args.key or "code").lower()
    title = (args.title or ("答题专用" if key == "qa" else "编程专用")).strip()
    cfg = load_agent_config()
    existing = cfg.get(key) or {}
    try:
        with open_chat(args.endpoint) as session:
            require_login(session)
            if not args.new:
                sel = select_conversation(session, title=title,
                                          conversation_id=str(existing.get("id") or ""))
                if sel.get("ok"):
                    cid = sel.get("id") or current_conversation_id(session)
                    cfg[key] = {"title": title, "id": cid}
                    save_agent_config(cfg)
                    print(f"已有 {key} 话题: title={title!r} id={cid}")
                    return 0
            start_new_chat(session)
            time.sleep(0.6)
            clear_editor(session)
            type_question(session, title)
            click_send(session)
            wait_answer(session, title, timeout=60)
            time.sleep(2.0)
            cid = current_conversation_id(session)
            titles = _sidebar_titles(session)
            actual = next((t for t in titles if title in t), titles[0] if titles else title)
            cfg[key] = {"title": actual, "id": cid}
            save_agent_config(cfg)
            print(f"{key} 话题已创建: title={actual!r} id={cid}")
            print(f"已写入 {Path('doubao_bot/agent_config.json').resolve()}")
            return 0
    except Exception as exc:
        print(f"创建 {key} 话题失败: {exc}")
        return 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="豆包桌面版后台文字问答（CDP）")
    p.add_argument("--endpoint", default=DEFAULT_ENDPOINT, help="CDP 端点")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("status", help="检查豆包调试端口和聊天页")
    s.set_defaults(func=cmd_status)

    s = sub.add_parser("launch", help="启动豆包并打开调试端口")
    s.add_argument("--exe", default=DEFAULT_EXE)
    s.add_argument("--wait", type=float, default=15.0)
    s.set_defaults(func=cmd_launch)

    s = sub.add_parser("ask", help="发送题目并只输出答案字母")
    s.add_argument("--question", default="")
    s.add_argument("--question-file", default="")
    s.add_argument("--options", default="", help='JSON，例如 {"A":"...","B":"..."}')
    s.add_argument("--allowed", default="", help="允许的字母，如 A,B,C,D")
    s.add_argument("--timeout", type=float, default=120.0)
    g = s.add_mutually_exclusive_group()
    g.add_argument("--new-chat", dest="new_chat", action="store_true", default=None,
                   help="强制新建对话（默认按 ai_chat_config.json 的 new_chat）")
    g.add_argument("--no-new-chat", dest="new_chat", action="store_false",
                   help="沿用专用话题/当前对话")
    s.add_argument("--conversation-title", default="", help="专用话题标题")
    s.add_argument("--conversation-id", default="", help="专用话题 ID")
    s.add_argument("--require-conversation", action="store_true",
                   help="找不到专用话题就报错，不落到其它对话")
    s.add_argument("--style", choices=["exam", "plain"], default="exam")
    s.add_argument("--json", action="store_true")
    s.add_argument("--verbose", "-v", action="store_true")
    s.add_argument("--quiet", "-q", action="store_true",
                   help="只输出答案一行（给运行命令取回）")
    s.set_defaults(func=cmd_ask)

    s = sub.add_parser("raw", help="发送问题并打印豆包原文（调试）")
    s.add_argument("--question", default="")
    s.add_argument("--question-file", default="")
    s.add_argument("--timeout", type=float, default=120.0)
    g = s.add_mutually_exclusive_group()
    g.add_argument("--new-chat", dest="new_chat", action="store_true", default=None)
    g.add_argument("--no-new-chat", dest="new_chat", action="store_false")
    s.add_argument("--conversation-title", default="")
    s.add_argument("--conversation-id", default="")
    s.add_argument("--require-conversation", action="store_true")
    s.add_argument("--style", choices=["exam", "plain"], default="exam")
    s.set_defaults(func=cmd_raw)

    s = sub.add_parser("dedicated", help="创建/复用专用话题并写入 ai_chat_config.json")
    s.add_argument("--title", default="答题专用")
    s.add_argument("--conversation-id", default="")
    s.add_argument("--new", action="store_true", help="强制新建一个专用话题")
    s.set_defaults(func=cmd_dedicated)

    s = sub.add_parser("topic", help="创建/复用 qa/code 话题并写入 agent_config.json")
    s.add_argument("--key", choices=["qa", "code"], default="code")
    s.add_argument("--title", default="")
    s.add_argument("--new", action="store_true")
    s.set_defaults(func=cmd_topic)
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
