# -*- coding: utf-8 -*-
"""豆包调试端口检查 / 启动。

参数：
  1 action    status | launch | ensure（默认 status）
  2 endpoint  CDP 端点（默认 http://127.0.0.1:9222）
  3 exe       Doubao.exe 路径（默认 D:\\programs\\Doubao\\app\\Doubao.exe）
  4 wait      launch/ensure 等待秒数（默认 15）
  5

返回：
  status -> ok / no_port / error
  launch/ensure -> ok / started / fail

说明：launch/ensure 只会在端口不可用时启动豆包。如果豆包已经以普通方式
运行，单实例机制会让新进程直接退出；此时用 action=restart（先结束豆包再
带调试端口启动）或双击 restart_doubao_debug.bat。
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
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

from doubao_bot.cdp import endpoint_alive, list_targets, pick_chat_target


def _arg(argv, i, default=""):
    return str(argv[i]) if len(argv) > i and argv[i] is not None else default


def _launch(exe: str, endpoint: str, wait: float) -> int:
    path = Path(exe)
    if not path.exists():
        print(f"找不到豆包: {path}")
        return 2
    port = endpoint.rstrip("/").rsplit(":", 1)[-1]
    print(f"启动: {path} --remote-debugging-port={port}")
    # close_fds + DEVNULL：子进程不继承调用方的 stdout/stderr 管道，
    # 避免在“运行命令”里被豆包进程拖住导致 communicate() 不返回。
    subprocess.Popen([str(path), f"--remote-debugging-port={port}"],
                     cwd=str(path.parent), close_fds=True,
                     stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL)
    deadline = time.monotonic() + max(1.0, wait)
    while time.monotonic() < deadline:
        if endpoint_alive(endpoint, timeout=1.0):
            print("调试端口已就绪")
            return 0
        time.sleep(0.5)
    print("等待超时：如果豆包本来就在运行，请先退出豆包（或运行 restart_doubao_debug.bat）")
    return 3


def _kill_doubao() -> None:
    try:
        subprocess.run(["taskkill", "/IM", "Doubao.exe", "/F"],
                       capture_output=True, timeout=15)
    except Exception as exc:
        print(f"结束豆包进程失败（忽略）: {exc}")


def _restart(exe: str, endpoint: str, wait: float) -> int:
    """先结束豆包，再带调试端口启动（等价于 restart_doubao_debug.bat，但不阻塞管道）。"""
    path = Path(exe)
    if not path.exists():
        print(f"找不到豆包: {path}")
        return 2
    print("结束正在运行的豆包…")
    _kill_doubao()
    time.sleep(1.5)
    return _launch(exe, endpoint, wait)


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    action = (_arg(argv, 0, "status").strip() or "status").lower()
    endpoint = (_arg(argv, 1, "http://127.0.0.1:9222").strip()
                or "http://127.0.0.1:9222")
    exe = (_arg(argv, 2, r"D:\programs\Doubao\app\Doubao.exe").strip()
           or r"D:\programs\Doubao\app\Doubao.exe")
    wait_raw = _arg(argv, 3, "15").strip() or "15"
    if action in ("action", "操作"):
        action = "status"
    if endpoint in ("endpoint", "端点"):
        endpoint = "http://127.0.0.1:9222"
    if exe in ("exe", "路径"):
        exe = r"D:\programs\Doubao\app\Doubao.exe"
    try:
        wait = float(wait_raw)
    except Exception:
        wait = 15.0

    print("=" * 60)
    print("豆包调试端口检查")
    print(f"动作: {action} | 端点: {endpoint}")
    alive = endpoint_alive(endpoint)
    print(f"端口: {'可用' if alive else '不可用'}")

    # 只检查端口是否就绪（不连接聊天页）：给 if 条件做“是否已启动”的快速判断
    if action in ("port", "ping", "端口"):
        print("RETURN:" + ("ok" if alive else "no_port"))
        return 0 if alive else 1

    if action in ("restart", "重启"):
        if alive:
            print("端口已就绪，跳过重启")
            print("RETURN:ok")
            return 0
        code = _restart(exe, endpoint, wait)
        print("RETURN:" + ("started" if code == 0 else "fail"))
        return 0 if code == 0 else 1

    if action in ("launch", "ensure") and not alive:
        code = _launch(exe, endpoint, wait)
        print("RETURN:" + ("started" if code == 0 else "fail"))
        return 0 if code == 0 else 1

    if not alive:
        print("请双击 start_doubao_debug.bat，或运行 restart_doubao_debug.bat")
        print("RETURN:no_port")
        return 1

    try:
        targets = [t for t in list_targets(endpoint) if t.get("type") == "page"]
        target = pick_chat_target(endpoint)
        print(f"page target: {len(targets)} 个")
        print(f"聊天页: {target.get('title','')!r} {target.get('url','')}")
        print("RETURN:ok")
        return 0
    except Exception as exc:
        print(f"连接失败: {exc}")
        print("RETURN:error")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
