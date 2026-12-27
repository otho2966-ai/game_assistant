# -*- coding: utf-8 -*-
"""豆包工作台：PyQt5 TAB 界面（输入/输出/自动分类）。

可以直接运行：
  python -m doubao_bot.workbench

也可以嵌进 game_assistant_v2.py：
  from doubao_bot.workbench import DoubaoWorkbench
  self.tabs.addTab(DoubaoWorkbench(), "🤖 豆包工作台")

界面分三块：
  左：对话
  右上：解释 / 代码 / 工具 / 日志（自动分类）
  下：输入框 + 发送/停止

底层是 doubao_bot.agent_core.agent_loop：
  豆包决策 -> Python 执行工具 -> 结果回喂 -> final
"""
from __future__ import annotations

import html
import json
import threading
from typing import Any, Dict, Optional

from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtGui import QFont, QTextCursor
from PyQt5.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit,
                             QMessageBox, QPlainTextEdit, QPushButton, QShortcut,
                             QSplitter, QTabWidget, QTextBrowser, QTextEdit,
                             QVBoxLayout, QWidget)

from .agent_core import agent_loop, load_agent_config, resolve_route


class DoubaoAgentThread(QThread):
    """在后台跑 agent_loop，通过 event 信号把步骤/工具/结果发给 UI。"""

    event = pyqtSignal(object)

    def __init__(self, task: str, workspace: str, max_steps: int,
                 route: str, readonly: bool, parent=None):
        super().__init__(parent)
        self.task = task
        self.workspace = workspace
        self.max_steps = max_steps
        self.route = route
        self.readonly = readonly
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        try:
            result = agent_loop(
                self.task, workspace=self.workspace, max_steps=self.max_steps,
                route=self.route, readonly=self.readonly,
                logger=lambda m: None,
                on_event=self.event.emit,
                should_stop=self._stop.is_set,
            )
            self.event.emit({"kind": "done", "result": result})
        except Exception as exc:
            self.event.emit({"kind": "error", "error": str(exc)})


