# -*- coding: utf-8 -*-
"""把文字问题发给豆包桌面版，并在后台等待、读取回答。

思路：豆包桌面版是 Chromium，聊天页暴露 CDP。我们只用 Runtime.evaluate /
Input.insertText / Input.dispatchKeyEvent，等价于“在输入框里打字并点发送”，
不切前台、不模拟全局键盘、不依赖任何其它大模型。

重要：豆包必须带 --remote-debugging-port=9222 启动。
"""
from __future__ import annotations

import json
import re
import time
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .cdp import CDPError, Session, open_chat

EDITOR_SEL = 'div.ProseMirror[contenteditable="true"]'
SEND_SEL = '[data-testid="chat_input_send_button"]'

# 轻量状态：轮询回答时用
JS_LIGHT_STATE = r"""
(() => {
  const q = (s) => document.querySelector(s);
  const editor = q('div.ProseMirror[contenteditable="true"]');
  const send = q('[data-testid="chat_input_send_button"]');
  const stop = q('[data-testid*="stop" i], button[aria-label*="停止"]');
  const body = (document.body && document.body.innerText) || '';
  return {
    url: location.href,
    editor: !!editor,
    editorText: editor ? (editor.innerText || '') : '',
    send: !!send,
    sendDisabled: !!(send && send.disabled),
    stop: !!stop,
    bodyLen: body.length,
    bodyTail: body.slice(-40000)
  };
})()
"""

# 诊断状态：第一次连接/排错时用，额外返回可疑的消息节点
JS_STATE = r"""
(() => {
  const q = (s) => document.querySelector(s);
  const editor = q('div.ProseMirror[contenteditable="true"]');
  const send = q('[data-testid="chat_input_send_button"]');
  const stop = q('[data-testid*="stop" i], button[aria-label*="停止"]');
  const body = (document.body && document.body.innerText) || '';
  const nodes = [];
  for (const el of document.querySelectorAll('[data-testid],[data-message-role],[class*="message"],[class*="Message"]')) {
    const tid = el.getAttribute && (el.getAttribute('data-testid') || '');
    const role = el.getAttribute && (el.getAttribute('data-message-role') || '');
    if (!tid && !role && !/message/i.test(String(el.className || ''))) continue;
    const txt = (el.innerText || '').trim();
    if (!txt) continue;
    nodes.push({tid: tid, role: role, cls: String(el.className || '').slice(0, 120), len: txt.length, text: txt.slice(0, 300)});
    if (nodes.length >= 60) break;
  }
  return {
    url: location.href,
    title: document.title,
    ready: document.readyState,
    editor: !!editor,
    editorText: editor ? (editor.innerText || '') : '',
    send: !!send,
    sendDisabled: !!(send && send.disabled),
    stop: !!stop,
    bodyLen: body.length,
    bodyTail: body.slice(-40000),
    nodes: nodes
  };
})()
"""

JS_FOCUS_EDITOR = r"""
(() => {
  const e = document.querySelector('div.ProseMirror[contenteditable="true"]');
  if (!e) return false;
  e.focus();
  const sel = window.getSelection();
  const range = document.createRange();
  range.selectNodeContents(e);
  sel.removeAllRanges();
  sel.addRange(range);
  return true;
})()
"""

JS_CLICK_SEND = r"""
(() => {
  const b = document.querySelector('[data-testid="chat_input_send_button"]');
  if (!b) return 'NO_BUTTON';
  if (b.disabled) return 'DISABLED';
  b.click();
  return 'CLICKED';
})()
"""

JS_NEW_CHAT = r"""
(() => {
  const btn = document.querySelector('[data-testid="create_conversation_button"] [role="button"]')
           || document.querySelector('[data-testid="create_conversation_button"]');
  if (btn) { btn.click(); return 'CLICKED'; }
  const all = Array.from(document.querySelectorAll('button,a,[role="button"]'));
  const el = all.find(e => /新对话/.test((e.innerText || '').trim()));
  if (el) { el.click(); return 'CLICKED'; }
  return 'NOT_FOUND';
})()
"""

