# -*- coding: utf-8 -*-
"""运行系统命令(cmd) - 参数1=命令，返回输出"""

import sys
import subprocess


def run_command(command):
    command = str(command)
    if not command.strip():
        print("错误：未指定命令")
        return False
    try:
        result = subprocess.run(command, shell=True, capture_output=True,
                                text=True, encoding='utf-8', errors='ignore', timeout=300)
        out = (result.stdout or '').strip()
        err = (result.stderr or '').strip()
        print(out if out else err)
        # 把结果作为返回值输出（取第一行，避免多行影响）
        ret = out.splitlines()[0] if out else ''
        print(f"RETURN:{ret}")
        return result.returncode == 0
    except Exception as e:
        print(f"命令执行失败: {e}")
        return False


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python run_command.py <command>")
        print("示例: python run_command.py \"ipconfig\"")
        sys.exit(1)
    sys.exit(0 if run_command(sys.argv[1]) else 1)
