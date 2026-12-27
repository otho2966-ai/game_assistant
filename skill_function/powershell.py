# -*- coding: utf-8 -*-
"""PowerShell - 参数1=命令，参数2=超时秒数（可选，默认120）"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from doubao_bot.pcsense import run_powershell


def main(argv):
    cmd = argv[0] if argv else ""
    timeout = argv[1] if len(argv) > 1 and argv[1] else "120"
    if not cmd.strip():
        print("错误：参数1 PowerShell 命令为空")
        print("RETURN:")
        return 1
    res = run_powershell(cmd, int(float(timeout)))
    if res.get("error"):
        print("错误：" + str(res["error"]))
        print("RETURN:")
        return 1
    if res.get("stdout"):
        print(res["stdout"])
    if res.get("stderr"):
        print("[stderr]")
        print(res["stderr"])
    print("RETURN:ok")
    return 0 if int(res.get("returncode") or 0) == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