# 按标题点击左侧“最近”里的对话（专用话题）
JS_FIND_CONVERSATION = r"""
(title) => {
  const norm = (s) => String(s || '').replace(/\s+/g, '').trim();
  const target = norm(title);
  const items = Array.from(document.querySelectorAll('[data-testid="conversation-list-v2-item"]'));
  let el = items.find(e => norm(e.innerText) === target);
  if (!el) el = items.find(e => norm(e.innerText).includes(target));
  if (!el) return 'NOT_FOUND';
  const clickable = el.closest('a[href^="/chat/"]') || el;
  clickable.click();
  return 'CLICKED';
}
"""

JS_CURRENT_URL = "location.href"

JS_EDITOR_TEXT = r"""
(() => {
  const e = document.querySelector('div.ProseMirror[contenteditable="true"]');
  return e ? (e.innerText || '') : '';
})()
"""

JS_LOGIN_STATE = r"""
(() => {
  const url = location.href;
  const dialog = !!document.querySelector(
    '[data-testid*="login" i],[data-testid*="passport" i],[class*="login" i][role="dialog"],[class*="Login" i]'
  );
  const buttons = Array.from(document.querySelectorAll('button'));
  const hasLoginButton = buttons.some(b => /^(登录|立即登录|扫码登录|手机号登录)$/.test((b.innerText || '').trim()));
  return {
    loggedOut: url.includes('from_logout') || dialog || hasLoginButton,
    url: url,
    hasDialog: dialog,
    hasLoginButton: hasLoginButton
  };
})()
"""

# 常见 UI 尾巴，别混进答案
_UI_TAIL_WORDS = (
    "内容由AI生成", "内容由 AI 生成", "请仔细甄别", "重新生成", "停止生成",
    "复制", "分享", "点赞", "点踩", "引用", "编辑", "删除", "重新回答",
    "深度思考", "快速", "联网搜索", "AI 搜索", "正在思考", "思考中",
)


