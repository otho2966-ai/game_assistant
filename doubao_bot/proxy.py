# -*- coding: utf-8 -*-
"""OpenAI 兼容的豆包桥：让 DSH / Claude Code 把豆包当模型后端。

DSH 的 llm-deepseek 适配器会 POST 到 `${baseURL}/chat/completions`，并期望
OpenAI 风格的 SSE（content / tool_calls / finish_reason / usage）。这个代理：

  1. 把 DSH 的 system/messages/tools 压成一段文字提示发给豆包；
  2. 要求豆包输出 JSON 决策（tool_call / final）；
  3. 把豆包的 JSON 决策翻译成 OpenAI 的 tool_calls 或 content；
  4. 由 DSH 执行工具，再把工具结果发回来，形成“豆包脑子 + DSH 手脚”的闭环。

启动：
  python -m doubao_bot.proxy --port 19000

DSH settings.yaml：
  llm-deepseek:
    apiKeyEnv: DOUBAO_BRIDGE_KEY
    baseURL: http://127.0.0.1:19000/v1

DSH .env 或环境变量：
  DOUBAO_BRIDGE_KEY=dummy

注意：豆包桌面版没有原生 function calling，这里是“文本 JSON 模拟工具调用”。
复杂任务的成功率取决于豆包是否按协议输出 JSON；代理会尽量从混合回答里提取。
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional

try:
    if sys.stdout is not None:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if sys.stderr is not None:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from .agent_core import (LOG_DIR, load_agent_config, parse_envelope,
                         render_agent_prompt, resolve_route, send_prompt)

_LOCK = threading.Lock()
PROXY_LOG = LOG_DIR / "proxy.jsonl"
DEFAULT_PORT = int(os.environ.get("DOUBAO_PROXY_PORT", "19000"))
DEFAULT_MODEL = os.environ.get("DOUBAO_PROXY_MODEL", "doubao-desktop")


def _log(record: Dict[str, Any]) -> None:
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        with open(PROXY_LOG, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception:
        pass


def _approx_tokens(text: str) -> int:
    text = str(text or "")
    return max(1, len(text) // 3) if text else 0


def _tool_call_args(value: Any) -> str:
    if isinstance(value, str):
        try:
            json.loads(value)
            return value
        except Exception:
            return json.dumps({"raw": value}, ensure_ascii=False)
    return json.dumps(value or {}, ensure_ascii=False)


def build_completion(payload: Dict[str, Any]) -> Dict[str, Any]:
    messages: List[Dict[str, Any]] = list(payload.get("messages") or [])
    tools: List[Any] = list(payload.get("tools") or [])
    model = str(payload.get("model") or DEFAULT_MODEL)
    forced = ""
    # 允许调用方用自定义字段/请求头强制路由
    if isinstance(payload.get("doubao_route"), str):
        forced = payload["doubao_route"]
    route = resolve_route(messages, tools, forced=forced)

    prompt = render_agent_prompt(messages, tools, mode="proxy", route=route,
                                 max_chars=40000)
    cfg = load_agent_config()
    t0 = time.monotonic()
    raw = send_prompt(prompt, route=route, timeout=cfg.get("timeout"))
    elapsed = time.monotonic() - t0
    env = parse_envelope(raw)

    calls = env.get("calls") or []
    created = int(time.time())
    completion_id = "chatcmpl-" + uuid.uuid4().hex[:24]

    if env.get("type") in ("tool_call", "tool_calls") and calls:
        tool_calls = []
        for i, call in enumerate(calls):
            name = str(call.get("name") or "")
            args = _tool_call_args(call.get("arguments"))
            tool_calls.append({
                "index": i,
                "id": "call_" + uuid.uuid4().hex[:24],
                "type": "function",
                "function": {"name": name, "arguments": args},
            })
        message = {"role": "assistant", "content": None, "tool_calls": tool_calls}
        finish_reason = "tool_calls"
    else:
        content = str(env.get("content") or raw or "").strip()
        message = {"role": "assistant", "content": content}
        finish_reason = "stop"

    prompt_text = prompt
    completion_text = json.dumps(message, ensure_ascii=False)
    usage = {
        "prompt_tokens": _approx_tokens(prompt_text),
        "completion_tokens": _approx_tokens(completion_text),
        "total_tokens": _approx_tokens(prompt_text) + _approx_tokens(completion_text),
    }
    result = {
        "id": completion_id,
        "object": "chat.completion",
        "created": created,
        "model": model,
        "choices": [{"index": 0, "message": message, "finish_reason": finish_reason}],
        "usage": usage,
        "doubao_route": route,
        "doubao_elapsed": round(elapsed, 3),
    }
    _log({
        "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
        "route": route,
        "model": model,
        "elapsed": round(elapsed, 3),
        "finish_reason": finish_reason,
        "tool_calls": [c.get("function", {}).get("name") for c in message.get("tool_calls", [])],
        "content_preview": str(message.get("content") or "")[:300],
        "raw_preview": raw[-800:],
    })
    return result


class Handler(BaseHTTPRequestHandler):
    server_version = "DoubaoBridge/0.1"

    def _cors(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "authorization, content-type, x-doubao-route")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def _json(self, code: int, obj: Any) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        if self.path.rstrip("/") in ("/health", "/v1/health"):
            self._json(200, {"ok": True, "service": "doubao-bridge", "model": DEFAULT_MODEL})
            return
        if self.path.rstrip("/") in ("/v1/models", "/models"):
            self._json(200, {
                "object": "list",
                "data": [{
                    "id": DEFAULT_MODEL,
                    "object": "model",
                    "created": int(time.time()),
                    "owned_by": "doubao-desktop",
                }],
            })
            return
        if self.path.rstrip("/") == "/":
            self._json(200, {"ok": True, "service": "doubao-bridge",
                             "endpoints": ["/v1/chat/completions", "/v1/models", "/health"]})
            return
        self._json(404, {"error": {"message": "not found"}})

    def do_POST(self) -> None:  # noqa: N802
        path = self.path.rstrip("/")
        if path not in ("/v1/chat/completions", "/chat/completions"):
            self._json(404, {"error": {"message": "not found"}})
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
            raw_body = self.rfile.read(length) if length else b"{}"
            payload = json.loads(raw_body.decode("utf-8", "replace"))
            if not isinstance(payload, dict):
                raise ValueError("body must be a JSON object")
        except Exception as exc:
            self._json(400, {"error": {"message": f"invalid request: {exc}"}})
            return

        # 请求头强制路由
        header_route = str(self.headers.get("x-doubao-route") or "")
        if header_route:
            payload["doubao_route"] = header_route

        try:
            with _LOCK:
                result = build_completion(payload)
        except Exception as exc:
            _log({"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "error": str(exc)})
            self._json(500, {"error": {"message": str(exc)}})
            return

        if bool(payload.get("stream")):
            self._stream(result)
        else:
            self._json(200, result)

    def _stream(self, result: Dict[str, Any]) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self._cors()
        self.end_headers()

        bid = result["id"]
        model = result["model"]
        created = result["created"]
        choice = (result.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        finish_reason = choice.get("finish_reason") or "stop"
        usage = result.get("usage") or {}

        def send_chunk(delta: Dict[str, Any], finish: Optional[str] = None,
                       choices: Optional[List[Any]] = None, with_usage: bool = False) -> None:
            obj: Dict[str, Any] = {
                "id": bid,
                "object": "chat.completion.chunk",
                "created": created,
                "model": model,
                "choices": choices if choices is not None else [{
                    "index": 0, "delta": delta, "finish_reason": finish,
                }],
            }
            if with_usage:
                obj["usage"] = usage
            data = "data: " + json.dumps(obj, ensure_ascii=False) + "\n\n"
            self.wfile.write(data.encode("utf-8"))
            self.wfile.flush()

        try:
            content = message.get("content")
            if content:
                send_chunk({"role": "assistant", "content": content})
            tool_calls = message.get("tool_calls") or []
            if tool_calls:
                delta_calls = []
                for tc in tool_calls:
                    delta_calls.append({
                        "index": tc.get("index", 0),
                        "id": tc.get("id"),
                        "type": "function",
                        "function": tc.get("function") or {},
                    })
                send_chunk({"role": "assistant", "tool_calls": delta_calls})
            # 先 usage，再 finish（DSH 适配器要求 usage 在 finish 之前）
            send_chunk({}, choices=[], with_usage=True)
            send_chunk({}, finish=finish_reason)
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, fmt: str, *args: Any) -> None:
        # 不打印每个请求，避免刷屏；需要时写 proxy.jsonl
        return


def main(argv: Optional[List[str]] = None) -> int:
    import argparse
    p = argparse.ArgumentParser(description="豆包 OpenAI 兼容桥")
    p.add_argument("--host", default=os.environ.get("DOUBAO_PROXY_HOST", "127.0.0.1"))
    p.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = p.parse_args(argv)
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Doubao bridge listening on http://{args.host}:{args.port}/v1")
    print("DSH settings: llm-deepseek.baseURL = "
          f"http://{args.host}:{args.port}/v1")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
