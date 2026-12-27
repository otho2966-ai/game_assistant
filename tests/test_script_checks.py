# -*- coding: utf-8 -*-
"""script_checks 的单元测试：python -m unittest discover -s tests -v"""

import csv
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import script_checks as sc  # noqa: E402

CONFIGS = [
    {'name': '截图', 'params': ['save_path', 'x', 'y', 'width', 'height'], 'file': 'screenshot.py'},
    {'name': '老师指答案', 'params': ['mode', 'move', 'profile', 'config_path', 'return_mode', 'rounds'], 'file': 'teacher_reveal.py'},
    {'name': '写入文件', 'params': ['path', 'text', 'mode'], 'file': 'write_file.py'},
    {'name': '延迟', 'params': ['seconds'], 'file': 'delay.py'},
    {'name': '输出', 'params': ['文本'], 'file': 'output.py'},
    {'name': '坏功能', 'params': [], 'file': ''},
]


def row(func='', **params):
    r = {'功能': func}
    for k, v in params.items():
        r[k] = v
    return r


class ValidateScriptTest(unittest.TestCase):
    def test_empty_and_blank_rows_are_ok(self):
        self.assertEqual(sc.validate_script([], CONFIGS), [])
        self.assertEqual(sc.validate_script([row(), {'功能': '', '说明': '备注'}], CONFIGS), [])

    def test_valid_script(self):
        rows = [
            row('if开始', 参数1='x=1'),
            row('截图', 参数1='"a.png"', 参数2='0', 参数3='0'),
            row('否则'),
            row('输出', 参数1='"no"'),
            row('if结束'),
            row('老师指答案', 参数1='window', 参数2='no', 参数3='deepseek'),
            row('for开始', 参数1='2'),
            row('延迟', 参数1='0.1'),
            row('for结束'),
        ]
        self.assertEqual(sc.validate_script(rows, CONFIGS), [])

    def test_unknown_function(self):
        p = sc.validate_script([row('不存在的功能', 参数1='1')], CONFIGS)
        self.assertEqual(len(p), 1)
        self.assertEqual(p[0]['row'], 0)
        self.assertEqual(p[0]['level'], 'error')
        self.assertIn('未知功能', p[0]['message'])

    def test_missing_function_with_params(self):
        p = sc.validate_script([row(参数1='123')], CONFIGS)
        self.assertEqual([x['level'] for x in p], ['error'])
        self.assertIn('缺少功能名', p[0]['message'])

    def test_skill_without_python_file(self):
        p = sc.validate_script([row('坏功能', 参数1='1')], CONFIGS)
        self.assertTrue(any('Python 文件' in x['message'] for x in p))

    def test_block_pairing(self):
        p = sc.validate_script([row('for开始', 参数1='2'), row('延迟', 参数1='1')], CONFIGS)
        self.assertEqual(len(p), 1)
        self.assertIn('缺少对应的「for结束」', p[0]['message'])

        p = sc.validate_script([row('延迟', 参数1='1'), row('for结束')], CONFIGS)
        self.assertEqual(len(p), 1)
        self.assertIn('没有对应的「for开始」', p[0]['message'])

        p = sc.validate_script([row('if开始', 参数1='x=1'), row('for结束')], CONFIGS)
        self.assertTrue(any('没有对应的「for开始」' in x['message'] for x in p))

    def test_else_requires_if(self):
        p = sc.validate_script([row('否则'), row('if结束')], CONFIGS)
        self.assertTrue(any('「否则」没有对应的「if开始」' in x['message'] for x in p))

    def test_duplicate_else(self):
        rows = [row('if开始', 参数1='x=1'), row('否则'), row('否则'), row('if结束')]
        p = sc.validate_script(rows, CONFIGS)
        self.assertEqual(sum('两次「否则」' in x['message'] for x in p), 1)

    def test_extra_param_warning(self):
        p = sc.validate_script([row('写入文件', 参数1='"a.txt"', 参数2='"hi"', 参数3='w', 参数4='多余')], CONFIGS)
        self.assertEqual(len(p), 1)
        self.assertEqual(p[0]['level'], 'warn')
        self.assertIn('参数4 多余', p[0]['message'])

    def test_unclosed_quote_warning(self):
        p = sc.validate_script([row('截图', 参数1='"a.png', 参数2='0', 参数3='0')], CONFIGS)
        self.assertEqual([x['level'] for x in p], ['warn'])
        self.assertIn('引号没有闭合', p[0]['message'])

    def test_chinese_quotes_are_supported(self):
        p = sc.validate_script([row('截图', 参数1='“a.png”', 参数2='0', 参数3='0')], CONFIGS)
        self.assertEqual(p, [])

    def test_problems_sorted_by_row(self):
        rows = [row('不存在A'), row('if开始', 参数1='1'), row('不存在B'), row('延迟', 参数1='1')]
        p = sc.validate_script(rows, CONFIGS)
        self.assertEqual([x['row'] for x in p], sorted(x['row'] for x in p))
        self.assertEqual(p[0]['row'], 0)