def _norm_space(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _compact(text: str) -> str:
    return re.sub(r"\s+", "", str(text or ""))


def build_exam_prompt(question: str, options: Optional[Dict[str, str]] = None,
                      style: str = "exam") -> str:
    """把题干+选项包成一条适合豆包单行作答的提示词。"""
    question = str(question or "").strip()
    if options:
        lines = [f"{k}. {str(v).strip()}" for k, v in options.items() if str(v).strip()]
        if lines and "A." not in question:
            question = question + "\n" + "\n".join(lines)
    # 专用话题里会累积很多题，每次明确告诉豆包只看最新一题。
    prefix = "这是新的一道题，请忽略本对话之前的题目。\n\n"
    if style == "plain":
        return prefix + question

    extra = ""
    if "判断" in question:
        extra = "这是判断题：如果有 A/B 选项，仍然输出选项字母；没有选项才写“对”或“错”。"
    body = question if question.startswith(("题目：", "题目:")) else ("题目：\n" + question)
    return (
        prefix +
        "你是一名严谨的医学考试阅卷老师。下面这道题来自屏幕 OCR，可能有少量错字，"
        "请按语义自动纠正后再作答。\n"
        "只输出一行，格式必须是：ANSWER: 选项字母（多选写多个字母，如 ANSWER: AC）。\n"
        f"{extra}\n"
        "不要解释，不要输出推理过程，不要输出其它任何内容。\n\n"
        + body
    ).strip()


_OPTION_LINE_RE = re.compile(r"^\s*([A-E])\s*[.．、:：]\s*(.+?)\s*$")


def parse_options_from_text(text: str) -> Optional[Dict[str, str]]:
    """从“A. xxx / B. xxx”文本里提取选项；没有返回 None。"""
    options: Dict[str, str] = {}
    for line in str(text or "").splitlines():
        m = _OPTION_LINE_RE.match(line)
        if m:
            options[m.group(1).upper()] = m.group(2)
    return options or None


_ANSWER_RE = re.compile(
    r"(?:ANSWER|正确答案|最终答案|答案|应选|故选|选择)\s*(?:是|为|[:：])?\s*"
    r"([A-E](?:\s*[,，、/和与]?\s*[A-E]){0,7}|对|错|正确|错误|√|×|T|F)\b",
    re.I,
)


def _tokens_from_answer_token(token: str) -> List[str]:
    token = unicodedata.normalize("NFKC", str(token or "")).strip().upper()
    if token in ("对", "正确", "√", "T"):
        return ["对"]
    if token in ("错", "错误", "×", "F"):
        return ["错"]
    return [c for c in token if c in "ABCDE"]


def parse_answer(text: str, allowed: Optional[List[str]] = None) -> Dict[str, Any]:
    """从豆包回答里取答案。

    优先取最后一处 ANSWER:/答案:；再找 JSON 的 answer 字段；最后才退化为抓字母。
    """
    raw = unicodedata.normalize("NFKC", str(text or ""))
    picked: List[str] = []

    matches = list(_ANSWER_RE.finditer(raw))
    if matches:
        picked = _tokens_from_answer_token(matches[-1].group(1))

    if not picked:
        for m in re.finditer(r"\{[^{}]*\}", raw, re.S):
            try:
                obj = json.loads(m.group(0))
            except Exception:
                continue
            if not isinstance(obj, dict):
                continue
            for key in ("answer", "answers", "letters"):
                if key not in obj:
                    continue
                val = obj[key]
                seq = val if isinstance(val, (list, tuple)) else [val]
                for item in seq:
                    for c in unicodedata.normalize("NFKC", str(item)).upper():
                        if c in "ABCDE" and c not in picked:
                            picked.append(c)
                if picked:
                    break
            if picked:
                break

    if not picked:
        compact = _compact(raw)
        if compact in ("对", "正确", "√", "T"):
            picked = ["对"]
        elif compact in ("错", "错误", "×", "F"):
            picked = ["错"]
        elif 0 < len(compact) <= 40:
            for m in re.finditer(r"(?<![A-Za-z])([A-E]{1,5})(?![A-Za-z])", raw):
                picked.extend(list(m.group(1)))

    if allowed:
        allowed_set = {str(x).upper() for x in allowed}
        picked = [x for x in picked if x in allowed_set or x in ("对", "错")]

    out: List[str] = []
    for x in picked:
        if x not in out:
            out.append(x)
    order = {c: i for i, c in enumerate("ABCDE")}
    out.sort(key=lambda c: order.get(c, 99))
    return {"tokens": out, "letters": [c for c in out if c in "ABCDE"],
            "judgement": [c for c in out if c in ("对", "错")]}


def clean_answer_text(text: str) -> str:
    """去掉回答末尾的复制/点赞/免责声明等 UI 文案。"""
    lines = [ln.strip() for ln in str(text or "").splitlines()]
    keep: List[str] = []
    for ln in lines:
        if not ln:
            continue
        if any(w in ln for w in _UI_TAIL_WORDS) and len(ln) <= 30:
            continue
        keep.append(ln)
    return "\n".join(keep).strip()


def _question_regex(question: str) -> Optional[re.Pattern]:
    """用题干开头 10 个汉字/字母做宽松匹配。

    中间允许空白和任意标点，因为豆包会把半角逗号显示成全角逗号。
    """
    head = "".join(ch for ch in _compact(question)
                   if re.match(r"[A-Za-z0-9\u4e00-\u9fff]", ch))[:10]
    if len(head) < 4:
        return None
    pieces = [re.escape(ch) for ch in head]
    return re.compile(r"[^A-Za-z0-9\u4e00-\u9fff]*".join(pieces))


def _tail_regex(question: str, chars: int = 14) -> Optional[re.Pattern]:
    """用提示词末尾的汉字/字母做宽松匹配。

    长提示词在豆包界面里会被折叠，开头可能不在 bodyTail 里；
    末尾的“当前决策/请只输出 JSON”通常可见，也正好在模型回答之前。
    """
    compact = "".join(ch for ch in _compact(question)
                      if re.match(r"[A-Za-z0-9\u4e00-\u9fff]", ch))
    tail = compact[-chars:]
    if len(tail) < 6:
        return None
    pieces = [re.escape(ch) for ch in tail]
    return re.compile(r"[^A-Za-z0-9\u4e00-\u9fff]*".join(pieces))


def _extract_after_question(body: str, question: str, before_len: int) -> str:
    """从整页文本里截出“用户提问之后”的部分。"""
    body = str(body or "")
    rx = _question_regex(question)
    start = -1
    if rx is not None:
        for m in rx.finditer(body):
            start = m.end()
    tail_rx = _tail_regex(question)
    if tail_rx is not None:
        for m in tail_rx.finditer(body):
            if m.end() > start:
                start = m.end()
    if start >= 0:
        return body[start:]
    if before_len and len(body) > before_len:
        return body[before_len:]
    return body[-4000:]


@dataclass
class AskResult:
    answer_text: str = ""
    tokens: List[str] = field(default_factory=list)
    letters: List[str] = field(default_factory=list)
    judgement: List[str] = field(default_factory=list)
    elapsed: float = 0.0
    stop_seen: bool = False
    raw_state: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None

    def as_dict(self) -> Dict[str, Any]:
        return {
            "answer_text": self.answer_text,
            "tokens": list(self.tokens),
            "letters": list(self.letters),
            "judgement": list(self.judgement),
            "elapsed": round(self.elapsed, 3),
            "stop_seen": self.stop_seen,
            "error": self.error,
        }


def _state(session: Session, light: bool = False) -> Dict[str, Any]:
    return session.eval(JS_LIGHT_STATE if light else JS_STATE) or {}


def login_state(session: Session) -> Dict[str, Any]:
    return session.eval(JS_LOGIN_STATE) or {}


def require_login(session: Session) -> None:
    st = login_state(session)
    if st.get("loggedOut"):
        raise CDPError(
            "豆包当前未登录。请先在豆包窗口完成登录（扫码/手机号均可），"
            "登录后保留调试端口运行，再重试。"
        )


def verify_sent(session: Session, question: str, timeout: float = 8.0) -> None:
    """确认题目真的发出去了（避免把欢迎页/推荐语当成回答）。"""
    rx = _question_regex(question)
    tail_rx = _tail_regex(question)
    head = _compact(question)[:12]
    deadline = time.monotonic() + max(1.0, timeout)
    while time.monotonic() < deadline:
        st = _state(session, light=True)
        if st.get("stop"):
            return
        body = str(st.get("bodyTail") or "")
        if (rx is not None and rx.search(body)) or (tail_rx is not None and tail_rx.search(body)):
            return
        if head and head in _compact(body):
            return
        if login_state(session).get("loggedOut"):
            raise CDPError("发送后被要求登录：豆包当前未登录，请先登录豆包")
        time.sleep(0.25)
    raise CDPError("发送后没有在页面上看到题目消息（可能被登录弹窗/网络问题拦住）")


def focus_editor(session: Session) -> None:
    if not session.eval(JS_FOCUS_EDITOR):
        raise CDPError("豆包页面里找不到输入框（ProseMirror）。请确认当前是豆包聊天页且已登录")


def clear_editor(session: Session) -> None:
    focus_editor(session)
    # 先全选再插入空串；ProseMirror 会把它当成一次编辑
    session.insert_text("")
    time.sleep(0.15)


def start_new_chat(session: Session, settle: float = 1.0) -> bool:
    """新建对话；点击不生效时用 Ctrl+Shift+K 兜底。"""
    before = str(session.eval(JS_CURRENT_URL) or "")
    session.eval(JS_NEW_CHAT)
    time.sleep(settle)
    after = str(session.eval(JS_CURRENT_URL) or "")
    if before and after and after != before:
        return True
    # 点击没换 URL：用豆包自带快捷键
    session.key("K", "KeyK", 75, modifiers=2 | 8)
    time.sleep(max(1.0, settle))
    after2 = str(session.eval(JS_CURRENT_URL) or "")
    if before and after2 and after2 != before:
        return True
    return bool(_state(session, light=True).get("editor"))


def conversation_id_from_url(url: str) -> str:
    m = re.search(r"/chat/(\d+)", str(url or ""))
    return m.group(1) if m else ""


def current_conversation_id(session: Session) -> str:
    return conversation_id_from_url(session.eval(JS_CURRENT_URL) or "")


def select_conversation(session: Session, title: str = "",
                        conversation_id: str = "", settle: float = 1.2) -> Dict[str, Any]:
    """切到指定专用话题。

    先用 URL 里的 conversation_id 判断；不在就点左侧“最近”里同标题的对话；
    再不行尝试 SPA 跳转 /chat/<id>。返回 {ok, how, id}。
    """
    wanted_id = str(conversation_id or "").strip()
    cur = current_conversation_id(session)
    if wanted_id and cur == wanted_id:
        return {"ok": True, "how": "already", "id": cur}
    if title:
        try:
            result = session.eval("(" + JS_FIND_CONVERSATION + ")(" +
                                  json.dumps(str(title), ensure_ascii=False) + ")")
        except CDPError:
            result = "ERROR"
        if result == "CLICKED":
            time.sleep(settle)
            cur = current_conversation_id(session)
            if not wanted_id or cur == wanted_id:
                return {"ok": True, "how": "title", "id": cur}
    if wanted_id:
        try:
            session.eval("location.href = '/chat/" + wanted_id.replace("'", "") + "'")
            time.sleep(settle)
            cur = current_conversation_id(session)
            if cur == wanted_id:
                return {"ok": True, "how": "url", "id": cur}
        except CDPError:
            pass
    return {"ok": False, "how": "not_found", "id": cur}


def ensure_conversation(session: Session, title: str = "", conversation_id: str = "",
                        required: bool = False, settle: float = 1.2) -> Dict[str, Any]:
    sel = select_conversation(session, title=title, conversation_id=conversation_id,
                              settle=settle)
    if not sel.get("ok") and required:
        raise CDPError(
            f"找不到专用话题（title={title!r} id={conversation_id!r}）。"
            "请在豆包左侧“最近”里把专用话题命名为该标题，"
            "或运行 python -m doubao_bot.cli dedicated 重新创建。"
        )
    return sel


def type_question(session: Session, text: str) -> None:
    focus_editor(session)
    session.insert_text(text)
    time.sleep(0.2)
    got = _compact(session.eval(JS_EDITOR_TEXT))
    want = _compact(text)
    if want and want not in got:
        # 某些版本需要 execCommand 再试一次
        focus_editor(session)
        ok = session.eval(
            "(()=>{const e=document.querySelector('div.ProseMirror[contenteditable=\"true\"]');"
            "if(!e)return false;e.focus();document.execCommand('insertText',false,"
            + json.dumps(text, ensure_ascii=False) + ");return true;})()"
        )
        if not ok:
            raise CDPError("文字没能写进豆包输入框")


def click_send(session: Session, wait_editor_clear: float = 4.0) -> None:
    # 发送按钮只在输入框有文字时渲染，刚 insertText 完可能还没挂载，先等它出现。
    result = "NO_BUTTON"
    deadline = time.monotonic() + 3.0
    while time.monotonic() < deadline:
        result = session.eval(JS_CLICK_SEND)
        if result == "CLICKED":
            break
        if result == "DISABLED":
            time.sleep(0.15)
            continue
        # NO_BUTTON：确认输入框确实有字，再等 React 渲染
        if not _compact(session.eval(JS_EDITOR_TEXT)):
            raise CDPError("输入框是空的，无法发送")
        time.sleep(0.15)
    if result == "NO_BUTTON":
        raise CDPError("找不到发送按钮 [data-testid=chat_input_send_button]")
    if result == "DISABLED":
        raise CDPError("发送按钮是禁用的（可能未登录，或输入框没拿到焦点）")

    deadline = time.monotonic() + wait_editor_clear
    while time.monotonic() < deadline:
        st = _state(session, light=True)
        if not _compact(st.get("editorText") or ""):
            return
        if st.get("stop"):
            return
        time.sleep(0.2)

    # 点按钮没生效：试一次 Enter
    focus_editor(session)
    session.key("Enter", "Enter", 13)
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        st = _state(session, light=True)
        if not _compact(st.get("editorText") or "") or st.get("stop"):
            return
        time.sleep(0.2)
    raise CDPError("已写入问题，但发送后输入框没有清空（可能未登录或被弹窗挡住）")


def wait_answer(session: Session, question: str,
                timeout: float = 120.0,
                min_wait: float = 0.8,
                stable_seconds: float = 1.0,
                poll: float = 0.4) -> AskResult:
    """等待豆包回答，返回最后一段文本和解析出的字母。"""
    t0 = time.monotonic()
    before = _state(session, light=True)
    before_len = int(before.get("bodyLen") or 0)
    stop_seen = bool(before.get("stop"))
    last_text = ""
    stable_since = 0.0
    # Agent 提示词：必须等到模型输出 tool_call / final 的 JSON 才算完成。
    # 提示词本身也包含协议示例，所以只认“提示词末尾之后”的最后一个决策 JSON。
    is_agent = "### 当前决策" in str(question or "")
    tail_rx = _tail_regex(question) if is_agent else None
    decision_re = re.compile(r'\{\s*"type"\s*:\s*"(?:tool_call|tool_calls|final)"', re.I)
    while True:
        now = time.monotonic()
        elapsed = now - t0
        st = _state(session, light=True)
        stop_seen = stop_seen or bool(st.get("stop"))
        body = str(st.get("bodyTail") or "")
        if is_agent:
            tail_end = -1
            if tail_rx is not None:
                for m in tail_rx.finditer(body):
                    tail_end = max(tail_end, m.end())
            decision_text = ""
            if tail_end >= 0:
                for m in decision_re.finditer(body):
                    if m.start() >= tail_end:
                        decision_text = body[m.start():]
            text = clean_answer_text(decision_text) if decision_text else ""
            has_decision = bool(decision_text)
        else:
            # 只取提问之后的正文；再清理 UI 尾巴
            tail = _extract_after_question(body, question, before_len)
            text = clean_answer_text(tail)
            has_decision = True  # 非 Agent 模式不使用
        if text != last_text:
            last_text = text
            stable_since = now
        stable_ok = bool(stable_since) and (now - stable_since) >= stable_seconds
        if is_agent:
            done = (elapsed >= min_wait and not st.get("stop") and stable_ok and has_decision)
        else:
            has_marker = bool(re.search(r"(?:ANSWER|答案|应选|故选)\s*(?:是|为|[:：])", text, re.I))
            done = (elapsed >= min_wait and not st.get("stop") and stable_ok
                    and (has_marker or stop_seen or elapsed >= 3.0))
        if done:
            parsed = parse_answer(text)
            return AskResult(answer_text=text, tokens=parsed["tokens"],
                             letters=parsed["letters"], judgement=parsed["judgement"],
                             elapsed=elapsed, stop_seen=stop_seen, raw_state={"url": st.get("url")})
        if elapsed >= timeout:
            parsed = parse_answer(text)
            return AskResult(answer_text=text, tokens=parsed["tokens"],
                             letters=parsed["letters"], judgement=parsed["judgement"],
                             elapsed=elapsed, stop_seen=stop_seen, raw_state={"url": st.get("url")},
                             error=f"等待回答超时（{timeout:.0f}s）")
        time.sleep(poll)


def ask(question: str,
        options: Optional[Dict[str, str]] = None,
        endpoint: str = "http://127.0.0.1:9222",
        timeout: float = 120.0,
        new_chat: bool = True,
        style: str = "exam",
        allowed: Optional[List[str]] = None,
        conversation_title: str = "",
        conversation_id: str = "",
        require_conversation: bool = False) -> AskResult:
    """一步完成：连接豆包 → 选专用话题/新对话 → 输入文字 → 发送 → 等回答 → 解析。"""
    prompt = build_exam_prompt(question, options=options, style=style)
    with open_chat(endpoint, timeout=30.0) as session:
        st = _state(session)
        if not st.get("editor"):
            raise CDPError("豆包聊天页没有输入框；请确认豆包已登录并打开任意对话")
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
        result = wait_answer(session, question=question, timeout=timeout)
    # 判断题有时会回“对/错”，但页面选项是 A.正确 B.错误；
    # 只有选项文案明确是真/假时才映射到 A/B。
    if result.judgement and options and len(options) == 2:
        a_text = str(options.get("A", ""))
        b_text = str(options.get("B", ""))
        a_true = any(w in a_text for w in ("正确", "对", "√"))
        b_false = any(w in b_text for w in ("错误", "错", "×"))
        if a_true and b_false:
            mapped = "A" if result.judgement[0] == "对" else "B"
            result.letters = [mapped]
            result.tokens = [mapped]
            result.judgement = []
    if allowed:
        allowed_set = {x.upper() for x in allowed}
        result.letters = [c for c in result.letters if c.upper() in allowed_set]
        result.tokens = [c for c in result.tokens if c in result.letters or c in ("对", "错")]
    return result
