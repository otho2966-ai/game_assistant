# -*- coding: utf-8 -*-
"""豆包的手和眼睛：PowerShell、网页、系统信息、进程列表。

只做能力实现，返回 dict；被 skill_function 按钮和 doubao_bot.agent 复用。
不直接依赖豆包，可单独测试。
"""
from __future__ import annotations

import json
import subprocess
from html.parser import HTMLParser
from typing import Any, Dict, List

NL = chr(10)
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/147.0 Safari/537.36")

# 只拦截明显灾难性的命令，属于防手滑，不是安全沙箱。
DANGEROUS = ("format ", "diskpart", "shutdown", "reg delete", "rm -rf",
             "remove-item -recurse", "cipher /w", "bcdedit", "stop-computer")


def trunc(text: Any, limit: int) -> str:
    s = str(text or "")
    if len(s) <= limit:
        return s
    return s[:limit] + NL + "...（已截断，共 " + str(len(s)) + " 字符）"


def danger_hit(text: str) -> str:
    low = str(text or "").lower()
    for bad in DANGEROUS:
        if bad in low:
            return bad
    return ""


def run_powershell(command: str, timeout: int = 120) -> Dict[str, Any]:
    cmd = str(command or "").strip()
    if not cmd:
        return {"error": "command 为空"}
    bad = danger_hit(cmd)
    if bad:
        return {"error": "命令被安全策略拒绝：" + bad}
    ps = ["powershell", "-NoProfile", "-NonInteractive", "-Command",
          "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; " + cmd]
    try:
        p = subprocess.run(ps, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=int(timeout))
    except subprocess.TimeoutExpired:
        return {"error": "PowerShell 超时（" + str(timeout) + "s）"}
    except Exception as exc:
        return {"error": str(exc)}
    return {"returncode": p.returncode,
            "stdout": trunc(p.stdout, 20000),
            "stderr": trunc(p.stderr, 8000)}


