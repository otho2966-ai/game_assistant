# -*- coding: utf-8 -*-
"""执行引擎（ScriptExecutionThread）的行为测试。

需要 Windows + PyQt5 + 项目依赖；缺少依赖时整组跳过：
    py -3 -m unittest discover -s tests -v
"""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

try:
    import game_assistant_v2 as ga
except Exception as exc:  # PyQt5 / pywin32 / pyautogui / pandas 缺失
    ga = None
    IMPORT_ERROR = exc
else:
    IMPORT_ERROR = None

CONFIGS = [
    {'name': '老师指答案', 'file': 'teacher_reveal.py',
     'params': ['mode', 'move', 'profile', 'config_path', 'return_mode', 'rounds']},
    {'name': '输出', 'file': 'output.py', 'params': ['文本']},
    {'name': '延迟', 'file': 'delay.py', 'params': ['seconds']},
    {'name': '写入文件', 'file': 'write_file.py', 'params': ['path', 'text', 'mode']},
    {'name': '设定变量', 'file': '', 'params': ['赋值']},
    {'name': 'if开始', 'file': '', 'params': ['条件']},
    {'name': '否则', 'file': '', 'params': []},
    {'name': 'if结束', 'file': '', 'params': []},
    {'name': 'for开始', 'file': '', 'params': ['循环次数']},
    {'name': 'for结束', 'file': '', 'params': []},
    {'name': 'while开始', 'file': '', 'params': ['条件', '最大次数']},
    {'name': 'while结束', 'file': '', 'params': []},
    {'name': 'when开始', 'file': '', 'params': ['条件', '超时秒数']},
    {'name': 'when结束', 'file': '', 'params': []},
    {'name': '跳出', 'file': '', 'params': []},
    {'name': '停止脚本', 'file': '', 'params': []},
]


class FakeSkillManager:
    def __init__(self, results=None):
        self.button_config = CONFIGS
        self.calls = []
        self.results = results or {}
        self.current_process = None

    def execute(self, skill_name, args):
        self.calls.append((skill_name, list(args)))
        return self.results.get(skill_name, (True, 'ok'))

    def cancel(self):
        pass


def row(func='', **params):
    r = {'功能': func}
    for k, v in params.items():
        r[k] = v
    return r


def run_script(rows, results=None, **kwargs):
    mgr = FakeSkillManager(results)
    t = ga.ScriptExecutionThread(rows, mgr, **kwargs)
    logs = []
    t.log_signal.connect(logs.append)
    t.run()
    return mgr, logs, t


@unittest.skipIf(ga is None, f'无法导入 game_assistant_v2: {IMPORT_ERROR}')
class ScriptExecutionThreadTest(unittest.TestCase):
    def test_reset_state_per_thread(self):
        # 每次运行使用独立变量表，不会串到下一次运行
        rows = [row('设定变量', 参数1='x=5'), row('输出', 参数1='x')]
        mgr, logs, _ = run_script(rows)
        self.assertEqual(mgr.calls, [('output', ['5'])])
        self.assertTrue(any('脚本执行完成' in line for line in logs))

    def test_start_index(self):
        rows = [row('输出', 参数1='"a"'), row('输出', 参数1='"b"'), row('输出', 参数1='"c"')]
        mgr, logs, _ = run_script(rows, start_index=1)
        self.assertEqual(mgr.calls, [('output', ['b']), ('output', ['c'])])
        self.assertTrue(any('从第 2 行开始' in line for line in logs))

    def test_stop_on_error(self):
        rows = [row('老师指答案', 参数1='screen', 参数2='yes', 参数3='deepseek'), row('输出', 参数1='"x"')]
        mgr, logs, _ = run_script(rows, results={'teacher_reveal': (False, 'boom')}, stop_on_error=True)
        self.assertEqual([c[0] for c in mgr.calls], ['teacher_reveal'])
        self.assertTrue(any('出错时停止' in line for line in logs))

    def test_continue_on_error_by_default(self):
        rows = [row('老师指答案', 参数1='screen', 参数2='yes', 参数3='deepseek'), row('输出', 参数1='"x"')]
        mgr, logs, _ = run_script(rows, results={'teacher_reveal': (False, 'boom')})
        self.assertEqual([c[0] for c in mgr.calls], ['teacher_reveal', 'output'])

    def test_unknown_function_triggers_stop_on_error(self):
        rows = [row('不存在的功能', 参数1='"x"'), row('输出', 参数1='"y"')]
        mgr, logs, _ = run_script(rows, stop_on_error=True)
        self.assertEqual(mgr.calls, [])
        self.assertTrue(any('未知功能' in line for line in logs))
        self.assertTrue(any('出错时停止' in line for line in logs))

    def test_dry_run_forces_move_no(self):
        rows = [row('老师指答案', 参数1='window', 参数2='yes', 参数3='deepseek')]
        mgr, logs, _ = run_script(rows, dry_run=True)
        self.assertEqual(mgr.calls[0][1], ['window', 'no', 'deepseek'])
        self.assertTrue(any('试运行' in line for line in logs))

    def test_dry_run_keeps_other_args(self):
        rows = [row('老师指答案', 参数1='window', 参数2='no', 参数3='deepseek'),
                row('写入文件', 参数1='"a.txt"', 参数2='"x"', 参数3='w')]
        mgr, logs, _ = run_script(rows, dry_run=True)
        self.assertEqual(mgr.calls[0][1], ['window', 'no', 'deepseek'])
        self.assertEqual(mgr.calls[1][1], ['a.txt', 'x', 'w'])
        self.assertFalse(any('move 已由 yes 改为 no' in line for line in logs))

    def test_syntax_error_blocks_execution(self):
        rows = [row('for开始', 参数1='2'), row('输出', 参数1='"x"')]
        mgr, logs, _ = run_script(rows)
        self.assertEqual(mgr.calls, [])
        self.assertTrue(any('语法错误' in line for line in logs))

    def test_loop_and_if(self):
        rows = [
            row('设定变量', 参数1='n=0'),
            row('for开始', 参数1='3'),
            row('if开始', 参数1='n == 1'),
            row('输出', 参数1='"one"'),
            row('否则'),
            row('输出', 参数1='"other"'),
            row('if结束'),
            row('for结束'),
        ]
        mgr, logs, _ = run_script(rows)
        self.assertEqual(mgr.calls, [('output', ['other'])] * 3)


if __name__ == '__main__':
    unittest.main()
