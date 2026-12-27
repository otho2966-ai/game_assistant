# game_assistant 使用说明

> 面向新实例/新机器的启动与使用文档。
> 旧版历史文档保留在 `README_v1.md`，更细的 AI 参数说明在 `AI_SKILLS.md`。

---

## 0. 这是什么

`D:\code\game_assistant` 是一个 Windows 桌面自动化工具：

- 可视化脚本编辑器（CSV 编排）
- 鼠标/键盘/窗口/截图/OCR/找图/找字
- AI 技能：`与AI对话`、`移动到选项`、`老师指答案`、`AI项目看门狗`
- 全局热键：**F9 运行脚本，F10 停止脚本**
- 附带 `answer_bot`：Chrome/WPS 屏幕答题助手

主程序是：

```text
D:\code\game_assistant\game_assistant_v2.py
```

不要启动 `game_assistant.py`，那是早期版本。

---

## 1. 快速启动

### 1.1 安装依赖

```bat
pip install PyQt5 pandas pyautogui Pillow pywin32 rapidocr-onnxruntime
```

`answer_bot` 额外需要：

```bat
pip install rapidocr-onnxruntime requests websocket-client
```

### 1.2 启动主程序

双击：

```text
D:\code\game_assistant\启动游戏辅助.bat
```

或：

```text
D:\code\game_assistant\start_game_assistant.bat
```

它会用 `pythonw` 启动，不弹控制台。

想看报错、保留控制台，双击：

```text
D:\code\game_assistant\start_game_assistant_debug.bat
```

也可以命令行：

```bat
cd /d D:\code\game_assistant
python game_assistant_v2.py
```

### 1.3 启动后检查

- 右侧功能按钮应显示 **69 个**
- 能找到 **🤖 与AI对话**、**🖱️ 移动到选项**、**🐕 AI项目看门狗**
- 运行日志显示：

```text
全局热键已启用：F9=运行脚本，F10=停止脚本
```

如果看不到新按钮，说明你启动的是旧进程：关闭窗口后重新双击 bat。

---

## 2. 脚本怎么用

### 2.1 打开已有脚本

在 **📝 脚本编辑器** 页面：

1. 点击 **打开脚本**
2. 选择 `D:\code\game_assistant` 下的 `.csv`

或者：

1. 切到 **📁 资源管理器**
2. 找到 `.csv`
3. 双击载入脚本编辑器

推荐示例：

| 文件 | 用途 |
| --- | --- |
| `teacher_answer.csv` | F9 分解版 CLI 链：豆包状态→题目OCR→写文件→运行命令问豆包→移动鼠标 |
| `teacher_answer_dry.csv` | 同上，但 `move=no`，只算坐标 |
| `teacher_answer_steps.csv` | 纯功能按钮链：题目OCR→豆包问答→移动到选项 |
| `teacher_answer_cli_steps.csv` | 默认分解版的别名 |
| `teacher_answer_oneline.csv` | 原来的单行版（豆包 `doubao_cdp`） |
| `teacher_answer_deepseek.csv` | 旧 DeepSeek 单行版备份 |
| `ai_chat_question.csv` | 与AI对话 + 移动到选项：返回 `A` 并移动到 A |
| `ai_chat_ocr_move_dry.csv` | 同上，但 `move=no`，只算坐标不移动鼠标 |
| `ai_watchdog.csv` | AI 项目看门狗 |
| `ai_periodic_check.csv` | 定期 + 条件检查 |
| `demo_script.csv` | 原始演示脚本 |
| `answer_bot_cycle_loop.csv` | 答题助手 30s 循环 |
| `answer_bot_internal_loop.csv` | 答题助手内部循环 |

> `button_config.csv` 是功能按钮目录，不是脚本，不要用“打开脚本”打开它。
> `ai_chat_config.json` 是 AI 配置，不是脚本。

### 2.2 新建脚本

1. 点击 **新建** 清空表格
2. 在右侧功能按钮区点击需要的功能，新增一行
3. 填写参数1~参数6
4. 填写“返回参数”变量名（可选）
5. 点击 **保存 / 另存为**，例如：

```text
D:\code\game_assistant\my_script.csv
```