class BlockDepthTest(unittest.TestCase):
    def test_depth(self):
        rows = [
            row('延迟', 参数1='1'),          # 0
            row('if开始', 参数1='1'),        # 0
            row('延迟', 参数1='1'),          # 1
            row('否则'),                     # 1
            row('for开始', 参数1='2'),       # 1
            row('延迟', 参数1='1'),          # 2
            row('for结束'),                  # 1
            row('if结束'),                   # 0
            row('延迟', 参数1='1'),          # 0
        ]
        self.assertEqual(sc.block_depth(rows), [0, 0, 1, 1, 1, 2, 1, 0, 0])


class ParamOptionsTest(unittest.TestCase):
    def test_func_specific_options(self):
        self.assertEqual(sc.get_param_options('写入文件', 'mode'), ['w', 'a'])
        self.assertEqual(sc.get_param_options('老师指答案', 'profile'), ['deepseek', 'local_qwen', 'ark'])
        self.assertIn('tokens', sc.get_param_options('豆包问答', 'output_mode'))

    def test_generic_options(self):
        self.assertEqual(sc.get_param_options('移动到选项', 'move'), ['yes', 'no'])
        self.assertEqual(sc.get_param_options('老师指答案', 'mode'), ['screen', 'window', 'cdp', 'config'])
        self.assertEqual(sc.get_param_options('截图', 'save_path'), [])


class DryRunTest(unittest.TestCase):
    def test_apply_dry_run(self):
        params = ['mode', 'move', 'profile']
        args, changed = sc.apply_dry_run(params, ['window', 'yes', 'deepseek'])
        self.assertTrue(changed)
        self.assertEqual(args, ['window', 'no', 'deepseek'])

        args, changed = sc.apply_dry_run(params, ['window', 'no', 'deepseek'])
        self.assertFalse(changed)
        self.assertEqual(args, ['window', 'no', 'deepseek'])

        args, changed = sc.apply_dry_run(sc.find_skill_for_dry_run(CONFIGS, '截图'), ['a.png', '0'])
        self.assertFalse(changed)


class ProjectScriptsTest(unittest.TestCase):
    """项目里现有的示例 CSV 脚本应当全部通过 error 级校验。"""

    def test_existing_scripts_have_no_errors(self):
        cfg_path = os.path.join(ROOT, 'button_config.csv')
        if not os.path.exists(cfg_path):
            self.skipTest('button_config.csv 不存在')
        configs = []
        with open(cfg_path, encoding='utf-8-sig', errors='ignore', newline='') as fh:
            for r in csv.DictReader(fh):
                name = (r.get('按钮名称') or '').strip()
                if not name:
                    continue
                params = [(r.get(f'参数{i}') or '').strip() for i in range(1, 7)]
                configs.append({
                    'name': name,
                    'file': (r.get('Python文件') or '').strip(),
                    'params': [p for p in params if p],
                })
        self.assertGreater(len(configs), 50)

        # test_output.csv 是旧版(V1)遗留的测试产物：只有 7 列，且用了早已删除的
        # “条件判断/循环开始/循环结束”功能，本来就无法在当前版本运行，故跳过。
        legacy = {'test_output.csv'}
        checked = 0
        for fname in sorted(os.listdir(ROOT)):
            if not fname.endswith('.csv') or fname == 'button_config.csv' or fname in legacy:
                continue
            with open(os.path.join(ROOT, fname), encoding='utf-8-sig', errors='ignore', newline='') as fh:
                rows = list(csv.DictReader(fh))
            if not rows or '功能' not in rows[0]:
                continue
            checked += 1
            errors = [p for p in sc.validate_script(rows, configs) if p['level'] == 'error']
            self.assertEqual(errors, [], f'{fname} 存在校验错误: {errors}')
        self.assertGreater(checked, 5)


if __name__ == '__main__':
    unittest.main()
