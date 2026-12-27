# -*- coding: utf-8 -*-
"""启动前环境自检：缺哪个依赖就打印对应的 pip 安装命令。

用法:
    python check_env.py            # 打印检查结果，有缺失时退出码 1
    python check_env.py --quiet    # 不打印，只用退出码表示是否齐全
"""

import importlib.util
import sys

# (import 名, pip 包名)
REQUIRED = [
    ('PyQt5', 'PyQt5'),
    ('pandas', 'pandas'),
    ('pyautogui', 'pyautogui'),
    ('PIL', 'Pillow'),
    ('win32gui', 'pywin32'),
    ('win32clipboard', 'pywin32'),
    ('numpy', 'numpy'),
    ('rapidocr_onnxruntime', 'rapidocr-onnxruntime'),
]
OPTIONAL = [
    ('requests', 'requests'),        # 网页搜索/抓取
    ('websocket', 'websocket-client'),  # 豆包 CDP 相关
]


def _has(module):
    try:
        return importlib.util.find_spec(module) is not None
    except Exception:
        return False


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    quiet = '--quiet' in argv

    missing = [(m, p) for m, p in REQUIRED if not _has(m)]
    lacking_optional = [(m, p) for m, p in OPTIONAL if not _has(m)]

    if not quiet:
        print('Python:', sys.version.split()[0], '@', sys.executable)
        for m, p in REQUIRED:
            print(('  [OK]   ' if _has(m) else '  [缺失] ') + f'{p}  (import {m})')
        for m, p in OPTIONAL:
            if not _has(m):
                print(f'  [可选缺失] {p}  (import {m})')
        if missing:
            pkgs = []
            for _, p in missing:
                if p not in pkgs:
                    pkgs.append(p)
            print()
            print(f'缺少 {len(pkgs)} 个必需依赖，请先安装：')
            print('  pip install ' + ' '.join(pkgs))
        elif lacking_optional:
            pkgs = []
            for _, p in lacking_optional:
                if p not in pkgs:
                    pkgs.append(p)
            print()
            print('必需依赖齐全；可选依赖缺失（不影响启动，只影响部分功能）：')
            print('  pip install ' + ' '.join(pkgs))
        else:
            print()
            print('环境检查通过，所有依赖齐全。')

    return 1 if missing else 0


if __name__ == '__main__':
    sys.exit(main())
