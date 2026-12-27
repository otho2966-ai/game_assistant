# -*- coding: utf-8 -*-
"""极简 Chrome DevTools Protocol 客户端。

只依赖 requests + websocket-client，用来和“豆包桌面版”的 Chromium 内核通信。
豆包必须用 --remote-debugging-port=9222 启动（见 start_doubao_debug.bat）。
"""
from __future__ import annotations

import json
import time
import urllib.request
from typing import Any, Dict, Iterable, List, Optional


class CDPError(RuntimeError):
    pass


def http_json(url: str, timeout: float = 5.0) -> Any:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", "replace"))
    except Exception as exc:
        raise CDPError(f"无法访问 {url}：{exc}") from exc


def endpoint_alive(endpoint: str, timeout: float = 3.0) -> bool:
    try:
        http_json(endpoint.rstrip("/") + "/json/version", timeout=timeout)
        return True
    except Exception:
        return False


def list_targets(endpoint: str, timeout: float = 5.0) -> List[Dict[str, Any]]:
    endpoint = endpoint.rstrip("/")
    data = http_json(endpoint + "/json/list", timeout=timeout)
    if not isinstance(data, list):
        raise CDPError("CDP /json/list 返回格式异常")
    return data


def pick_chat_target(endpoint: str,
                     url_keyword: str = "doubao-chat",
                     title_keyword: str = "豆包",
                     timeout: float = 5.0) -> Dict[str, Any]:
    """在豆包的所有 page target 里挑聊天页。"""
    pages = [t for t in list_targets(endpoint, timeout=timeout)
             if t.get("type") == "page" and t.get("webSocketDebuggerUrl")]
    if not pages:
        raise CDPError("豆包没有可用的 page target（确认豆包已启动）")

    def score(t: Dict[str, Any]) -> int:
        url = str(t.get("url") or "")
        title = str(t.get("title") or "")
        s = 0
        if url_keyword and url_keyword in url:
            s += 100
        if title_keyword and title_keyword in title:
            s += 10
        if "launcher" in url:
            s -= 5
        if "background" in url:
            s -= 20
        return s

    best = max(pages, key=score)
    if score(best) <= 0:
        # 退而求其次：返回第一个 page，让上层 JS 自己判断有没有输入框
        best = pages[0]
    return best


class Session:
    """一个简短的 CDP 会话；用完请 close()。"""

    def __init__(self, ws_url: str, timeout: float = 30.0):
        import websocket  # websocket-client
        self.ws_url = ws_url
        self.timeout = float(timeout)
        # 新版 Chromium 会校验 Origin；suppress_origin=True 才能连本机调试端口。
        self.ws = websocket.create_connection(
            ws_url, timeout=self.timeout, suppress_origin=True,
            enable_multithread=True,
        )
        self._id = 0
        self.log: List[str] = []

    def call(self, method: str, params: Optional[Dict[str, Any]] = None,
             timeout: Optional[float] = None) -> Dict[str, Any]:
        self._id += 1
        msg_id = self._id
        payload: Dict[str, Any] = {"id": msg_id, "method": method}
        if params:
            payload["params"] = params
        try:
            self.ws.send(json.dumps(payload))
        except Exception as exc:
            raise CDPError(f"CDP 发送失败: {exc}") from exc

        deadline = time.monotonic() + float(timeout or self.timeout)
        while time.monotonic() < deadline:
            try:
                raw = self.ws.recv()
            except Exception as exc:
                raise CDPError(f"CDP 接收失败: {exc}") from exc
            if not raw:
                continue
            try:
                data = json.loads(raw)
            except Exception:
                continue
            if data.get("id") != msg_id:
                continue  # 事件帧，忽略
            if "error" in data:
                raise CDPError(f"CDP {method} 失败: {data['error']}")
            return data.get("result") or {}
        raise CDPError(f"CDP {method} 超时（{timeout or self.timeout}s）")

    def eval(self, expression: str, await_promise: bool = False,
             timeout: Optional[float] = None, by_value: bool = True) -> Any:
        result = self.call("Runtime.evaluate", {
            "expression": expression,
            "returnByValue": bool(by_value),
            "awaitPromise": bool(await_promise),
            "userGesture": True,
        }, timeout=timeout)
        if "exceptionDetails" in result:
            detail = result.get("exceptionDetails") or {}
            text = detail.get("text") or ""
            exc = detail.get("exception") or {}
            desc = exc.get("description") or exc.get("value") or ""
            raise CDPError(f"JS 异常: {text} {desc}".strip())
        obj = result.get("result") or {}
        return obj.get("value") if by_value else obj

    def insert_text(self, text: str, timeout: Optional[float] = None) -> None:
        self.call("Input.insertText", {"text": str(text or "")}, timeout=timeout)

    def key(self, key: str, code: str = "", vk: int = 0, modifiers: int = 0,
            timeout: Optional[float] = None) -> None:
        base = {"key": key, "code": code or key, "windowsVirtualKeyCode": int(vk),
                "nativeVirtualKeyCode": int(vk), "modifiers": int(modifiers)}
        self.call("Input.dispatchKeyEvent", {**base, "type": "keyDown"}, timeout=timeout)
        self.call("Input.dispatchKeyEvent", {**base, "type": "keyUp"}, timeout=timeout)

    def close(self) -> None:
        try:
            self.ws.close()
        except Exception:
            pass

    def __enter__(self) -> "Session":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()


def open_chat(endpoint: str = "http://127.0.0.1:9222", timeout: float = 30.0) -> Session:
    target = pick_chat_target(endpoint)
    return Session(str(target["webSocketDebuggerUrl"]), timeout=timeout)