class DoubaoWorkbench(QWidget):
    """豆包 TAB：输入任务，自动分拣解释/代码/工具操作。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.thread: Optional[DoubaoAgentThread] = None
        self._build_ui()
        self._load_defaults()

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)

        # 顶部工具条
        top = QHBoxLayout()
        top.addWidget(QLabel("话题:"))
        self.route_combo = QComboBox()
        self.route_combo.addItem("自动", "auto")
        self.route_combo.addItem("答题专用", "qa")
        self.route_combo.addItem("编程专用", "code")
        top.addWidget(self.route_combo)

        top.addWidget(QLabel("工作区:"))
        self.workspace_edit = QLineEdit()
        self.workspace_edit.setMinimumWidth(260)
        top.addWidget(self.workspace_edit, 1)

        self.readonly_check = QCheckBox("只读（禁止 write_file）")
        top.addWidget(self.readonly_check)

        self.send_btn = QPushButton("发送")
        self.send_btn.clicked.connect(self.send_task)
        top.addWidget(self.send_btn)

        self.stop_btn = QPushButton("停止")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stop_task)
        top.addWidget(self.stop_btn)

        self.clear_btn = QPushButton("清空")
        self.clear_btn.clicked.connect(self.clear_all)
        top.addWidget(self.clear_btn)
        layout.addLayout(top)

        # 中间：左对话，右分类
        splitter = QSplitter(Qt.Horizontal)

        self.chat_view = QTextBrowser()
        self.chat_view.setOpenExternalLinks(False)
        self.chat_view.setStyleSheet("font-size: 13px;")
        splitter.addWidget(self.chat_view)

        self.class_tabs = QTabWidget()
        self.explain_view = QTextBrowser()
        self.code_view = QPlainTextEdit()
        self.code_view.setReadOnly(True)
        self.code_view.setFont(QFont("Consolas", 10))
        self.tools_view = QTextBrowser()
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setFont(QFont("Consolas", 9))
        self.class_tabs.addTab(self.explain_view, "解释")
        self.class_tabs.addTab(self.code_view, "代码")
        self.class_tabs.addTab(self.tools_view, "工具/文件")
        self.class_tabs.addTab(self.log_view, "日志")
        splitter.addWidget(self.class_tabs)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        layout.addWidget(splitter, 1)

        # 底部输入
        bottom = QHBoxLayout()
        self.input_edit = QTextEdit()
        self.input_edit.setPlaceholderText(
            "输入任务，例如：读取 teacher_answer.md，用 count_lines 统计行数；"
            "或：在 workspace 创建 hello.py 并运行。Ctrl+Enter 发送。")
        self.input_edit.setFixedHeight(90)
        bottom.addWidget(self.input_edit, 1)
        self.send_input_btn = QPushButton("发送\n(Ctrl+Enter)")
        self.send_input_btn.clicked.connect(self.send_task)
        bottom.addWidget(self.send_input_btn)
        layout.addLayout(bottom)

        self.status = QLabel("就绪")
        self.status.setStyleSheet("color:#555; padding:2px;")
        layout.addWidget(self.status)

        QShortcut("Ctrl+Return", self, activated=self.send_task)
        QShortcut("Ctrl+Enter", self, activated=self.send_task)

    def _load_defaults(self) -> None:
        try:
            cfg = load_agent_config()
            self.workspace_edit.setText(str(cfg.get("workspace") or ""))
        except Exception:
            pass

    # ------------------------------------------------------------------ 工具
    def _append_html(self, view, html_text: str) -> None:
        view.moveCursor(QTextCursor.End)
        view.insertHtml(html_text)
        view.append("")

    def _log(self, text: str) -> None:
        self.log_view.appendPlainText(text)

    def _append_chat(self, role: str, text: str, color: str = "#222") -> None:
        safe = html.escape(text).replace("\n", "<br>")
        self._append_html(self.chat_view,
                          f'<div style="color:{color}; margin:6px 0;">'
                          f'<b>{html.escape(role)}:</b><br>{safe}</div>')

    # ------------------------------------------------------------------ 发送
    def send_task(self) -> None:
        if self.thread is not None and self.thread.isRunning():
            return
        task = self.input_edit.toPlainText().strip()
        if not task:
            return
        workspace = self.workspace_edit.text().strip()
        if not workspace:
            QMessageBox.warning(self, "缺少工作区", "请填写工作区路径")
            return
        route_val = str(self.route_combo.currentData() or "auto")
        route = route_val if route_val in ("qa", "code") else resolve_route(
            [{"role": "user", "content": task}], None)
        readonly = self.readonly_check.isChecked()

        self.input_edit.clear()
        self._append_chat("你", task, "#0b5cad")
        self._log(f"任务: {task}\nroute={route} readonly={readonly} workspace={workspace}")
        self.status.setText("豆包正在思考…")
        self.send_btn.setEnabled(False)
        self.send_input_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)

        self.thread = DoubaoAgentThread(task, workspace, 15, route, readonly, self)
        self.thread.event.connect(self.on_event)
        self.thread.finished.connect(self.on_thread_finished)
        self.thread.start()

    def stop_task(self) -> None:
        if self.thread is not None:
            self.thread.stop()
            self.status.setText("正在停止（当前豆包回合结束后生效）…")

    def on_thread_finished(self) -> None:
        self.send_btn.setEnabled(True)
        self.send_input_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        if self.status.text().startswith("豆包正在思考"):
            self.status.setText("就绪")

    def clear_all(self) -> None:
        self.chat_view.clear()
        self.explain_view.clear()
        self.code_view.clear()
        self.tools_view.clear()
        self.log_view.clear()
        self.status.setText("就绪")

    # ------------------------------------------------------------------ 事件
    def on_event(self, ev: Dict[str, Any]) -> None:
        kind = str(ev.get("kind") or "")
        if kind == "step":
            self.status.setText(f"豆包思考中… 第 {ev.get('step')} 步（{ev.get('prompt_chars')} chars）")
            self._log(f"--- step {ev.get('step')} ---")
        elif kind == "decision":
            dec = ev.get("decision") or {}
            if dec.get("type") in ("tool_call", "tool_calls"):
                names = [c.get("name") for c in dec.get("calls") or []]
                self._log(f"决策: 工具调用 {names}")
            else:
                self._log("决策: final")
        elif kind == "tool_call":
            name = ev.get("name")
            args = ev.get("arguments") or {}
            self._append_html(
                self.tools_view,
                f'<div style="margin:6px 0; padding:6px; background:#f3f6fa; '
                f'border-left:4px solid #4a7bd0;">'
                f'<b>步骤 {ev.get("step")} · 调用工具 {html.escape(str(name))}</b><br>'
                f'<pre style="white-space:pre-wrap;">{html.escape(json.dumps(args, ensure_ascii=False, indent=2))}</pre>'
                f'</div>')
            self.class_tabs.setCurrentWidget(self.tools_view)
        elif kind == "tool_result":
            name = ev.get("name")
            result = str(ev.get("result") or "")
            if len(result) > 6000:
                result = result[:6000] + "\n...（已截断）"
            self._append_html(
                self.tools_view,
                f'<div style="margin:6px 0; padding:6px; background:#f7f7f7;">'
                f'<b>工具 {html.escape(str(name))} 结果</b><br>'
                f'<pre style="white-space:pre-wrap;">{html.escape(result)}</pre>'
                f'</div>')
            self._log(f"工具结果: {result[:800]}")
        elif kind == "final":
            content = str(ev.get("content") or "")
            tuples = ev.get("tuples") or []
            self._append_chat("豆包", content, "#1a6b3c")
            self._render_classification(content, tuples)
            self.status.setText(f"完成（{ev.get('steps')} 步）")
        elif kind == "error":
            err = str(ev.get("error") or "")
            self._append_chat("错误", err, "#b00020")
            self._log(f"错误: {err}")
            self.status.setText("错误")
        elif kind == "stopped":
            self._append_chat("系统", "用户停止", "#b06a00")
            self.status.setText("已停止")
        elif kind == "done":
            result = ev.get("result") or {}
            if not result.get("ok"):
                self._log(f"结束: {result.get('error')}")
                if self.status.text().startswith("豆包正在思考"):
                    self.status.setText("结束（未成功）")

    def _render_classification(self, content: str, tuples) -> None:
        if not tuples:
            self._append_html(self.explain_view,
                              f'<pre style="white-space:pre-wrap;">{html.escape(content)}</pre>')
            self.class_tabs.setCurrentWidget(self.explain_view)
            return
        has_code = False
        for part in tuples:
            if part.get("kind") == "code":
                has_code = True
                lang = part.get("language") or ""
                code = part.get("code") or ""
                self.code_view.appendPlainText(f"# ---- {lang or 'code'} ----")
                self.code_view.appendPlainText(code)
                self.code_view.appendPlainText("")
            else:
                text = part.get("text") or ""
                self._append_html(self.explain_view,
                                  f'<pre style="white-space:pre-wrap;">{html.escape(text)}</pre>')
        self.class_tabs.setCurrentWidget(self.code_view if has_code else self.explain_view)


def main() -> int:
    import sys
    from PyQt5.QtWidgets import QApplication
    app = QApplication(sys.argv)
    w = DoubaoWorkbench()
    w.setWindowTitle("豆包工作台（解释 / 代码 / 工具自动分类）")
    w.resize(1400, 900)
    w.show()
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