class _TextExtractor(HTMLParser):
    BLOCK = ("br", "p", "div", "li", "tr", "h1", "h2", "h3", "h4", "section", "article")

    def __init__(self) -> None:
        super().__init__()
        self.parts: List[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        elif tag in self.BLOCK:
            self.parts.append(NL)

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            if self.skip > 0:
                self.skip -= 1
        elif tag in self.BLOCK:
            self.parts.append(NL)

    def handle_data(self, data):
        if self.skip == 0 and data.strip():
            self.parts.append(data)


def html_to_text(html: str) -> str:
    p = _TextExtractor()
    try:
        p.feed(str(html or ""))
    except Exception:
        pass
    text = "".join(p.parts)
    lines = [ln.strip() for ln in text.splitlines()]
    return NL.join(ln for ln in lines if ln)


def web_fetch(url: str, max_chars: int = 20000) -> Dict[str, Any]:
    url = str(url or "").strip()
    if not url:
        return {"error": "url 为空"}
    if not url.lower().startswith(("http://", "https://")):
        url = "https://" + url
    try:
        import requests
    except Exception as exc:
        return {"error": "缺少 requests：" + str(exc)}
    try:
        r = requests.get(url, timeout=20, headers={"User-Agent": UA})
    except Exception as exc:
        return {"error": "请求失败：" + str(exc)}
    ctype = str(r.headers.get("content-type") or "").lower()
    head = r.text[:500].lower()
    if "html" in ctype or "<html" in head:
        text = html_to_text(r.text)
    else:
        text = r.text
    return {"url": url, "status": r.status_code, "chars": len(text),
            "text": trunc(text, int(max_chars))}


class _BingParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.in_algo = False
        self.in_h2 = False
        self.in_a = False
        self.in_p = False
        self.buf: List[str] = []
        self.cur: Dict[str, str] = {}
        self.results: List[Dict[str, str]] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "li" and "b_algo" in (a.get("class") or ""):
            self.in_algo = True
            self.cur = {"title": "", "url": "", "snippet": ""}
            return
        if not self.in_algo:
            return
        if tag == "h2":
            self.in_h2 = True
        elif tag == "a" and self.in_h2:
            self.in_a = True
            self.buf = []
            self.cur["url"] = str(a.get("href") or "")
        elif tag == "p":
            self.in_p = True
            self.buf = []

    def handle_endtag(self, tag):
        if not self.in_algo:
            return
        if tag == "a" and self.in_a:
            self.cur["title"] = "".join(self.buf).strip()
            self.in_a = False
        elif tag == "h2":
            self.in_h2 = False
        elif tag == "p" and self.in_p:
            if not self.cur.get("snippet"):
                self.cur["snippet"] = "".join(self.buf).strip()
            self.in_p = False
        elif tag == "li":
            if self.cur and (self.cur.get("title") or self.cur.get("snippet")):
                self.results.append(self.cur)
            self.cur = {}
            self.in_algo = False

    def handle_data(self, data):
        if self.in_algo and (self.in_a or self.in_p):
            self.buf.append(data)


def _parse_bing(html: str) -> List[Dict[str, str]]:
    p = _BingParser()
    try:
        p.feed(str(html or ""))
    except Exception:
        pass
    return p.results


def web_search(query: str, max_chars: int = 8000) -> Dict[str, Any]:
    q = str(query or "").strip()
    if not q:
        return {"error": "query 为空"}
    try:
        import requests
    except Exception as exc:
        return {"error": "缺少 requests：" + str(exc)}
    headers = {"User-Agent": UA}
    for name, url, params in [("bing", "https://cn.bing.com/search", {"q": q}),
                              ("bing", "https://www.bing.com/search", {"q": q})]:
        try:
            r = requests.get(url, params=params, headers=headers, timeout=12)
        except Exception:
            continue
        if r.status_code != 200:
            continue
        results = _parse_bing(r.text)
        if results:
            lines = []
            for i, item in enumerate(results, 1):
                lines.append(str(i) + ". " + str(item.get("title") or ""))
                if item.get("url"):
                    lines.append("   " + item["url"])
                if item.get("snippet"):
                    lines.append("   " + item["snippet"])
            text = NL.join(lines)
            return {"query": q, "engine": name, "results": results[:12],
                    "text": trunc(text, int(max_chars))}
    for name, url, params in [("sogou", "https://www.sogou.com/web", {"query": q}),
                              ("baidu", "https://www.baidu.com/s", {"wd": q})]:
        try:
            r = requests.get(url, params=params, headers=headers, timeout=12)
        except Exception:
            continue
        if r.status_code == 200:
            text = html_to_text(r.text)
            return {"query": q, "engine": name,
                    "text": trunc(text, int(max_chars))}
    return {"error": "所有搜索引擎都不可用（网络受限？）"}


def _parse_json(text: str) -> Any:
    try:
        return json.loads(text)
    except Exception:
        pass
    a = text.find("{")
    b = text.rfind("}")
    if 0 <= a < b:
        try:
            return json.loads(text[a:b + 1])
        except Exception:
            return None
    return None


def system_info() -> Dict[str, Any]:
    script = NL.join([
        "$os = Get-CimInstance Win32_OperatingSystem",
        "$cs = Get-CimInstance Win32_ComputerSystem",
        "$cpu = Get-CimInstance Win32_Processor",
        "$gpu = Get-CimInstance Win32_VideoController",
        "$disk = Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3'",
        "$soft = @(Get-Package -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Name -Unique | Sort-Object)",
        "$obj = [pscustomobject]@{",
        "  computer = [pscustomobject]@{ manufacturer=$cs.Manufacturer; model=$cs.Model; ram_gb=[math]::Round($cs.TotalPhysicalMemory/1GB,1) }",
        "  os = [pscustomobject]@{ caption=$os.Caption; version=$os.Version; build=$os.BuildNumber; free_ram_gb=[math]::Round($os.FreePhysicalMemory/1MB,1) }",
        "  cpu = @($cpu | ForEach-Object { [pscustomobject]@{ name=$_.Name; cores=$_.NumberOfCores; threads=$_.NumberOfLogicalProcessors; mhz=$_.MaxClockSpeed } })",
        "  gpu = @($gpu | ForEach-Object { $_.Name })",
        "  disks = @($disk | ForEach-Object { [pscustomobject]@{ drive=$_.DeviceID; size_gb=[math]::Round($_.Size/1GB,1); free_gb=[math]::Round($_.FreeSpace/1GB,1) } })",
        "  software = @($soft | Select-Object -First 200)",
        "}",
        "$obj | ConvertTo-Json -Depth 6",
    ])
    res = run_powershell(script, timeout=120)
    if res.get("error"):
        return res
    data = _parse_json(res.get("stdout") or "")
    if data is None:
        return {"error": "系统信息解析失败", "raw": res.get("stdout"),
                "returncode": res.get("returncode")}
    return {"ok": True, "info": data}


def list_processes(top: int = 40) -> Dict[str, Any]:
    n = max(1, min(200, int(top)))
    script = ("Get-Process | Sort-Object -Descending WorkingSet64 | Select-Object -First "
              + str(n)
              + " Id,ProcessName,@{n='MB';e={[math]::Round($_.WorkingSet64/1MB,1)}},CPU"
              + " | ConvertTo-Json -Depth 3")
    res = run_powershell(script, timeout=60)
    if res.get("error"):
        return res
    data = _parse_json(res.get("stdout") or "")
    if data is None:
        return {"error": "进程信息解析失败", "raw": res.get("stdout")}
    if isinstance(data, dict):
        data = [data]
    return {"ok": True, "count": len(data), "processes": data}