6. 点击 **运行**（或 F9）

“与AI对话”示例：

| 列 | 值 |
| --- | --- |
| 功能 | 与AI对话 |
| 参数1 | 1.某工人...（题干 + A~D 选项） |
| 参数2 | 这道题的答案是什么？ |
| 参数3 | 只给出答案，不要任何分析 |
| 参数4 | 你是一名职业病考试答题专家 |
| 参数5 | letters |
| 参数6 | none |
| 返回参数 | answer |

再加一行：

| 列 | 值 |
| --- | --- |
| 功能 | 输出 |
| 参数1 | answer |

运行后日志：

```text
返回 answer = A
输出: A
```

### 2.3 运行和停止

- **运行脚本**：点击“运行”，或按 **F9**
- **停止脚本**：点击“停止”，或按 **F10**
- F9/F10 是全局热键，窗口不在前台也有效
- F10 会中断当前技能子进程（包括 AI 看门狗）

> `answer_bot` 的独立热键模式也注册 F9/F10。
> 不要同时运行 game_assistant 的 F9/F10 和 answer_bot 热键模式；
> 后注册的一方会失败并在日志提示。

### 2.4 编辑器辅助功能（减少填错参数、误关丢失）

![编辑器预览：参数提示条、运行选项、最近打开](docs/preview_editor.png)

打开 `启动游戏辅助.bat` 时先做环境自检（`check_env.py`），缺依赖会列出 `pip install` 命令，不会一闪而过。

**选功能、看参数提示**

- 双击『功能』列单元格 → 下拉列表直接选功能（也可以输入过滤），不用手打功能名
- 选中任意一行，表格下方提示条显示：`第 N 行 · 功能名 ｜ 参数1=xxx 参数2=xxx …` 和功能说明
- 有固定取值的参数（`mode` / `move` / `return_mode` / `output_mode` / `context` / `profile` / `action` 等）双击直接下拉选，不用记写法
- 插入功能时自动填好常用默认值：如『老师指答案』= `screen / yes / deepseek`，『写入文件』的 `mode`= `w`

**运行前检查（点运行 / 按 F9 时自动执行）**

- 错误（阻止运行并自动跳到出错行、标红）：
  - 未知功能，或功能没有配置 Python 文件
  - 某行填了参数/返回参数但没选功能
  - `if/for/while/when` 块不配对、『否则』没有对应的『if开始』、同一个 if 出现两次『否则』
- 警告（确认后仍可运行、标黄）：
  - 引号没闭合（如 `"D:\abc`）
  - 参数填多了（某功能只用前 N 个参数，多出来的会被忽略）
- 编辑单元格后旧的标色会自动清除

**运行选项（控制栏右侧，勾选状态自动记住）**

| 选项 | 作用 |
| --- | --- |
| 从选中行开始 | 从表格里高亮的那一行开始执行；选中行在 if/for/while/when 块内部时会先确认 |
| 出错时停止 | 任意一行执行失败（技能返回失败、未知功能、执行异常）立即停止，并指出第几行 |
| 试运行(不移动鼠标) | 『移动到选项』『老师指答案』『移动到题头』的 `move` 会被强制改成 `no`，只算答案/坐标；比另存一份 `*_dry.csv` 更省事 |

**不再误丢脚本**

- 窗口标题和文件名后带 `*` 表示有未保存修改；新建/打开/关闭窗口前会询问 保存 / 不保存 / 取消
- 保存成功后不再弹“保存成功”弹窗，改为日志 + 状态栏提示
- 控制栏新增 **🕘 最近打开**（最多 8 个），打开/保存对话框记住上次目录
- 资源管理器默认显示项目目录（原来固定扫描整个 D 盘）

---

## 3. AI 功能

### 3.1 与AI对话

参数：

| 参数 | 名称 | 说明 |
| --- | --- | --- |
| 参数1 | content | 题目/对话内容 |
| 参数2 | instruction | 指令，例如“这道题的答案是什么？” |
| 参数3 | constraint | 输出限制，例如“只给出答案，不要任何分析” |
| 参数4 | role | 角色/系统提示 |
| 参数5 | output_mode | `auto` / `letters` / `text` / `first_line` / `json` |
| 参数6 | context | `none` / `tree` / `project` / `changed` / 相对路径或 glob |
| 返回参数 | 变量名 | AI 回答会存进这个变量 |

