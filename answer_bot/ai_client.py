# -*- coding: utf-8 -*-
"""通用 AI 对话客户端：给 game_assistant 的“与AI对话 / AI看门狗”技能复用。

- DeepSeek：从 claude-code-deepseek4-with-skills.bat 读取 base/model/key
- 本地 Qwen：OpenAI 兼容 http://localhost:12345/v1
- 豆包/Ark：OpenAI 兼容（需要 ARK_API_KEY + 接入点 ID）
"""
from __future__ import annotations

import glob
import json
import os
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .answer_api import call_anthropic, call_openai, extract_letters_from_response

GAME_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG_PATH = GAME_ROOT / "ai_chat_config.json"

DEFAULT_CONFIG: Dict[str, Any] = {
    "profile": "deepseek",
    "max_tokens": 2000,
    "temperature": 0,
    "timeout": 120,
    "system_role": "你是一个可靠的 AI 助手。",
    "source_bat": r"D:\code\claude-code-combined\claude-code-deepseek4-with-skills.bat",
    "profiles": {
        "deepseek": {
            "kind": "anthropic",
            "base_url": "",
            "base_url_env": "ANTHROPIC_BASE_URL",
            "model": "",
            "model_env": "ANTHROPIC_MODEL",
            "api_key_env": "ANTHROPIC_API_KEY",
            "source_bat": r"D:\code\claude-code-combined\claude-code-deepseek4-with-skills.bat",
        },
        "local_qwen": {
            "kind": "openai",
            "base_url": "http://localhost:12345/v1",
            "base_url_env": "OPENAI_BASE_URL",
            "model": "qwen/qwen3.5-35b-a3b",
            "model_env": "OPENAI_MODEL",
            "api_key_env": "OPENAI_API_KEY",
        },
        "ark": {
            "kind": "openai",
            "base_url": "https://ark.cn-beijing.volces.com/api/v3",
            "base_url_env": "OPENAI_BASE_URL",
            "model": "",
            "model_env": "ARK_MODEL",
            "api_key_env": "ARK_API_KEY",
        },
        "doubao_cdp": {
            "kind": "doubao_cdp",
            "endpoint": "http://127.0.0.1:9222",
            "new_chat": False,
            "conversation_title": "答题专用",
            "conversation_id": "",
            "require_conversation": False,
            "timeout": 120,
        },
    },
    "project_context": {
        "max_chars": 150000,
        "ignore_dirs": [".git", "__pycache__", "node_modules", "logs", "queue", "state",
                        "downloads", "tmp_vhdx", ".claude", ".swarm", ".claude-flow",
                        "images", "Files", "dist"],
        "ignore_exts": [".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".pdf", ".docx",
                        ".xlsx", ".zip", ".7z", ".rar", ".exe", ".dll", ".pyc", ".onnx",
                        ".bin", ".traineddata", ".mp4", ".mp3", ".wav", ".pyo"],
    },
}


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_ai_config(path: Optional[str] = None) -> Dict[str, Any]:
    p = Path(path or os.environ.get("AI_CHAT_CONFIG") or DEFAULT_CONFIG_PATH)
    data: Dict[str, Any] = {}
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8-sig"))
        except Exception:
            data = {}
    cfg = _deep_merge(DEFAULT_CONFIG, data)
    # 允许用环境变量临时切换 profile
    env_profile = os.environ.get("AI_CHAT_PROFILE")
    if env_profile:
        cfg["profile"] = env_profile
    return cfg


def parse_bat_env(path: str) -> Dict[str, str]:
    """从 Claude Code 的 bat 里读取 set NAME=value（只读取 ASCII 变量行）。"""
    out: Dict[str, str] = {}
    p = Path(path)
    if not p.exists():
        return out
    names = ("ANTHROPIC_BASE_URL", "ANTHROPIC_MODEL", "DEFAULT_MODEL", "ANTHROPIC_API_KEY")
    pattern = re.compile(r"^\s*set\s+\"?([A-Za-z_][A-Za-z0-9_]*)\"?\s*=\s*(.*?)\s*$", re.I)
    try:
        for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
            m = pattern.match(line)
            if not m or m.group(1).upper() not in names:
                continue
            value = m.group(2).strip().strip('"')
            out[m.group(1).upper()] = value
    except Exception:
        return out
    # bat 里可能是 set ANTHROPIC_MODEL=%DEFAULT_MODEL%，这里做一次变量展开
    if "ANTHROPIC_MODEL" in out and "%" in out["ANTHROPIC_MODEL"]:
        ref = out["ANTHROPIC_MODEL"].strip("%")
        if ref in out:
            out["ANTHROPIC_MODEL"] = out[ref]
    if "DEFAULT_MODEL" in out and (not out.get("ANTHROPIC_MODEL")
                                   or "%" in out.get("ANTHROPIC_MODEL", "")):
        out["ANTHROPIC_MODEL"] = out["DEFAULT_MODEL"]
    return out


