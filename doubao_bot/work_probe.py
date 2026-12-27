# -*- coding: utf-8 -*-
"""探测「豆包工作 / 任务模式」页面（CDP 只读诊断）。

背景：doubao_bot 目前全部按「豆包对话」（/chat/<id>）写死选择器。
要在「工作」模式里跑任务（给微信 clawbot 用），先得把那个页面的目标地址、
输入框、发送/停止按钮、步骤节点的真实选择器捞出来，再写驱动代码。

这个脚本只做三件事，不发消息、不点击：
  1. 列出 9222 上所有 page target（url / title）；
  2. 对选中的 target dump 关键 DOM 指纹（输入框、发送按钮、停止按钮、
     data-testid 全集、疑似消息/步骤节点）；
  3. 输出正文尾部文本，方便判断「任务结束」长什么样。

用法（豆包需带 --remote-debugging-port=9222 启动）：
    python -m doubao_bot.work_probe                     # 只列 target
    python -m doubao_bot.work_probe --match task        # 只看 URL/标题含 task 的页
    python -m doubao_bot.work_probe --dump --all        # 所有 page 都 dump
    python -m doubao_bot.work_probe --dump --out probe_work.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from .cdp import CDPError, Session, list_targets

JS_PROBE = r"""
(() => {
  const uniq = (arr) => Array.from(new Set(arr)).filter(Boolean);
  const txt = (el) => ((el && el.innerText) || '').replace(/\s+/g, ' ').trim();

  const editables = uniq(Array.from(document.querySelectorAll(
    'div[contenteditable="true"], textarea, [data-testid*="input" i] [contenteditable="true"]'
  )).map(e => {
    const id = e.getAttribute('data-testid') || '';
    const cls = String(e.className || '').slice(0, 80);
    return [e.tagName.toLowerCase(), id, cls].filter(Boolean).join('|');
  }));

  const buttons = Array.from(document.querySelectorAll('button, [role="button"]'))
    .map(b => ({
      tid: b.getAttribute('data-testid') || '',
      aria: b.getAttribute('aria-label') || '',
      text: txt(b).slice(0, 20),
      disabled: !!b.disabled,
      cls: String(b.className || '').slice(0, 60)
    }))
    .filter(b => b.tid || b.aria || b.text)
    .slice(0, 200);

  const testids = uniq(Array.from(document.querySelectorAll('[data-testid]'))
    .map(e => e.getAttribute('data-testid'))).slice(0, 400);

  const nodesSel = [
    '[data-message-role]', '[data-testid*="message" i]', '[data-testid*="step" i]',
    '[data-testid*="task" i]', '[class*="message" i]', '[class*="step" i]',
    '[class*="task" i]', '[class*="artifact" i]', '[class*="result" i]'
  ].join(',');
  const nodes = [];
  for (const el of document.querySelectorAll(nodesSel)) {
    const t = txt(el);
    if (!t) continue;
    nodes.push({
      tid: el.getAttribute('data-testid') || '',
      role: el.getAttribute('data-message-role') || '',
      cls: String(el.className || '').slice(0, 100),
      len: t.length,
      text: t.slice(0, 200)
    });
    if (nodes.length >= 80) break;
  }

  const body = (document.body && document.body.innerText) || '';
  return {
    url: location.href,
    title: document.title,
    ready: document.readyState,
    editables: editables,
    buttons: buttons,
    testids: testids,
    nodes: nodes,
    bodyLen: body.length,
    bodyTail: body.slice(-8000)
  };
})()
"""


def _pages(endpoint: str) -> List[Dict[str, Any]]:
    try:
        targets = list_targets(endpoint)
    except CDPError as exc:
        raise SystemExit(f"连不上 {endpoint}：{exc}\n"
                         "先把豆包用调试端口拉起来（restart_doubao_debug.bat）")
    return [t for t in targets if t.get("type") == "page" and t.get("webSocketDebuggerUrl")]


def _match(pages: List[Dict[str, Any]], keyword: str) -> List[Dict[str, Any]]:
    if not keyword:
        return pages
    kw = keyword.lower()
    hit = [p for p in pages
           if kw in str(p.get("url") or "").lower() or kw in str(p.get("title") or "").lower()]
    return hit or pages


def _print_list(pages: List[Dict[str, Any]]) -> None:
    print(f"共 {len(pages)} 个 page target：")
    for i, p in enumerate(pages):
        print(f"  [{i}] {p.get('title') or '(无标题)'}")
        print(f"      {p.get('url')}")


def _dump(page: Dict[str, Any]) -> Dict[str, Any]:
    with Session(str(page["webSocketDebuggerUrl"]), timeout=20.0) as s:
        data = s.eval(JS_PROBE) or {}
    data["targetUrl"] = page.get("url")
    data["targetTitle"] = page.get("title")
    return data


def _print_dump(d: Dict[str, Any]) -> None:
    print("=" * 70)
    print("URL  :", d.get("url"))
    print("标题 :", d.get("title"))
    print("输入框候选:", json.dumps(d.get("editables"), ensure_ascii=False))
    print("data-testid 全集:")
    print("  " + json.dumps(d.get("testids"), ensure_ascii=False))
    print("按钮（前 60 个）:")
    for b in (d.get("buttons") or [])[:60]:
        print(f"  tid={b['tid']!r} aria={b['aria']!r} text={b['text']!r} disabled={b['disabled']}")
    print("疑似消息/步骤节点（前 20 个）:")
    for n in (d.get("nodes") or [])[:20]:
        print(f"  tid={n['tid']!r} role={n['role']!r} cls={n['cls'][:50]!r} len={n['len']}")
        print(f"      {n['text'][:120]}")
    print("正文长度:", d.get("bodyLen"))
    print("正文尾部 1500 字:")
    print((d.get("bodyTail") or "")[-1500:])


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="豆包工作模式页面探测器（只读）")
    ap.add_argument("--endpoint", default="http://127.0.0.1:9222")
    ap.add_argument("--match", default="", help="只处理 URL/标题含该关键词的页面")
    ap.add_argument("--dump", action="store_true", help="dump DOM 指纹")
    ap.add_argument("--all", action="store_true", help="dump 所有匹配到的页面（默认只 dump 第一个）")
    ap.add_argument("--out", default="", help="把结果写成 JSON 文件")
    args = ap.parse_args(argv)

    pages = _pages(args.endpoint)
    _print_list(pages)
    if not args.dump:
        return 0

    picked = _match(pages, args.match)
    if not picked:
        print("没有匹配的页面")
        return 1
    if not args.all:
        picked = picked[:1]

    results = []
    for page in picked:
        d = _dump(page)
        results.append(d)
        _print_dump(d)

    if args.out:
        path = Path(args.out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n已写入 {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())