输出模式：

- `letters`：只保留 A~E，返回 `A` / `AC`
- `text`：完整回答
- `first_line`：第一行
- `json`：提取并压缩 JSON
- `auto`：参数2/3 含“只给出答案/字母/不要分析”等关键词时自动用 `letters`

项目上下文：

- `none`：不附项目，答题最快最省 token
- `tree`：只附文件树
- `project`：附文件树 + 项目文本文件内容（默认上限 150000 字符）
- `changed`：附文件树 + 指定变化文件
- 也可以写相对路径/glob，例如 `skill_function/*.py`

示例：让 AI 看整个项目

```text
功能：与AI对话
参数1：请解释 game_assistant_v2.py 的脚本执行流程
参数2：根据项目代码回答
参数3：用中文分点说明
参数4：你是 Python/PyQt 代码审查员
参数5：text
参数6：project
返回参数：answer
```

### 3.2 移动到选项（把 answer 变成鼠标坐标）

按钮：**🖱️ 移动到选项**

| 参数 | 说明 |
| --- | --- |
| 1 answer | 答案字母，如 `A` / `AC`；可直接写上一行的 `answer` 变量 |
| 2 mode | `screen` / `window` / `cdp` / `config`（默认 screen） |
| 3 move | `yes` / `no`（no=只算坐标，不移动鼠标） |
| 4 return_mode | `coord` / `json` / `answer` |
| 5 config_path | answer_bot 配置文件，默认 `answer_bot/config.json` |
| 6 rounds | 多选轮数覆盖（可选） |

> 示例用 `window`：截 `answer_bot/config.json` 里配置的 Chrome 窗口。
> WPS/全屏用 `screen`，或传自定义 `config_path`（例如把 `class_contains` 改成 `XLMAIN`）。

流程：

1. 截图当前屏幕/窗口（screen/window 可切换）
2. RapidOCR 识别当前最上面的完整题目和 A~E
3. 列投影得到每个字母的屏幕坐标
4. 根据参数1的答案，选对应字母坐标
5. `move=yes` 时 `moveTo`：单选一次，多选按 rounds 轮
6. 返回坐标，例如：

```text
(A,1277,433)
```

完整流程示例：`ai_chat_question.csv`

```text
1  与AI对话    ...                     -> answer
2  移动到选项  answer window yes coord  -> pos
3  输出        answer
4  输出        pos
```

安全测试：`ai_chat_ocr_move_dry.csv`（`move=no`）

- 只算坐标，不移动鼠标
- 先确认坐标落在 A~E 的正确字母上，再把 `no` 改成 `yes`

注意：

- `移动到选项` **不调用 AI**；答案来自上一行“与AI对话”或固定值
- 屏幕/窗口里必须能看到同一道题；否则答案 A 可能对应到别的题
- 想一步完成 OCR+AI+移动，直接用 `答题助手(一轮)`（它用 `answer_bot/config.json`，
  默认本地 Qwen :12345；要 DeepSeek 需切 answer_bot 配置/环境）
- 如果 `move=no` 想自己移动，可以用：

```text
设定变量  x=pos[1]; y=pos[2]
鼠标移动  x y
```

### 3.3 老师指答案（AI判定，F9 一次完成）

按钮：**🎯 老师指答案**

**老师只按 F9；AI 判定答案；这个技能没有 `answer` 参数，不会使用老师指定的答案。**
（有 `answer` 参数的是“移动到选项”，那是分步桥，不是老师上课这条流程。）

这是给老师上课用的完整流水线。按一次 **F9**，依次完成：

1. 截图当前屏幕/窗口
2. RapidOCR 识别
3. 锁定当前最上面的完整题目，切出 A~E 选项和屏幕坐标
4. 把 OCR 出来的题目+选项交给 AI
5. 根据 AI 答案移动鼠标到对应字母

参数：