def apply_profile_env(cfg: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
    """把选中 profile 的 base/model/key 放入当前进程环境，返回 (profile_name, profile)。"""
    name = str(cfg.get("profile") or "deepseek")
    profiles = cfg.get("profiles") or {}
    profile = dict(profiles.get(name) or profiles.get("deepseek") or {})
    source_bat = str(profile.get("source_bat") or cfg.get("source_bat") or "")
    if source_bat:
        env = parse_bat_env(source_bat)
        for k, v in env.items():
            if v:
                os.environ[k] = v
    if str(profile.get("kind") or "").lower() == "openai":
        base = str(profile.get("base_url") or os.environ.get(str(profile.get("base_url_env") or "")) or "")
        key_env = str(profile.get("api_key_env") or "OPENAI_API_KEY")
        if base and ("localhost" in base or "127.0.0.1" in base) and not os.environ.get(key_env):
            os.environ[key_env] = "local"
    return name, profile


def build_prompt(content: str, instruction: str = "", constraint: str = "",
                 role: str = "", default_role: str = "") -> str:
    parts: List[str] = []
    role = (role or default_role or "").strip()
    if role:
        parts.append(role)
    instruction = (instruction or "").strip()
    if instruction:
        parts.append(instruction)
    content = (content or "").strip()
    if content:
        parts.append("内容：\n" + content)
    constraint = (constraint or "").strip()
    if constraint:
        parts.append("输出要求：\n" + constraint)
    return "\n\n".join(parts)


def process_output(raw: str, mode: str = "auto", constraint: str = "",
                   instruction: str = "") -> str:
    raw = (raw or "").strip()
    mode = (mode or "auto").strip().lower()
    if mode == "auto":
        kws = ("只给出答案", "只输出答案", "只回答", "不要分析", "不要任何分析",
               "只给字母", "只输出字母", "选项字母", "answer only", "only the letter")
        merged = (constraint or "") + " " + (instruction or "")
        mode = "letters" if any(k in merged.lower() for k in kws) else "text"
    if mode == "letters":
        letters = extract_letters_from_response(raw, allowed="ABCDE")
        return "".join(letters) if letters else raw
    if mode == "first_line":
        for line in raw.splitlines():
            if line.strip():
                return line.strip()
        return raw
    if mode == "json":
        for m in re.finditer(r"\{[^{}]*\}|\[[^\[\]]*\]", raw, re.S):
            try:
                obj = json.loads(m.group(0))
                return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
            except Exception:
                continue
        return raw
    return raw


def _iter_project_files(root: Path, cfg: Dict[str, Any]) -> Iterable[Tuple[str, Path]]:
    pc = cfg.get("project_context", {})
    ignore_dirs = set(str(x) for x in (pc.get("ignore_dirs") or []))
    ignore_exts = set(str(x).lower() for x in (pc.get("ignore_exts") or []))
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames
                             if d not in ignore_dirs and not d.startswith("."))
        for name in sorted(filenames):
            path = Path(dirpath) / name
            if path.suffix.lower() in ignore_exts:
                continue
            try:
                rel = path.relative_to(root).as_posix()
            except Exception:
                continue
            yield rel, path


def _read_text_limited(path: Path, limit: int) -> str:
    try:
        if path.stat().st_size > 2 * 1024 * 1024:
            return ""
        text = path.read_text(encoding="utf-8", errors="replace")
        if "\x00" in text[:2000]:
            return ""
        return text[:limit]
    except Exception:
        return ""


