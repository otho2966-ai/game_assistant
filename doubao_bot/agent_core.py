# -*- coding: utf-8 -*-
"""豆包 Agent 核心：对话路由、提示词渲染、JSON 决策解析、工具执行。

设计目标：
  - 豆包只当“脑子”，不能直接读写文件/跑命令；
  - 外层 Python 当“手和眼睛”，执行工具并把结果回喂给豆包；
  - 支持两个专用话题：qa（答题/问答）和 code（编程/本地操作）；
  - 支持把豆包混合回答拆成 (text, code, tool) 元组，方便分类。

这个模块被两个入口复用：
  - doubao_bot/agent.py   独立 Python Agent（不依赖 DSH）
  - doubao_bot/proxy.py   OpenAI 兼容代理（给 DSH / Claude Code 当模型后端）
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from .chat import (clean_answer_text, clear_editor, click_send, ensure_conversation,
                   open_chat, require_login, type_question, verify_sent, wait_answer)
from . import pcsense
from . import tools_registry

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
AGENT_CONFIG_PATH = HERE / "agent_config.json"
AI_CONFIG_PATH = ROOT / "ai_chat_config.json"
LOG_DIR = HERE / "logs"
TUPLE_LOG = LOG_DIR / "agent_tuples.jsonl"

DEFAULT_ENDPOINT = os.environ.get("DOUBAO_CDP_ENDPOINT", "http://127.0.0.1:9222")
DEFAULT_WORKSPACE = str(ROOT / "workspace")
DEFAULT_TIMEOUT = 180.0
DEFAULT_MAX_STEPS = 15
DEFAULT_MAX_OUTPUT = 20000


# ---------------------------------------------------------------------------
# 配置
# ---------------------------------------------------------------------------

def _load_json(path: Path) -> Dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _qa_from_ai_config() -> Dict[str, str]:
    data = _load_json(AI_CONFIG_PATH)
    prof = (data.get("profiles") or {}).get("doubao_cdp") or {}
    return {
        "title": str(prof.get("conversation_title") or "答题专用"),
        "id": str(prof.get("conversation_id") or ""),
    }


def default_agent_config() -> Dict[str, Any]:
    qa = _qa_from_ai_config()
    return {
        "endpoint": DEFAULT_ENDPOINT,
        "workspace": DEFAULT_WORKSPACE,
        "timeout": DEFAULT_TIMEOUT,
        "max_steps": DEFAULT_MAX_STEPS,
        "max_output_chars": DEFAULT_MAX_OUTPUT,
        "require_conversation": False,
        "qa": qa,
        "code": {"title": "编程专用", "id": ""},
    }


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_agent_config(path: Optional[str] = None) -> Dict[str, Any]:
    p = Path(path or os.environ.get("DOUBAO_AGENT_CONFIG") or AGENT_CONFIG_PATH)
    cfg = _deep_merge(default_agent_config(), _load_json(p) if p.exists() else {})
    # qa 没配置时回落到 ai_chat_config.json
    if not (cfg.get("qa") or {}).get("id"):
        cfg["qa"] = _deep_merge(cfg.get("qa") or {}, _qa_from_ai_config())
    return cfg


def save_agent_config(cfg: Dict[str, Any], path: Optional[str] = None) -> Path:
    p = Path(path or AGENT_CONFIG_PATH)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


# ---------------------------------------------------------------------------
# 路由：答题 vs 编程
# ---------------------------------------------------------------------------

_CODE_WORDS = (
    "代码", "编程", "脚本", "文件", "目录", "文件夹", "命令", "终端", "shell",
    "bash", "powershell", "python", "javascript", "typescript", "rust", "node",
    "git", "npm", "pnpm", "pip", "编译", "运行", "调试", "报错", "bug",
    "实现", "重构", "修改", "创建", "删除", "读取", "写入", "路径",
    "工具", "统计", "行数", "执行", "查找", "搜索", "日志", "进程",
)


def content_text(content: Any) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for p in content:
            if isinstance(p, str):
                parts.append(p)
            elif isinstance(p, dict):
                if p.get("type") in ("text", "input_text"):
                    parts.append(str(p.get("text") or ""))
        return "\n".join(x for x in parts if x)
    return str(content)


def resolve_route(messages: Sequence[Dict[str, Any]],
                  tools: Optional[Sequence[Any]] = None,
                  forced: str = "") -> str:
    forced = str(forced or "").strip().lower()
    if forced in ("qa", "code"):
        return forced
    if tools:
        return "code"
    last_user = ""
    for m in reversed(list(messages or [])):
        if str(m.get("role") or "") == "user":
            last_user = content_text(m.get("content"))
            break
    low = last_user.lower()
    if any(w.lower() in low for w in _CODE_WORDS):
        return "code"
    return "qa"


# ---------------------------------------------------------------------------
# 渲染给豆包的提示词
# ---------------------------------------------------------------------------

def _tool_schema_lines(tools: Optional[Sequence[Any]]) -> str:
    lines: List[str] = []
    for t in tools or []:
        fn = t.get("function") if isinstance(t, dict) and "function" in t else t
        if not isinstance(fn, dict):
            continue
        name = str(fn.get("name") or "").strip()
        if not name:
            continue
        desc = str(fn.get("description") or "").strip()
        params = fn.get("parameters") or {}
        lines.append(
            f"- {name}: {desc}\n  parameters: "
            + json.dumps(params, ensure_ascii=False, separators=(",", ":"))
        )
    return "\n".join(lines)


def _truncate(text: str, limit: int) -> str:
    text = str(text or "")
    if limit and len(text) > limit:
        return text[:limit] + f"\n...（已截断，共 {len(text)} 字符）"
    return text


def render_agent_prompt(messages: Sequence[Dict[str, Any]],
                        tools: Optional[Sequence[Any]] = None,
                        mode: str = "agent",
                        route: str = "code",
                        max_chars: int = 80000) -> str:
    """把 OpenAI/DSH 的消息和工具定义压成一段给豆包的文字提示。"""
    tool_text = _tool_schema_lines(tools)
    protocol = (
        "你是运行在本地 Agent Harness 中的模型。你不能直接执行 shell、读写文件或看屏幕，"
        "只能输出一个 JSON 决策，由外层 Python 执行工具并把结果回喂给你。\n\n"
        "### 输出协议\n"
        "只输出一个 JSON 对象（不要 markdown 代码围栏，不要解释）：\n"
        '{"type":"tool_call","name":"工具名","arguments":{...}}\n'
        "需要一次调用多个工具时，输出 JSON 数组：\n"
        '[{"type":"tool_call","name":"bash","arguments":{"command":"..."}}, ...]\n'
        "任务完成时输出：\n"
        '{"type":"final","content":"给用户的最终回答"}\n\n'
        "规则：\n"
        "- 忽略本对话之前的聊天记录，只依据下面的 system/messages/tools 工作。\n"
        "- 需要本地信息或本地操作时，必须先调用工具，不要假装已经执行。\n"
        "- 需要精确统计（行数、文件数、搜索结果）时，优先用 count_lines/bash 工具，不要凭记忆数。\n"
        "- tool_call 必须是最外层 JSON，不要把它塞进 final.content 字符串里。\n"
        "- 工具结果会以“工具结果”消息回给你；根据结果继续下一步。\n"
        "- 不要输出工具调用之外的文字；解释放到 final 的 content 里。\n"
        "- Windows 环境，shell 是 cmd.exe；路径用 D:/... 或 D:\\\\...。\n"
    )
    protocol += (
        "- 你可以调用 run_skill 使用本机脚本按钮来操作电脑：鼠标(click/move_mouse/drag_mouse/scroll)、"
        "键盘(keypress/input_text/paste_text/hotkey)、截图(screenshot)、找图(find_image)、"
        "OCR(ocr/question_ocr)、窗口(find_window/activate_window)、打开网址(open_url) 等；"
        "先调用 list_skills 可查看全部按钮和参数顺序。" + chr(10)
        + "- 感知硬件/软件/进程用 system_info / list_processes；上网用 web_search / web_fetch；"
        "执行 PowerShell 用 powershell。精确的文件/命令操作用 bash。" + chr(10)
    )
    if mode == "proxy":
        protocol += "- 你正在替代一个支持 function calling 的模型，务必严格按上述 JSON 输出。\n"

    parts = [protocol]
    if tool_text:
        parts.append("### 可用工具\n" + tool_text)
    else:
        parts.append("### 可用工具\n（无；本轮不需要本地工具）")

    used = sum(len(x) for x in parts)
    rendered: List[str] = []
    for m in messages or []:
        role = str(m.get("role") or "user")
        text = content_text(m.get("content"))
        extra = ""
        if role == "assistant" and m.get("tool_calls"):
            extra = "\n工具调用: " + json.dumps(m.get("tool_calls"), ensure_ascii=False)
        per_limit = 20000 if role == "system" else 12000
        block = f"### {role}\n{_truncate(text, per_limit)}{extra}"
        if used + len(block) > max_chars:
            rendered.append("### ...\n（更早的历史已省略）")
            break
        rendered.append(block)
        used += len(block)
    parts.extend(rendered)
    parts.append(
        "### 当前决策\n"
        "请只输出 JSON。优先调用工具获取真实信息；信息足够时输出 final。"
    )
    out = "\n\n".join(parts)
    if len(out) > max_chars:
        out = out[: max_chars // 2] + "\n\n...（中间已截断）...\n\n" + out[-max_chars // 2:]
    return out


# ---------------------------------------------------------------------------
# 解析豆包输出
# ---------------------------------------------------------------------------

def _json_candidates(text: str) -> List[Any]:
    """从混合文本中提取所有可解析的 JSON 对象/数组。"""
    text = str(text or "")
    out: List[Any] = []
    i = 0
    n = len(text)
    while i < n:
        if text[i] not in "[{":
            i += 1
            continue
        start = i
        stack: List[str] = []
        in_str = False
        esc = False
        j = i
        while j < n:
            ch = text[j]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch in "[{":
                    stack.append(ch)
                elif ch in "]}":
                    if stack:
                        stack.pop()
                    if not stack:
                        cand = text[start:j + 1]
                        try:
                            out.append(json.loads(cand))
                        except Exception:
                            pass
                        i = j
                        break
            j += 1
        i += 1
    return out


def _normalize_tool_call(obj: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    name = obj.get("name") or obj.get("tool") or obj.get("tool_name")
    if not name and isinstance(obj.get("function"), dict):
        name = obj["function"].get("name")
    if not name:
        return None
    args = obj.get("arguments")
    if args is None:
        args = obj.get("args")
    if args is None and isinstance(obj.get("function"), dict):
        args = obj["function"].get("arguments")
    if args is None:
        args = {}
    return {"name": str(name), "arguments": args}


def _final_from(cand: Dict[str, Any], depth: int) -> Dict[str, Any]:
    content = str(cand.get("content") or cand.get("text") or "")
    # 豆包有时会把 tool_call 包进 final.content 字符串里，这里拆一层。
    if depth < 2 and content.lstrip().startswith(("{", "[")):
        nested = parse_envelope(content, depth=depth + 1)
        if nested.get("type") in ("tool_call", "tool_calls"):
            return nested
        if nested.get("type") == "final" and nested.get("raw") is not None:
            return nested
    return {"type": "final", "content": content, "raw": cand}


def parse_envelope(text: str, depth: int = 0) -> Dict[str, Any]:
    """把豆包回答解析成 {type: tool_call/tool_calls/final, ...}。"""
    candidates = _json_candidates(text)
    for cand in reversed(candidates):
        if isinstance(cand, dict):
            typ = str(cand.get("type") or "").lower()
            if typ in ("tool_call", "tool", "call"):
                tc = _normalize_tool_call(cand)
                if tc:
                    return {"type": "tool_call", "calls": [tc], "raw": cand}
            if typ in ("tool_calls", "calls") and isinstance(cand.get("calls"), list):
                calls = [x for x in (_normalize_tool_call(c) for c in cand["calls"] if isinstance(c, dict)) if x]
                if calls:
                    return {"type": "tool_calls", "calls": calls, "raw": cand}
            tc = _normalize_tool_call(cand)
            if tc and (cand.get("arguments") is not None or cand.get("args") is not None):
                return {"type": "tool_call", "calls": [tc], "raw": cand}
            if typ in ("final", "answer", "text", "result"):
                return _final_from(cand, depth)
            if "content" in cand and not tc:
                return _final_from(cand, depth)
        if isinstance(cand, list):
            calls = [x for x in (_normalize_tool_call(c) for c in cand if isinstance(c, dict)) if x]
            if calls:
                return {"type": "tool_calls", "calls": calls, "raw": cand}
    # 没有任何 JSON：当作普通最终回答
    return {"type": "final", "content": clean_answer_text(text), "raw": None}


_CODE_FENCE = re.compile(r"```([A-Za-z0-9_+#.-]*)\s*\n(.*?)```", re.S)


def classify_output(text: str) -> List[Dict[str, Any]]:
    """把混合回答拆成 text/code 片段，返回可 JSON 化的元组列表。"""
    text = str(text or "").strip()
    if not text:
        return []
    parts: List[Dict[str, Any]] = []
    pos = 0
    for m in _CODE_FENCE.finditer(text):
        before = text[pos:m.start()].strip()
        if before:
            parts.append({"kind": "text", "text": before})
        parts.append({"kind": "code", "language": m.group(1) or "", "code": m.group(2).strip()})
        pos = m.end()
    tail = text[pos:].strip()
    if tail:
        parts.append({"kind": "text", "text": tail})
    return parts


def log_event(record: Dict[str, Any]) -> None:
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        with open(TUPLE_LOG, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception:
        pass


# ---------------------------------------------------------------------------
# 发送给豆包
# ---------------------------------------------------------------------------

def send_prompt(prompt: str, route: str = "code", timeout: Optional[float] = None,
                endpoint: Optional[str] = None) -> str:
    """切到对应专用话题，把原始提示词发给豆包，返回原始回答文本。"""
    cfg = load_agent_config()
    endpoint = str(endpoint or cfg.get("endpoint") or DEFAULT_ENDPOINT)
    conv = cfg.get(route) or cfg.get("code") or {}
    timeout = float(timeout or cfg.get("timeout") or DEFAULT_TIMEOUT)
    with open_chat(endpoint, timeout=120.0) as session:
        require_login(session)
        ensure_conversation(session,
                            title=str(conv.get("title") or ""),
                            conversation_id=str(conv.get("id") or ""),
                            required=bool(cfg.get("require_conversation", False)))
        clear_editor(session)
        type_question(session, prompt)
        click_send(session)
        verify_sent(session, prompt, timeout=20.0)
        result = wait_answer(session, question=prompt, timeout=timeout)
    return str(result.answer_text or "").strip()


# ---------------------------------------------------------------------------
# 工具执行（独立 Agent 用）
# ---------------------------------------------------------------------------

BASH_BLOCK = (
    "rm -rf", "rm -fr", "del /s", "rd /s", "format ", "shutdown",
    "reg delete", "remove-item -recurse", "diskpart", "cipher /w",
)


def _safe_path(workspace: str, value: str) -> Path:
    root = Path(workspace).resolve()
    p = Path(str(value or ".")).expanduser()
    path = (root / p).resolve() if not p.is_absolute() else p.resolve()
    if path != root and root not in path.parents:
        raise ValueError(f"路径越界（只允许 {root}）：{path}")
    return path


def run_tool(name: str, args: Dict[str, Any], workspace: str,
             readonly: bool = False) -> str:
    """执行一个工具，返回给豆包看的 JSON 字符串。"""
    if not isinstance(args, dict):
        try:
            args = json.loads(str(args))
        except Exception:
            args = {}
    name = str(name or "").strip()
    try:
        if name == "bash":
            command = str(args.get("command") or "").strip()
            if not command:
                return json.dumps({"error": "command 为空"}, ensure_ascii=False)
            low = command.lower()
            for bad in BASH_BLOCK:
                if bad in low:
                    return json.dumps({"error": f"命令被安全策略拒绝：{bad}"}, ensure_ascii=False)
            cwd = _safe_path(workspace, str(args.get("cwd") or "."))
            if not cwd.is_dir():
                return json.dumps({"error": f"cwd 不是目录：{cwd}"}, ensure_ascii=False)
            timeout = int(args.get("timeout") or 120)
            p = subprocess.run(command, shell=True, cwd=str(cwd),
                               capture_output=True, text=True, encoding="utf-8",
                               errors="ignore", timeout=timeout)
            out = {
                "returncode": p.returncode,
                "stdout": _truncate(p.stdout or "", 20000),
                "stderr": _truncate(p.stderr or "", 8000),
                "cwd": str(cwd),
            }
            return json.dumps(out, ensure_ascii=False)
        if name == "read_file":
            path = _safe_path(workspace, str(args.get("path") or ""))
            limit = int(args.get("limit") or 40000)
            text = path.read_text(encoding="utf-8", errors="replace")
            return json.dumps({"path": str(path), "content": _truncate(text, limit)}, ensure_ascii=False)
        if name == "count_lines":
            path = _safe_path(workspace, str(args.get("path") or ""))
            text = path.read_text(encoding="utf-8", errors="replace")
            return json.dumps({"path": str(path), "lines": len(text.splitlines())}, ensure_ascii=False)
        if name == "write_file":
            if readonly:
                return json.dumps({"error": "只读模式，拒绝写入"}, ensure_ascii=False)
            path = _safe_path(workspace, str(args.get("path") or ""))
            content = str(args.get("content") or "")
            mode = "a" if str(args.get("mode") or "w").lower() in ("a", "append", "追加") else "w"
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, mode, encoding="utf-8") as fh:
                fh.write(content)
            return json.dumps({"path": str(path), "bytes": len(content.encode("utf-8")), "mode": mode}, ensure_ascii=False)
        if name == "list_dir":
            path = _safe_path(workspace, str(args.get("path") or "."))
            rows = []
            for child in sorted(path.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
                try:
                    rows.append({"name": child.name, "dir": child.is_dir(), "size": child.stat().st_size})
                except Exception:
                    rows.append({"name": child.name, "dir": child.is_dir(), "size": None})
            return json.dumps({"path": str(path), "entries": rows[:500]}, ensure_ascii=False)
        if name in ("see_screen", "screenshot_ocr"):
            from .vision import see_screen
            return json.dumps(see_screen(workspace), ensure_ascii=False)
        if name == "powershell":
            res = pcsense.run_powershell(str(args.get("command") or ""),
                                         int(args.get("timeout") or 120))
            return json.dumps(res, ensure_ascii=False)
        if name in ("web_search", "search_web"):
            res = pcsense.web_search(str(args.get("query") or ""),
                                     int(args.get("max_chars") or 8000))
            return json.dumps(res, ensure_ascii=False)
        if name in ("web_fetch", "fetch_url"):
            res = pcsense.web_fetch(str(args.get("url") or ""),
                                    int(args.get("max_chars") or 20000))
            return json.dumps(res, ensure_ascii=False)
        if name in ("system_info", "hardware_info"):
            return json.dumps(pcsense.system_info(), ensure_ascii=False)
        if name in ("list_processes", "ps"):
            return json.dumps(pcsense.list_processes(int(args.get("top") or 40)),
                              ensure_ascii=False)
        if name in ("list_skills", "list_buttons"):
            return json.dumps({"skills": tools_registry.catalog_text()}, ensure_ascii=False)
        if name in ("run_skill", "use_skill", "button"):
            res = tools_registry.run_button(str(args.get("name") or ""),
                                            args.get("args") or [],
                                            readonly=readonly)
            return json.dumps(res, ensure_ascii=False)
        if name in ("ask_image", "vision_ask"):
            from .vision_upload import ask_image
            cfg2 = load_agent_config()
            imgs = args.get("images")
            if not imgs:
                imgs = [args.get("image") or args.get("path") or ""]
            imgs = [str(x) for x in imgs if str(x or "").strip()]
            if not imgs:
                return json.dumps({"error": "缺少 image 路径"}, ensure_ascii=False)
            result, st = ask_image(imgs, str(args.get("question") or "请描述这张图片。"),
                                   timeout=cfg2.get("timeout"),
                                   new_chat=bool(args.get("new_chat", False)))
            return json.dumps({"answer": result.answer_text, "upload": st},
                              ensure_ascii=False)
        if name in ("see_and_ask", "look"):
            from .vision_upload import see_and_ask
            cfg2 = load_agent_config()
            result, st = see_and_ask(str(args.get("question") or "屏幕上显示什么？"),
                                     workspace=workspace,
                                     timeout=cfg2.get("timeout"),
                                     new_chat=bool(args.get("new_chat", False)))
            return json.dumps({"answer": result.answer_text, "path": st.get("path"),
                               "upload": st}, ensure_ascii=False)
        return json.dumps({"error": f"未知工具：{name}"}, ensure_ascii=False)
    except subprocess.TimeoutExpired:
        return json.dumps({"error": "命令超时"}, ensure_ascii=False)
    except Exception as exc:
        return json.dumps({"error": str(exc)}, ensure_ascii=False)


TOOL_SCHEMAS: List[Dict[str, Any]] = [
    {"type": "function", "function": {
        "name": "bash",
        "description": "在 workspace 内运行 cmd.exe 命令，返回 returncode/stdout/stderr。",
        "parameters": {"type": "object", "properties": {
            "command": {"type": "string"},
            "cwd": {"type": "string", "description": "相对 workspace 的目录"},
            "timeout": {"type": "integer"},
        }, "required": ["command"]},
    }},
    {"type": "function", "function": {
        "name": "read_file",
        "description": "读取 workspace 内的文本文件。",
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string"},
            "limit": {"type": "integer"},
        }, "required": ["path"]},
    }},
    {"type": "function", "function": {
        "name": "count_lines",
        "description": "精确统计 workspace 内文本文件的行数（不要用 shell 引号数行）。",
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string"},
        }, "required": ["path"]},
    }},
    {"type": "function", "function": {
        "name": "write_file",
        "description": "写入/追加 workspace 内的文本文件。",
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string"},
            "content": {"type": "string"},
            "mode": {"type": "string", "enum": ["w", "a"]},
        }, "required": ["path", "content"]},
    }},
    {"type": "function", "function": {
        "name": "list_dir",
        "description": "列出 workspace 内某个目录的内容。",
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string"},
        }},
    }},
    {"type": "function", "function": {
        "name": "see_screen",
        "description": "截当前屏幕并 OCR，把屏幕上的文字返回给模型（给豆包当眼睛）。",
        "parameters": {"type": "object", "properties": {
            "save": {"type": "boolean"},
        }},
    }},
]

TOOL_SCHEMAS.extend([
    {"type": "function", "function": {
        "name": "powershell",
        "description": "执行 PowerShell 命令并返回 stdout/stderr（Windows）。",
        "parameters": {"type": "object", "properties": {
            "command": {"type": "string"},
            "timeout": {"type": "integer"},
        }, "required": ["command"]},
    }},
    {"type": "function", "function": {
        "name": "web_search",
        "description": "上网搜索（Bing 优先，搜狗/百度兜底），返回标题/链接/摘要。",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string"},
            "max_chars": {"type": "integer"},
        }, "required": ["query"]},
    }},
    {"type": "function", "function": {
        "name": "web_fetch",
        "description": "抓取一个网页并转成纯文本返回。",
        "parameters": {"type": "object", "properties": {
            "url": {"type": "string"},
            "max_chars": {"type": "integer"},
        }, "required": ["url"]},
    }},
    {"type": "function", "function": {
        "name": "system_info",
        "description": "读取本机硬件/系统/显卡/磁盘/已装软件等信息。",
        "parameters": {"type": "object", "properties": {}},
    }},
    {"type": "function", "function": {
        "name": "list_processes",
        "description": "按内存降序列出正在运行的进程。",
        "parameters": {"type": "object", "properties": {
            "top": {"type": "integer"},
        }},
    }},
    {"type": "function", "function": {
        "name": "list_skills",
        "description": "列出所有可用的脚本按钮（名称、文件、参数顺序、说明），配合 run_skill 使用。",
        "parameters": {"type": "object", "properties": {}},
    }},
    {"type": "function", "function": {
        "name": "run_skill",
        "description": ("调用一个本机脚本按钮来操作电脑。常用：click(x,y) 点击；move_mouse(x,y)；"
                        "keypress(key)；input_text(text)；paste_text(text)；screenshot(path)；"
                        "find_image(path)；ocr(image_path)；open_url(url)；question_ocr；"
                        "run_command(command)。参数按顺序放进 args 数组。先用 list_skills 查参数。"),
        "parameters": {"type": "object", "properties": {
            "name": {"type": "string", "description": "按钮名或文件名，如 click / 移动到选项"},
            "args": {"type": "array", "items": {"type": "string"},
                     "description": "按按钮参数顺序传入的字符串数组"},
        }, "required": ["name"]},
    }},
    {"type": "function", "function": {
        "name": "ask_image",
        "description": "把本地图片发给豆包（真正的视觉输入）并提问，返回豆包的回答。image 或 images 传图片路径。",
        "parameters": {"type": "object", "properties": {
            "image": {"type": "string"},
            "images": {"type": "array", "items": {"type": "string"}},
            "question": {"type": "string"},
            "new_chat": {"type": "boolean"},
        }, "required": ["question"]},
    }},
    {"type": "function", "function": {
        "name": "see_and_ask",
        "description": "截当前屏幕并直接发给豆包（视觉），按问题回答；比 OCR 更像人眼看屏。",
        "parameters": {"type": "object", "properties": {
            "question": {"type": "string"},
            "new_chat": {"type": "boolean"},
        }, "required": ["question"]},
    }},
])


def agent_loop(task: str, workspace: Optional[str] = None,
               max_steps: Optional[int] = None, route: str = "code",
               readonly: bool = False, logger=print,
               on_event: Optional[Callable[[Dict[str, Any]], None]] = None,
               should_stop: Optional[Callable[[], bool]] = None) -> Dict[str, Any]:
    """独立豆包 Agent：豆包决策 -> Python 执行 -> 结果回喂 -> 直到 final。"""
    def emit(kind: str, **kw: Any) -> None:
        if on_event:
            try:
                on_event({"kind": kind, **kw})
            except Exception:
                pass

    cfg = load_agent_config()
    workspace = str(workspace or cfg.get("workspace") or DEFAULT_WORKSPACE)
    Path(workspace).mkdir(parents=True, exist_ok=True)
    max_steps = int(max_steps or cfg.get("max_steps") or DEFAULT_MAX_STEPS)
    messages: List[Dict[str, Any]] = [{"role": "user", "content": task}]
    for step in range(1, max_steps + 1):
        if should_stop and should_stop():
            emit("stopped", step=step)
            return {"ok": False, "content": "", "tuples": [], "steps": step,
                    "error": "用户停止"}
        prompt = render_agent_prompt(messages, TOOL_SCHEMAS, mode="agent", route=route)
        emit("step", step=step, prompt_chars=len(prompt))
        if logger:
            logger(f"[agent] step {step}: 问豆包（{len(prompt)} chars）...")
        raw = send_prompt(prompt, route=route, timeout=cfg.get("timeout"))
        env = parse_envelope(raw)
        emit("decision", step=step, decision=env)
        if logger:
            if env.get("type") in ("tool_call", "tool_calls"):
                preview = json.dumps(env, ensure_ascii=False)
                logger(f"[agent] step {step}: {preview[:800]}")
            else:
                logger(f"[agent] step {step}: final")
        if env.get("type") in ("tool_call", "tool_calls"):
            calls = env.get("calls") or []
            results = []
            for call in calls:
                if should_stop and should_stop():
                    emit("stopped", step=step)
                    return {"ok": False, "content": "", "tuples": [], "steps": step,
                            "error": "用户停止"}
                name = call.get("name")
                args = call.get("arguments") or {}
                emit("tool_call", step=step, name=name, arguments=args)
                if logger:
                    logger(f"[agent] 执行工具 {name}: {json.dumps(args, ensure_ascii=False)[:500]}")
                result = run_tool(str(name), args, workspace, readonly=readonly)
                emit("tool_result", step=step, name=name, arguments=args, result=result)
                if logger:
                    logger(f"[agent] 工具结果: {result[:800]}")
                results.append({"name": name, "arguments": args, "result": result})
            messages.append({"role": "assistant", "content": json.dumps(env, ensure_ascii=False)})
            messages.append({"role": "tool", "content": json.dumps(results, ensure_ascii=False)})
            continue
        content = str(env.get("content") or raw or "").strip()
        tuples = classify_output(content)
        log_event({"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "route": route,
                   "task": task, "tuples": tuples, "raw": content})
        emit("final", content=content, tuples=tuples, steps=step)
        return {"ok": True, "content": content, "tuples": tuples, "steps": step}
    emit("error", error=f"超过最大步数 {max_steps}")
    return {"ok": False, "content": "", "tuples": [], "steps": max_steps,
            "error": f"超过最大步数 {max_steps}"}