| 参数 | 说明 |
| --- | --- |
| 1 mode | `screen` / `window` / `cdp` / `config`（默认 screen） |
| 2 move | `yes` / `no`（no=只算答案/坐标，不移动鼠标） |
| 3 profile | `deepseek` / `local_qwen` / `ark`（默认 deepseek） |
| 4 config_path | answer_bot 配置文件，默认 `answer_bot/config.json` |
| 5 return_mode | `coord` / `json` / `answer` |
| 6 rounds | 多选轮数覆盖（可选） |

老师使用：

1. 打开 `teacher_answer.csv`（默认 `mode=window`，截 Chrome 窗口；WPS 把参数1改成 `screen`）
2. 讲题，学生在纸上写答案
3. 按 **F9**：自动截图 → OCR → 题目/选项坐标 → 问 AI → 鼠标移动到答案
4. 下一题继续按 F9；F10 停止

安全测试：

```text
teacher_answer_dry.csv
```

它把 `move` 设为 `no`，只输出答案和坐标，不移动鼠标。

实测日志（Chrome 窗口，move=no）：

```text
[1/5] 截图完成 ...
[2/5] OCR 完成: 132 行
[3/5] 识别题目 Q2: ... A/B/C/D ...
      A -> (1277,372) ...
[4/5] AI model=deepseek-flash[1m] -> {"answer":["A"]}
[5/5] 鼠标: moved=False dry_run=True planned A (1277,372)
RETURN:(A,1277,372)
```

注意：

- `mode=screen` 截当前屏幕；`window` 截 answer_bot 配置里的 Chrome 窗口；WPS 用 `screen` 或自定义 `config_path`
- 题目必须保持在屏幕内
- 支持横向排列/无标点选项，例如 `A2011年...B2002年... C2012年...`
- 用 `老师指答案` 时，AI 看到的是 OCR 出来的当前题目，**不会出现“AI 答案对应错题”的问题**
- 和“与AI对话 + 移动到选项”的区别：后者是先对粘贴文本问 AI，再用屏幕 OCR 找坐标；老师上课推荐直接用 `老师指答案`

### 3.4 AI 配置

文件：

```text
D:\code\game_assistant\ai_chat_config.json
```

默认 profile 是 `deepseek`：

- 从 `D:\code\claude-code-combined\claude-code-deepseek4-with-skills.bat`
  读取 `ANTHROPIC_BASE_URL`、`DEFAULT_MODEL`、`ANTHROPIC_API_KEY`
- 直接调用 DeepSeek 的 Anthropic 兼容端点
- key 只进入技能进程环境，不写配置、不打印

其他 profile：

- `local_qwen`：OpenAI 兼容 `http://localhost:12345/v1`
  - 需要先启动 LM Studio 或其它本地服务
  - **1234 在本机 Windows 排除范围 `1192~1291` 内，不能用**
- `ark`：豆包/火山方舟
  - 需要 `ARK_API_KEY` + 推理接入点 ID

切换方式：

```text
改 ai_chat_config.json 的 "profile"
或设置环境变量 AI_CHAT_PROFILE=local_qwen
```

### 3.5 AI项目看门狗

按钮：**🐕 AI项目看门狗**

参数：

| 参数 | 说明 | 默认 |
| --- | --- | --- |
| 1 | 监控目录 | `D:\code\game_assistant` |
| 2 | 检查间隔秒数 | 60 |
| 3 | 审核提示词 | 检查错误/参数不匹配/路径问题 |
| 4 | 最多检查轮数 | 6 |
| 5 | 上下文模式 | `changed` |
| 6 | 输出模式 | `first_line` |

行为：

1. 首次运行建立文件快照，做一次项目审查
2. 之后每 60s 检查文件 mtime/size
3. **没有变化就不调用 AI**
4. 有变化时先检查变化 `.py` 的语法，再把变化文件交给 AI
5. 正常要求 AI 只输出 `OK`；有问题输出 `ALERT: ...`
6. 有 ALERT 会蜂鸣并写日志
7. 返回 `OK` / `ALERT: ...` / `NO_CHANGE`
8. F10 停止脚本会中断看门狗

示例脚本：

```text
ai_watchdog.csv
ai_periodic_check.csv
```