def build_project_context(root: str, spec: str, cfg: Dict[str, Any],
                          changed_paths: Optional[List[str]] = None) -> str:
    """spec: none / tree / project / changed / 相对路径 / glob。"""
    spec = (spec or "none").strip()
    if spec.lower() in ("", "none", "0", "off", "false"):
        return ""
    root_path = Path(root).resolve()
    if not root_path.exists():
        return ""
    pc = cfg.get("project_context", {})
    max_chars = int(pc.get("max_chars", 150000))
    files = list(_iter_project_files(root_path, cfg))
    mode = spec.lower()
    include_contents = mode in ("project", "all", "changed") or ("*" in spec) or ("/" in spec or "\\" in spec)
    if mode == "tree":
        include_contents = False

    tree_lines = []
    for rel, path in files:
        try:
            size = path.stat().st_size
        except Exception:
            size = 0
        tree_lines.append(f"{rel} ({size} bytes)")
        if len(tree_lines) >= 3000:
            tree_lines.append("... (文件树已截断)")
            break

    parts = [
        "【项目上下文（只读；不要修改任何文件）】",
        f"根目录: {root_path}",
        f"模式: {spec}",
        "--- 文件树 ---",
        "\n".join(tree_lines),
    ]
    if include_contents:
        if mode == "changed":
            wanted = set(str(p).replace("\\", "/").lstrip("./") for p in (changed_paths or []))
            selected = [(rel, path) for rel, path in files if rel in wanted]
        elif "*" in spec or "/" in spec or "\\" in spec:
            try:
                matches = [p.resolve() for p in root_path.glob(spec)]
            except Exception:
                matches = []
            wanted = set()
            for p in matches:
                try:
                    wanted.add(p.relative_to(root_path).as_posix())
                except Exception:
                    pass
            selected = [(rel, path) for rel, path in files if rel in wanted]
        else:
            selected = files
        parts.append("--- 文件内容 ---")
        used = sum(len(x) for x in parts)
        for rel, path in selected:
            remain = max_chars - used
            if remain <= 200:
                parts.append("... (内容预算已用完，已截断)")
                break
            text = _read_text_limited(path, min(remain - 100, 60000))
            if not text:
                continue
            chunk = f"### {rel}\n{text}\n"
            parts.append(chunk)
            used += len(chunk)
    out = "\n".join(parts)
    if len(out) > max_chars:
        out = out[:max_chars] + "\n... (项目上下文已截断)"
    return out


def call_ai(prompt: str, cfg: Dict[str, Any], logger: Any = None) -> Tuple[str, str, Dict[str, Any]]:
    name, profile = apply_profile_env(cfg)
    kind = str(profile.get("kind") or "anthropic").lower()
    max_tokens = int(cfg.get("max_tokens", 2000))
    temperature = float(cfg.get("temperature", 0))
    timeout = float(cfg.get("timeout", 120))
    if kind == "doubao_cdp":
        # 豆包桌面版：纯文字后台发送，不调用任何其它模型。
        from doubao_bot.chat import ask as doubao_ask, parse_options_from_text
        endpoint = str(profile.get("endpoint") or "http://127.0.0.1:9222")
        options = parse_options_from_text(prompt)
        result = doubao_ask(
            prompt, options=options, endpoint=endpoint, timeout=timeout,
            new_chat=bool(profile.get("new_chat", False)),
            style="plain",
            allowed=list(options) if options else None,
            conversation_title=str(profile.get("conversation_title") or ""),
            conversation_id=str(profile.get("conversation_id") or ""),
            require_conversation=bool(profile.get("require_conversation", False)),
        )
        answer = "".join(result.letters) or (result.judgement[0] if result.judgement else "")
        raw = f"ANSWER: {answer}" if answer else result.answer_text
        meta = {
            "profile": name,
            "elapsed": result.elapsed,
            "stop_seen": result.stop_seen,
            "error": result.error,
            "endpoint": endpoint,
        }
        return raw, "doubao-desktop", meta
    if kind == "openai":
        o = {
            "base_url": str(profile.get("base_url") or ""),
            "base_url_env": str(profile.get("base_url_env") or "OPENAI_BASE_URL"),
            "api_key_env": str(profile.get("api_key_env") or "OPENAI_API_KEY"),
            "model": str(profile.get("model") or ""),
            "model_env": str(profile.get("model_env") or "OPENAI_MODEL"),
            "max_tokens": max_tokens,
            "temperature": temperature,
            "timeout": timeout,
        }
        raw, model, meta = call_openai(prompt, {"openai": o}, logger=logger)
    else:
        a = {
            "kind": "anthropic",
            "base_url": str(profile.get("base_url") or ""),
            "base_url_env": str(profile.get("base_url_env") or "ANTHROPIC_BASE_URL"),
            "api_key_env": str(profile.get("api_key_env") or "ANTHROPIC_API_KEY"),
            "auth_token_env": "ANTHROPIC_AUTH_TOKEN",
            "model": str(profile.get("model") or ""),
            "model_env": str(profile.get("model_env") or "ANTHROPIC_MODEL"),
            "max_tokens": max_tokens,
            "temperature": temperature,
            "timeout": timeout,
            "save_raw_response": False,
        }
        raw, model, meta = call_anthropic(prompt, {"api": a}, logger=logger)
    meta = dict(meta or {})
    meta["profile"] = name
    return raw, model, meta
