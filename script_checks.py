# -*- coding: utf-8 -*-
"""脚本运行前校验 + 参数下拉选项。

不依赖 PyQt / pandas，可在无界面环境做单元测试，
game_assistant_v2.py 的编辑器和执行线程共用这里的规则。
"""

# 与 ScriptExecutionThread 的块关键字保持一致
BLOCK_START = {'if开始': 'if', 'for开始': 'for', 'while开始': 'while', 'when开始': 'when'}
BLOCK_END = {'if结束': 'if', 'for结束': 'for', 'while结束': 'while', 'when结束': 'when'}
CONTROL_NAMES = set(BLOCK_START) | set(BLOCK_END) | {'否则', '跳出', '停止脚本', '设定变量'}

QUOTE_PAIRS = {'"': '"', "'": "'", "“": "”", "‘": "’"}
PARAM_COLUMNS = ['参数1', '参数2', '参数3', '参数4', '参数5', '参数6']

# 参数下拉选项：(功能, 参数名) 优先，其次按参数名兜底
PARAM_OPTIONS_BY_FUNC = {
    ('写入文件', 'mode'): ['w', 'a'],
    ('与AI对话', 'output_mode'): ['auto', 'letters', 'text', 'first_line', 'json'],
    ('AI项目看门狗', 'output_mode'): ['auto', 'letters', 'text', 'first_line', 'json'],
    ('豆包问答', 'output_mode'): ['letters', 'tokens', 'text', 'json'],
    ('豆包状态', 'action'): ['status', 'launch', 'ensure', 'restart', 'port'],
    ('豆包Agent', 'route'): ['code', 'qa'],
    ('老师指答案', 'profile'): ['deepseek', 'local_qwen', 'ark'],
}
PARAM_OPTIONS_ANY = {
    'move': ['yes', 'no'],
    'return_mode': ['coord', 'json', 'answer'],
    'context': ['none', 'tree', 'project', 'changed'],
    'new_chat': ['yes', 'no'],
    'dry_run': ['yes', 'no'],
    'readonly': ['yes', 'no'],
    'topmost': ['1', '0'],
    'button': ['left', 'right', 'middle'],
    'mode': ['screen', 'window', 'cdp', 'config'],
}


def get_param_options(func_name, param_name):
    """返回某功能某参数的可选值列表；没有固定选项时返回 []。"""
    func_name = str(func_name or '').strip()
    param_name = str(param_name or '').strip()
    opts = PARAM_OPTIONS_BY_FUNC.get((func_name, param_name))
    if opts is None:
        opts = PARAM_OPTIONS_ANY.get(param_name)
    return list(opts) if opts else []


def _problem(row, level, message):
    return {'row': row, 'level': level, 'message': message}


def validate_script(rows, configs):
    """运行前校验。

    rows: 表格行列表，每行是 {'功能': ..., '参数1': ..., ...}
    configs: 按钮配置列表（load_button_config 的返回值），每项含 name/params/file
    返回: [{'row': 0 基行号, 'level': 'error' | 'warn', 'message': ...}]，按行号排序。
    error 会阻止运行；warn 只在确认后继续。
    """
    problems = []
    by_name = {}
    for cfg in configs or []:
        name = str(cfg.get('name', '') or '').strip()
        if name and name not in by_name:
            by_name[name] = cfg
    known = set(by_name) | CONTROL_NAMES

    stack = []          # [(kind, row_idx, func)]
    if_else = {}        # if开始行号 -> 否则行号

    for i, row in enumerate(rows):
        func = str(row.get('功能', '') or '').strip()
        raw_params = [str(row.get(pc, '') or '') for pc in PARAM_COLUMNS]
        ret = str(row.get('返回参数', '') or '').strip()

        if not func:
            if ret or any(v.strip() for v in raw_params):
                problems.append(_problem(i, 'error', '缺少功能名：这一行填了参数但没有选功能，运行时会被跳过'))
            continue

        if func not in known:
            problems.append(_problem(i, 'error', f'未知功能「{func}」：button_config.csv 里没有这个功能'))

        cfg = by_name.get(func)
        if cfg is not None and func not in CONTROL_NAMES:
            if not str(cfg.get('file', '') or '').strip():
                problems.append(_problem(i, 'error', f'功能「{func}」没有配置对应的 Python 文件'))
            else:
                names = [str(n).strip() for n in cfg.get('params', [])]
                for k in range(len(names), len(PARAM_COLUMNS)):
                    if raw_params[k].strip():
                        used = '、'.join(names) if names else '（无参数）'
                        problems.append(_problem(
                            i, 'warn',
                            f'参数{k + 1} 多余：「{func}」只使用前 {len(names)} 个参数（{used}）'))
                        break

        for k, value in enumerate(raw_params):
            s = value.strip()
            if s and s[0] in QUOTE_PAIRS:
                pair = QUOTE_PAIRS[s[0]]
                if len(s) < 2 or s[-1] != pair:
                    problems.append(_problem(
                        i, 'warn',
                        f'参数{k + 1} 的引号没有闭合：{s[:24]}（会被当成变量名，可能取到空值）'))

        if func in BLOCK_START:
            stack.append((BLOCK_START[func], i, func))
        elif func == '否则':
            if not stack or stack[-1][0] != 'if':
                problems.append(_problem(i, 'error', '「否则」没有对应的「if开始」'))
            elif stack[-1][1] in if_else:
                problems.append(_problem(i, 'error', '同一个 if 里出现了两次「否则」'))
            else:
                if_else[stack[-1][1]] = i
        elif func in BLOCK_END:
            kind = BLOCK_END[func]
            if not stack or stack[-1][0] != kind:
                problems.append(_problem(i, 'error', f'「{func}」没有对应的「{kind}开始」'))
            else:
                stack.pop()

    for kind, idx, func in stack:
        problems.append(_problem(idx, 'error', f'「{func}」缺少对应的「{kind}结束」'))

    problems.sort(key=lambda p: (p['row'], 0 if p['level'] == 'error' else 1))
    return problems


def block_depth(rows):
    """返回每一行所处的块嵌套深度：顶层为 0，if/for/while/when 内部 >= 1。

    用于提示“从选中行开始”时选中行是否位于块内部。
    """
    depths = []
    stack = []
    for row in rows:
        func = str(row.get('功能', '') or '').strip()
        if func in BLOCK_START:
            depths.append(len(stack))
            stack.append(func)
        elif func == '否则':
            depths.append(len(stack))
        elif func in BLOCK_END:
            if stack:
                stack.pop()
            depths.append(len(stack))
        else:
            depths.append(len(stack))
    return depths


def find_skill_for_dry_run(configs, func_name):
    """返回功能对应的参数名列表（用于试运行模式把 move 改成 no）。"""
    for cfg in configs or []:
        if str(cfg.get('name', '') or '').strip() == str(func_name or '').strip():
            return [str(n).strip() for n in cfg.get('params', [])]
    return []


def apply_dry_run(params, args):
    """试运行：把 move=yes 改成 move=no，返回 (新参数列表, 是否修改)。"""
    args = list(args)
    changed = False
    for i, name in enumerate(params or []):
        if name == 'move' and i < len(args) and str(args[i]).strip().lower() == 'yes':
            args[i] = 'no'
            changed = True
    return args, changed