`ai_periodic_check.csv` 是“每 60s 都问一次”的版本，token 费用更高；
日常建议用 `AI项目看门狗`，只在文件变化时调用 AI。

### 3.6 本地模型建议

本机配置：

```text
GPU: RTX 4070 SUPER 12GB
RAM: 32GB
CPU: i5-14600KF
```

- **最稳**：DeepSeek `deepseek-flash[1m]`（Claude Code 那个 bat），直接 API
- 本地 7B/8B Instruct Q4/Q5：12GB 显存轻松
- 本地 14B Instruct Q4/Q5：约 8~10GB，能跑
- 32B 稠密 Q4：约 18~20GB，需要 CPU 卸载，会慢
- Qwen 35B-A3B MoE：可 GPU+CPU 混合，但 12GB 显存下速度/上下文有限

本地部署步骤：

1. LM Studio / Ollama / llama.cpp 启动 OpenAI 兼容服务，端口 **12345**
2. 把 `ai_chat_config.json` 的 `profile` 改成 `local_qwen`
3. 修改 `profiles.local_qwen.base_url` / `model` 为实际值
4. 运行游戏辅助脚本即可

---

## 4. answer_bot（Chrome/WPS 答题助手）

目录：

```text
D:\code\game_assistant\answer_bot
```

说明文档：

```text
answer_bot\README.md
```

### 4.1 启动

| 文件 | 用途 |
| --- | --- |
| `answer_bot\start_hotkey.bat` | 热键模式，本地 Qwen :12345 |
| `answer_bot\start_hotkey_debug.bat` | 热键调试模式，控制台 + dry-run |
| `answer_bot\start_hotkey_deepseek.bat` | 复用 Claude Code 的 DeepSeek 端点/key |
| `answer_bot\start_hotkey_deepseek_debug.bat` | 同上，控制台 + dry-run |

热键模式下：

- F9 = 开始新一轮（运行中按会排队）
- F10 = 暂停（API 前/鼠标移动前停止）
- 只截当前屏幕，不管最前面是 WPS 还是 Chrome
- 锁定**当前屏幕最上面的完整题目**（任意题号；滚到第 5 题就答第 5 题）
- 题目必须保持在屏幕内

### 4.2 30 秒循环

game_assistant 技能：

- `答题助手(一轮)`：执行一轮，返回距离下一个 30s 槽位的等待秒数
- `答题助手(循环)`：内部循环，OCR 模型只加载一次

示例 CSV：

```text
answer_bot_cycle_loop.csv
answer_bot_internal_loop.csv
answer_bot_dry_once.csv
```

`answer_bot_cycle_loop.csv` 使用 game_assistant 的 for 循环：

```text
for开始
答题助手(一轮)  -> wait
延迟 wait
for结束
```

超过 30s 会自动跳到下一个 30s 槽位。

### 4.3 输出

```text
answer_bot\logs\last_annotated.png    当前题目框 + A~E 圆圈
answer_bot\logs\last_result.json
answer_bot\logs\last_ocr.json
answer_bot\logs\run.log
```

先看 `last_annotated.png` 确认圆圈落点，再开 live。

> F9/F10 冲突：answer_bot 热键模式和 game_assistant 的 F9/F10 不要同时运行。

---

## 5. 关键文件

```text
game_assistant/
  game_assistant_v2.py        主程序
  启动游戏辅助.bat            启动（隐藏控制台）
  start_game_assistant.bat    同上
  start_game_assistant_debug.bat  调试启动（保留控制台）
  button_config.csv           功能按钮目录（不是脚本）
  ai_chat_config.json         AI profile / 项目上下文
  script_checks.py            运行前校验 + 参数下拉选项（纯逻辑，不依赖 PyQt）
  check_env.py                启动前依赖自检（启动 bat 会先调用）
  requirements.txt            依赖清单
  tests/                      单元测试（test_script_checks.py / test_engine.py）
  AI_SKILLS.md                 AI 详细说明
  README.md                   本文件
  README_v1.md                 旧版历史文档
  skill_function/
    ai_chat.py                 与AI对话
    move_to_option.py          移动到选项（OCR坐标 + answer）
    teacher_reveal.py          老师指答案（完整流水线）
    ai_watchdog.py             AI项目看门狗
    answer_bot_cycle.py        答题助手单轮技能
    answer_bot_loop.py         答题助手内部循环技能
    ...
  answer_bot/                  答题助手模块
  teacher_answer.csv           老师指答案完整流水线（F9）
  teacher_answer_dry.csv       同上，但不移动鼠标（安全测试）
  ai_chat_question.csv         与AI对话 + 移动到选项示例
  ai_chat_ocr_move_dry.csv     同上，但不移动鼠标（安全测试）
  ai_watchdog.csv              看门狗示例
  ai_periodic_check.csv        定期+条件示例
  answer_bot_cycle_loop.csv    30s 循环示例
  answer_bot_internal_loop.csv 内部循环示例
  answer_bot_dry_once.csv      单轮 dry-run 示例
```

---

## 6. 常见问题

| 现象 | 处理 |
| --- | --- |
| bat 窗口一闪而过 | `启动游戏辅助.bat` 会先跑 `check_env.py`，缺依赖时列出 `pip install` 命令并停住；用 `start_game_assistant_debug.bat` 看完整报错 |
| 点运行后弹“运行前检查未通过” | 按弹窗提示的行号修改被标红的『功能』单元格；错误原因同时写在运行日志里 |
| 看不到“与AI对话/移动到选项/老师指答案”按钮 | 关闭旧窗口，重新双击 `启动游戏辅助.bat`；按钮应为 69 个 |
| AI 只输出 A，不移动鼠标 | 加一行“移动到选项”，参数1=answer；先用 `ai_chat_ocr_move_dry.csv` 的 move=no 验证坐标 |
| 老师上课要一键指答案 | 打开 `teacher_answer.csv`，按 F9；先用 `teacher_answer_dry.csv` 的 move=no 测试 |
| F9/F10 没反应 | 看运行日志；若提示注册失败，可能有另一个热键进程（answer_bot 热键）在跑 |
| F9/F10 注册失败 | 先停止 answer_bot 热键模式；或关闭重复的 game_assistant 实例 |
| AI 连接被拒绝 | 默认 DeepSeek 会从 bat 读取；如果用 local_qwen，先启动 LM Studio :12345 |
| 本地 1234 连不上 | 本机 Windows 排除 `1192~1291`，把端口改成 12345 |
| AI 返回空/401 | 检查 Claude Code bat 的 key；或切换 profile |
| 打开脚本后表格不对 | 不要打开 `button_config.csv`，它是按钮目录 |
| 技能超过 600s 被中断 | game_assistant 单个技能超时 600s；看门狗默认 6 轮，长任务用 for 循环 |
| 项目上下文太贵 | 参数6 用 `none`/`tree`/`changed`，不要频繁用 `project` |

---

## 7. 给其他 AI/实例的快速检查命令

```bat
cd /d D:\code\game_assistant

:: 语法检查主程序
python -m py_compile game_assistant_v2.py

:: 检查按钮配置
python -c "import pandas as pd; d=pd.read_csv('button_config.csv',encoding='utf-8'); print(d.shape)"

:: 测试与AI对话（默认 DeepSeek；返回 A）
python skill_function\ai_chat.py "1.某工人在噪声环境下工作... A.职业性噪声聋 B.职业性听力下降 C.职业性中耳炎 D.职业性耳聋" "这道题的答案是什么？" "只给出答案，不要任何分析" "你是一名职业病考试答题专家" letters none

:: 测试 answer_bot 布局（不移动鼠标）
python -m answer_bot.main --once --dry-run --source fixed

:: 环境自检（缺依赖会给出 pip install 命令）
python check_env.py

:: 单元测试：运行前校验 + 执行引擎
python -m unittest discover -s tests -v

:: 离线回归测试
python -m unittest discover -s answer_bot/tests -v
```

注意：不要在任何日志/README 里写入真实 API key。
DeepSeek key 由 `ai_chat_config.json` 指向的 Claude Code bat 在运行时读取。

---

## 8. 依赖

```bat
pip install PyQt5 pandas pyautogui Pillow pywin32 rapidocr-onnxruntime requests websocket-client
```

如果启动报 `No module named ...`，按提示补装即可。
主程序崩溃信息会写入 `_crash.log`。

---

## 9. 豆包后台文字问答（只让豆包当 AI）

新增目录 `doubao_bot/`，说明见 `doubao_bot/README.md`。核心是：

```text
截图 -> RapidOCR（3 倍放大）-> 当前题目/选项
     -> CDP 把文字题写进豆包桌面版（后台，不切前台）
     -> 轮询读取 ANSWER: X
     -> OCR 选项坐标并移动鼠标
```

一次性准备：

```bat
D:\code\game_assistant\restart_doubao_debug.bat
```

之后：

```bat
python -m doubao_bot.cli status
python -m doubao_bot.cli ask --question "1+1等于几？A.1 B.2 C.3 D.4"
```

游戏辅助里新增 3 个按钮：

- 59 题目OCR
- 60 豆包问答
- 61 豆包状态

示例脚本：`doubao_teacher_steps.csv`（OCR -> 豆包 -> 移动）、
`doubao_text_demo.csv`（纯文字题直接问豆包）。

`teacher_answer.csv` 已拆成 7 行，方便逐行修改：

```text
豆包状态 -> 题目OCR -> 写入文件 -> 运行命令(豆包CLI) -> 移动到选项 -> 输出
```

不想走 CLI 的话用 `teacher_answer_steps.csv`（纯功能按钮：
题目OCR -> 豆包问答 -> 移动到选项）。原来的单行版在
`teacher_answer_oneline.csv`。

这套流程不调用 DeepSeek / Qwen / 其它模型，也不需要豆包 API key；
只使用 Python + 本机豆包桌面版的调试端口。

默认固定在一个专用话题 `答题专用`（`ai_chat_config.json` 的
`doubao_cdp.conversation_title` / `conversation_id`）。F9 会先切回这个话题，
不会每次新建。需要换一个干净话题时：

```bat
python -m doubao_bot.cli dedicated --title 答题专用 --new
```

---

## 10. 豆包 Agent / DSH 桥（给豆包装手和眼睛）

详细说明见：

```text
DOUBAO_AGENT_DSH.md
```

新增能力：

- `doubao_bot/agent.py`：独立豆包 Agent，带 `bash/read_file/write_file/count_lines/list_dir/see_screen` 工具；
- `doubao_bot/proxy.py`：OpenAI 兼容桥，DSH / Claude Code 可以把豆包当模型后端，
  继续使用 DSH 的 bash、文件、插件、skills、MCP；
- `doubao_bot/vision.py`：截图 + OCR，给豆包当眼睛；
- `doubao_bot/agent_config.json`：`qa`（答题专用）和 `code`（编程专用）两个话题。

快速体验：

```bat
python -m doubao_bot.cli topic --key code --title 编程专用 --new
python -m doubao_bot.agent --workspace D:/code/game_assistant --readonly "列出目录，并用 count_lines 统计 teacher_answer.md 行数"
```

接到 DSH：

```bat
start_doubao_bridge.bat
```

然后把 `dsh_doubao_profile_patch.yml` 合并到 DSH profile，或把
`dsh_doubao_settings.yaml.example` 合并到 `$DSH_HOME/settings.yaml`，
并在 DSH `.env` 里设置 `DOUBAO_BRIDGE_KEY=dummy`。

---

## 11. 豆包工作台（TAB 界面，推荐）

`game_assistant_v2.py` 新增第 4 个 TAB：

```text
🤖 豆包工作台
```

- 输入任务，豆包规划，Python 执行本地工具；
- 右侧自动分拣：解释 / 代码 / 工具-文件 / 日志；
- F8 = 切到豆包工作台并聚焦输入；
- F9/F10 仍然是运行/停止脚本；
- 可单独启动：

```bat
start_doubao_workbench.bat
```

说明见：

```text
DOUBAO_WORKBENCH.md
```

这套不需要 DSH web，也不需要 JS 前端；PyQt + Python 后端已经能读写本地文件、
长期运行、注册全局热键，并完成“豆包决策 → 本地执行 → 结果回喂 → 自动分类”。
