# -*- coding: utf-8 -*-
"""
游戏辅助软件 - 类似按键精灵的自动化工具
支持截图、找图、识字、点击、输入等功能，可通过CSV配置脚本
"""

import sys
import os
import csv
import time
import pandas as pd
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTreeWidget, QTreeWidgetItem, QTableWidget, QTableWidgetItem,
    QPushButton, QLabel, QLineEdit, QFileDialog, QSplitter,
    QMessageBox, QTabWidget, QTextEdit, QHeaderView, QAbstractItemView,
    QDialog, QDialogButtonBox, QSpinBox, QComboBox, QCheckBox,
    QGroupBox, QFormLayout
)
from PyQt5.QtWidgets import QStyle
from PyQt5.QtCore import Qt, QTimer, pyqtSignal, QThread
from PyQt5.QtGui import QIcon, QPixmap
import pyautogui


class GameAssistantGUI(QMainWindow):
    """游戏辅助软件主界面"""
    
    def __init__(self):
        super().__init__()
        self.setWindowTitle("游戏辅助软件")
        self.setGeometry(100, 100, 1400, 900)
        
        # 初始化变量
        self.current_file = None
        self.script_running = False
        self.execution_thread = None
        
        # 创建UI
        self.create_ui()
        
    def create_ui(self):
        """创建用户界面"""
        # 主部件
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        
        # 主布局
        main_layout = QVBoxLayout(main_widget)
        
        # 创建分割器（左右分割）
        splitter = QSplitter(Qt.Horizontal)
        
        # 左侧：资源管理器
        left_panel = self.create_file_panel()
        splitter.addWidget(left_panel)
        
        # 右侧：CSV编辑器和功能按钮
        right_panel = self.create_editor_panel()
        splitter.addWidget(right_panel)
        
        # 设置分割器比例
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 3)
        
        main_layout.addWidget(splitter)
        
        # 底部：控制栏
        control_panel = self.create_control_panel()
        main_layout.addWidget(control_panel)
        
    def create_file_panel(self):
        """创建文件资源管理器面板"""
        panel = QWidget()
        layout = QVBoxLayout(panel)
        
        # 标题
        title = QLabel("资源管理器")
        title.setStyleSheet("font-weight: bold; font-size: 14px;")
        layout.addWidget(title)
        
        # 文件树
        self.file_tree = QTreeWidget()
        self.file_tree.setHeaderLabels(["文件名"])
        self.file_tree.itemDoubleClicked.connect(self.on_file_double_clicked)
        layout.addWidget(self.file_tree)
        
        # 刷新按钮
        refresh_btn = QPushButton("刷新")
        refresh_btn.clicked.connect(self.refresh_file_tree)
        layout.addWidget(refresh_btn)
        
        # 设置当前目录为D盘
        self.current_dir = "D:\\"
        self.refresh_file_tree()
        
        return panel
    
    def create_editor_panel(self):
        """创建CSV编辑器和功能按钮面板"""
        panel = QWidget()
        layout = QVBoxLayout(panel)
        
        # 功能按钮区域
        btn_group = QGroupBox("功能按钮（点击插入功能）")
        btn_layout = QVBoxLayout()
        
        # 第一行按钮
        row1_layout = QHBoxLayout()
        
        # 截图按钮
        screenshot_btn = QPushButton("📸 截图")
        screenshot_btn.clicked.connect(lambda: self.insert_function(1))
        row1_layout.addWidget(screenshot_btn)
        
        # 全屏截图按钮
        full_screenshot_btn = QPushButton("🖼️ 全屏截图")
        full_screenshot_btn.clicked.connect(lambda: self.insert_function(6))
        row1_layout.addWidget(full_screenshot_btn)
        
        # 左键点击按钮
        click_btn = QPushButton("🖱️ 左键点击")
        click_btn.clicked.connect(lambda: self.insert_function(2))
        row1_layout.addWidget(click_btn)
        
        # 输入文字按钮
        input_btn = QPushButton("⌨️ 输入文字")
        input_btn.clicked.connect(lambda: self.insert_function(7))
        row1_layout.addWidget(input_btn)
        
        btn_layout.addLayout(row1_layout)
        
        # 第二行按钮
        row2_layout = QHBoxLayout()
        
        # 识字按钮
        ocr_btn = QPushButton("🔍 识字")
        ocr_btn.clicked.connect(lambda: self.insert_function(3))
        row2_layout.addWidget(ocr_btn)
        
        # 全屏找图按钮
        find_img_btn = QPushButton("🎯 全屏找图")
        find_img_btn.clicked.connect(lambda: self.insert_function(4))
        row2_layout.addWidget(find_img_btn)
        
        # 局部找图按钮
        find_img_local_btn = QPushButton("🎯 局部找图")
        find_img_local_btn.clicked.connect(lambda: self.insert_function(5))
        row2_layout.addWidget(find_img_local_btn)
        
        # 条件判断按钮
        condition_btn = QPushButton("❓ 条件判断")
        condition_btn.clicked.connect(lambda: self.insert_function(8))
        row2_layout.addWidget(condition_btn)
        
        btn_layout.addLayout(row2_layout)
        
        # 第三行按钮
        row3_layout = QHBoxLayout()
        
        # 循环开始按钮
        loop_start_btn = QPushButton("🔄 循环开始")
        loop_start_btn.clicked.connect(lambda: self.insert_function(9))
        row3_layout.addWidget(loop_start_btn)
        
        # 循环结束按钮
        loop_end_btn = QPushButton("🔄 循环结束")
        loop_end_btn.clicked.connect(lambda: self.insert_function(10))
        row3_layout.addWidget(loop_end_btn)
        
        # 延迟按钮
        delay_btn = QPushButton("⏱️ 延迟")
        delay_btn.clicked.connect(lambda: self.insert_function(11))
        row3_layout.addWidget(delay_btn)
        
        # 删除行按钮
        delete_btn = QPushButton("🗑️ 删除行")
        delete_btn.clicked.connect(self.delete_selected_row)
        row3_layout.addWidget(delete_btn)
        
        btn_layout.addLayout(row3_layout)
        
        btn_group.setLayout(btn_layout)
        layout.addWidget(btn_group)
        
        # 表格区域
        table_label = QLabel("脚本编辑器")
        table_label.setStyleSheet("font-weight: bold; font-size: 14px;")
        layout.addWidget(table_label)
        
        # 创建表格
        self.table = QTableWidget()
        self.table.setColumnCount(8)
        self.table.setHorizontalHeaderLabels([
            "序号", "功能", "参数1", "参数2", "参数3", "参数4", "参数5", "说明"
        ])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.table)
        
        # 添加行按钮
        add_row_btn = QPushButton("➕ 添加新行")
        add_row_btn.clicked.connect(self.add_new_row)
        layout.addWidget(add_row_btn)
        
        return panel
    
    def create_control_panel(self):
        """创建控制面板"""
        panel = QWidget()
        layout = QHBoxLayout(panel)
        
        # 新建按钮
        new_btn = QPushButton("📄 新建脚本")
        new_btn.clicked.connect(self.new_script)
        layout.addWidget(new_btn)
        
        # 打开按钮
        open_btn = QPushButton("📂 打开脚本")
        open_btn.clicked.connect(self.open_script)
        layout.addWidget(open_btn)
        
        # 保存按钮
        save_btn = QPushButton("💾 保存脚本")
        save_btn.clicked.connect(self.save_script)
        layout.addWidget(save_btn)
        
        # 另存为按钮
        save_as_btn = QPushButton("💾 另存为")
        save_as_btn.clicked.connect(self.save_as_script)
        layout.addWidget(save_as_btn)
        
        # 分隔符
        layout.addStretch()
        
        # 运行按钮
        self.run_btn = QPushButton("▶️ 运行脚本")
        self.run_btn.clicked.connect(self.run_script)
        layout.addWidget(self.run_btn)
        
        # 停止按钮
        self.stop_btn = QPushButton("⏹️ 停止脚本")
        self.stop_btn.clicked.connect(self.stop_script)
        self.stop_btn.setEnabled(False)
        layout.addWidget(self.stop_btn)
        
        return panel
    
    def refresh_file_tree(self):
        """刷新文件树"""
        self.file_tree.clear()
        
        # 添加当前目录
        root_item = QTreeWidgetItem(self.file_tree, [self.current_dir])
        root_item.setExpanded(True)
        
        # 遍历目录
        try:
            for item in os.listdir(self.current_dir):
                item_path = os.path.join(self.current_dir, item)
                tree_item = QTreeWidgetItem(root_item, [item])
                tree_item.setData(0, Qt.UserRole, item_path)
                
                # 如果是目录，添加子项
                if os.path.isdir(item_path):
                    tree_item.setIcon(0, self.get_folder_icon())
                    try:
                        for sub_item in os.listdir(item_path):
                            sub_path = os.path.join(item_path, sub_item)
                            sub_tree_item = QTreeWidgetItem(tree_item, [sub_item])
                            sub_tree_item.setData(0, Qt.UserRole, sub_path)
                    except (OSError, PermissionError):
                        pass
                else:
                    tree_item.setIcon(0, self.get_file_icon(item))
        except Exception as e:
            print(f"刷新文件树错误: {e}")
    
    def get_folder_icon(self):
        """获取文件夹图标"""
        return self.style().standardIcon(getattr(QStyle, 'SP_DirIcon', 37))
    
    def get_file_icon(self, filename):
        """获取文件图标"""
        ext = os.path.splitext(filename)[1].lower()
        if ext in ['.png', '.jpg', '.jpeg', '.bmp', '.gif']:
            return self.style().standardIcon(getattr(QStyle, 'SP_FileIcon', 36))
        elif ext in ['.csv']:
            return self.style().standardIcon(getattr(QStyle, 'SP_FileIcon', 36))
        return self.style().standardIcon(getattr(QStyle, 'SP_FileIcon', 36))
    
    def on_file_double_clicked(self, item, column):
        """文件双击事件"""
        file_path = item.data(0, Qt.UserRole)
        if not file_path:
            return
        
        if os.path.isfile(file_path):
            if file_path.endswith('.csv'):
                self.load_script(file_path)
            elif file_path.lower().endswith(('.png', '.jpg', '.jpeg', '.bmp')):
                # 显示图片信息
                QMessageBox.information(self, "图片信息", f"图片路径: {file_path}")
    
    def add_new_row(self):
        """添加新行"""
        row = self.table.rowCount()
        self.table.insertRow(row)
        
        # 设置序号
        self.table.setItem(row, 0, QTableWidgetItem(str(row + 1)))
        
        # 设置其他列为空
        for col in range(1, 8):
            self.table.setItem(row, col, QTableWidgetItem(""))
    
    def delete_selected_row(self):
        """删除选中的行"""
        selected_rows = set()
        for item in self.table.selectedItems():
            selected_rows.add(item.row())
        
        if selected_rows:
            for row in sorted(selected_rows, reverse=True):
                self.table.removeRow(row)
            
            # 重新编号
            self.renumber_rows()
    
    def renumber_rows(self):
        """重新编号行"""
        for row in range(self.table.rowCount()):
            self.table.setItem(row, 0, QTableWidgetItem(str(row + 1)))
    
    def insert_function(self, func_type):
        """插入功能"""
        # 添加新行
        self.add_new_row()
        row = self.table.rowCount() - 1
        
        # 默认路径为D盘
        default_path = "D:\\"
        
        # 根据功能类型设置参数
        if func_type == 1:  # 截图
            self.table.setItem(row, 1, QTableWidgetItem("截图"))
            self.table.setItem(row, 2, QTableWidgetItem("D:\\save_path.png"))
            self.table.setItem(row, 3, QTableWidgetItem("x"))
            self.table.setItem(row, 4, QTableWidgetItem("y"))
            self.table.setItem(row, 5, QTableWidgetItem("width"))
            self.table.setItem(row, 6, QTableWidgetItem("height"))
            self.table.setItem(row, 7, QTableWidgetItem("局部截图：参数1=保存路径,参数2=x坐标,参数3=y坐标,参数4=宽度,参数5=高度"))
            
        elif func_type == 2:  # 左键点击
            self.table.setItem(row, 1, QTableWidgetItem("左键点击"))
            self.table.setItem(row, 2, QTableWidgetItem("x"))
            self.table.setItem(row, 3, QTableWidgetItem("y"))
            self.table.setItem(row, 7, QTableWidgetItem("左键点击：参数1=x坐标,参数2=y坐标"))
            
        elif func_type == 3:  # 识字
            self.table.setItem(row, 1, QTableWidgetItem("识字"))
            self.table.setItem(row, 2, QTableWidgetItem("D:\\image_path.png"))
            self.table.setItem(row, 7, QTableWidgetItem("识字：参数1=图片路径,识别图片中的文字(需OCR库)"))
            
        elif func_type == 4:  # 全屏找图
            self.table.setItem(row, 1, QTableWidgetItem("全屏找图"))
            self.table.setItem(row, 2, QTableWidgetItem("D:\\template.png"))
            self.table.setItem(row, 7, QTableWidgetItem("全屏找图：参数1=模板图片路径,在全屏范围内查找图片"))
            
        elif func_type == 5:  # 局部找图
            self.table.setItem(row, 1, QTableWidgetItem("局部找图"))
            self.table.setItem(row, 2, QTableWidgetItem("D:\\template.png"))
            self.table.setItem(row, 3, QTableWidgetItem("x"))
            self.table.setItem(row, 4, QTableWidgetItem("y"))
            self.table.setItem(row, 5, QTableWidgetItem("width"))
            self.table.setItem(row, 6, QTableWidgetItem("height"))
            self.table.setItem(row, 7, QTableWidgetItem("局部找图：参数1=模板图片,参数2=x,参数3=y,参数4=宽度,参数5=高度,在指定区域内查找"))
            
        elif func_type == 6:  # 全屏截图
            self.table.setItem(row, 1, QTableWidgetItem("全屏截图"))
            self.table.setItem(row, 2, QTableWidgetItem("D:\\save_path.png"))
            self.table.setItem(row, 7, QTableWidgetItem("全屏截图：参数1=保存路径,截取全屏并保存"))
            
        elif func_type == 7:  # 输入文字
            self.table.setItem(row, 1, QTableWidgetItem("输入文字"))
            self.table.setItem(row, 2, QTableWidgetItem("你好"))
            self.table.setItem(row, 7, QTableWidgetItem("输入文字：参数1=要输入的文字内容"))
            
        elif func_type == 8:  # 条件判断
            self.table.setItem(row, 1, QTableWidgetItem("条件判断"))
            self.table.setItem(row, 2, QTableWidgetItem("找图"))
            self.table.setItem(row, 3, QTableWidgetItem("D:\\template.png"))
            self.table.setItem(row, 4, QTableWidgetItem("跳转行号"))
            self.table.setItem(row, 7, QTableWidgetItem("条件判断：参数1=找图/识字,参数2=图片路径,参数3=满足条件跳转到的行号"))
            
        elif func_type == 9:  # 循环开始
            self.table.setItem(row, 1, QTableWidgetItem("循环开始"))
            self.table.setItem(row, 2, QTableWidgetItem("循环次数"))
            self.table.setItem(row, 7, QTableWidgetItem("循环开始：参数1=循环次数,配合循环结束使用"))
            
        elif func_type == 10:  # 循环结束
            self.table.setItem(row, 1, QTableWidgetItem("循环结束"))
            self.table.setItem(row, 2, QTableWidgetItem("循环起始行号"))
            self.table.setItem(row, 7, QTableWidgetItem("循环结束：参数1=循环开始的行号,返回到循环开始处"))
            
        elif func_type == 11:  # 延迟
            self.table.setItem(row, 1, QTableWidgetItem("延迟"))
            self.table.setItem(row, 2, QTableWidgetItem("1000"))
            self.table.setItem(row, 7, QTableWidgetItem("延迟：参数1=延迟毫秒数(1000=1秒)"))
    
    def new_script(self):
        """新建脚本"""
        self.table.setRowCount(0)
        self.current_file = None
        self.setWindowTitle("游戏辅助软件 - 未命名")
    
    def open_script(self):
        """打开脚本"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "打开脚本文件", "D:\\", "CSV文件 (*.csv)"
        )
        
        if file_path:
            self.load_script(file_path)
    
    def load_script(self, file_path):
        """加载脚本"""
        try:
            df = pd.read_csv(file_path, encoding='utf-8')
            
            self.table.setRowCount(0)
            
            for _, row in df.iterrows():
                row_num = self.table.rowCount()
                self.table.insertRow(row_num)
                
                for col in range(min(len(row), 8)):
                    self.table.setItem(row_num, col, QTableWidgetItem(str(row[col])))
            
            self.current_file = file_path
            self.setWindowTitle(f"游戏辅助软件 - {os.path.basename(file_path)}")
            
        except Exception as e:
            QMessageBox.critical(self, "错误", f"加载脚本失败: {str(e)}")
    
    def save_script(self):
        """保存脚本"""
        if self.current_file:
            self.save_to_file(self.current_file)
        else:
            self.save_as_script()
    
    def save_as_script(self):
        """另存为脚本"""
        file_path, _ = QFileDialog.getSaveFileName(
            self, "保存脚本文件", "D:\\", "CSV文件 (*.csv)"
        )
        
        if file_path:
            self.save_to_file(file_path)
    
    def save_to_file(self, file_path):
        """保存到文件"""
        try:
            data = []
            for row in range(self.table.rowCount()):
                row_data = []
                for col in range(self.table.columnCount()):
                    item = self.table.item(row, col)
                    row_data.append(item.text() if item else "")
                data.append(row_data)
            
            df = pd.DataFrame(data, columns=[
                "序号", "功能", "参数1", "参数2", "参数3", "参数4", "参数5", "说明"
            ])
            df.to_csv(file_path, index=False, encoding='utf-8-sig')
            
            self.current_file = file_path
            self.setWindowTitle(f"游戏辅助软件 - {os.path.basename(file_path)}")
            
            QMessageBox.information(self, "成功", "脚本保存成功！")
            
        except Exception as e:
            QMessageBox.critical(self, "错误", f"保存脚本失败: {str(e)}")
    
    def run_script(self):
        """运行脚本"""
        if self.table.rowCount() == 0:
            QMessageBox.warning(self, "警告", "没有可执行的脚本！")
            return
        
        self.script_running = True
        self.run_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        
        # 获取脚本数据
        script_data = []
        for row in range(self.table.rowCount()):
            row_data = {}
            for col in range(self.table.columnCount()):
                item = self.table.item(row, col)
                row_data[self.table.horizontalHeaderItem(col).text()] = item.text() if item else ""
            script_data.append(row_data)
        
        # 启动执行线程
        self.execution_thread = ScriptExecutionThread(script_data)
        self.execution_thread.log_signal.connect(self.show_log)
        self.execution_thread.finished.connect(self.on_script_finished)
        self.execution_thread.start()
    
    def stop_script(self):
        """停止脚本"""
        self.script_running = False
        if self.execution_thread:
            self.execution_thread.stop()
    
    def on_script_finished(self):
        """脚本执行完成"""
        self.run_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.script_running = False
    
    def show_log(self, message):
        """显示日志"""
        print(f"[脚本日志] {message}")


class ScriptExecutionThread(QThread):
    """脚本执行线程"""
    
    log_signal = pyqtSignal(str)
    
    def __init__(self, script_data):
        super().__init__()
        self.script_data = script_data
        self.running = True
    
    def run(self):
        """执行脚本"""
        current_row = 0
        loop_stack = {}  # 循环栈: {行号: (起始行, 剩余次数)}
        
        while self.running and current_row < len(self.script_data):
            row_data = self.script_data[current_row]
            function = row_data.get("功能", "")
            
            self.log_signal.emit(f"执行第 {current_row + 1} 行: {function}")
            
            try:
                if function == "截图":
                    self.screenshot(row_data)
                    
                elif function == "左键点击":
                    self.click(row_data)
                    
                elif function == "识字":
                    self.ocr(row_data)
                    
                elif function == "全屏找图":
                    found = self.find_image_fullscreen(row_data)
                    
                elif function == "局部找图":
                    found = self.find_image_region(row_data)
                    
                elif function == "全屏截图":
                    self.screenshot_fullscreen(row_data)
                    
                elif function == "输入文字":
                    self.input_text(row_data)
                    
                elif function == "条件判断":
                    jump_row = self.condition(row_data)
                    if jump_row is not None:
                        current_row = jump_row - 1
                        continue
                    
                elif function == "循环开始":
                    loop_times = int(row_data.get("参数1", "1"))
                    loop_stack[current_row] = loop_times
                    
                elif function == "循环结束":
                    loop_start_row = int(row_data.get("参数1", "-1"))
                    if loop_start_row in loop_stack:
                        loop_stack[loop_start_row] -= 1
                        if loop_stack[loop_start_row] > 0:
                            current_row = loop_start_row - 1
                        else:
                            del loop_stack[loop_start_row]
                    
                elif function == "延迟":
                    delay = int(row_data.get("参数1", "1000"))
                    time.sleep(delay / 1000)
                    
            except Exception as e:
                self.log_signal.emit(f"执行失败: {str(e)}")
            
            current_row += 1
        
        self.log_signal.emit("脚本执行完成")
    
    def screenshot(self, row_data):
        """截图"""
        save_path = row_data.get("参数1", "")
        x = int(row_data.get("参数2", "0"))
        y = int(row_data.get("参数3", "0"))
        width = int(row_data.get("参数4", "1920"))
        height = int(row_data.get("参数5", "1080"))
        
        # 处理路径，确保有文件扩展名
        if not save_path:
            self.log_signal.emit("错误：未指定保存路径")
            return
        
        # 处理可能的@符号（如@D:\Pictures）
        save_path = save_path.lstrip('@')
            
        # 如果是目录路径，添加默认文件名
        if os.path.isdir(save_path) or save_path.endswith('\\') or save_path.endswith('/'):
            import datetime
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            save_path = os.path.join(save_path, f"screenshot_{timestamp}.png")
        # 如果没有扩展名，添加.png
        elif not os.path.splitext(save_path)[1]:
            save_path = save_path + ".png"
        
        try:
            screenshot = pyautogui.screenshot(region=(x, y, width, height))
            screenshot.save(save_path)
            self.log_signal.emit(f"截图保存至: {save_path}")
        except Exception as e:
            self.log_signal.emit(f"截图失败: {str(e)}")
    
    def click(self, row_data):
        """点击"""
        x = int(row_data.get("参数1", "0"))
        y = int(row_data.get("参数2", "0"))
        
        pyautogui.click(x, y)
        self.log_signal.emit(f"点击坐标: ({x}, {y})")
    
    def ocr(self, row_data):
        """识字"""
        image_path = row_data.get("参数1", "")
        
        # 这里需要集成OCR库，如paddleocr
        self.log_signal.emit(f"识字功能: {image_path} (需要集成OCR库)")
    
    def find_image_fullscreen(self, row_data):
        """全屏找图"""
        template_path = row_data.get("参数1", "")
        
        location = pyautogui.locateOnScreen(template_path, confidence=0.8)
        if location:
            x, y = pyautogui.center(location)
            self.log_signal.emit(f"找到图片: ({x}, {y})")
            return True
        else:
            self.log_signal.emit(f"未找到图片: {template_path}")
            return False
    
    def find_image_region(self, row_data):
        """局部找图"""
        template_path = row_data.get("参数1", "")
        x = int(row_data.get("参数2", "0"))
        y = int(row_data.get("参数3", "0"))
        width = int(row_data.get("参数4", "1920"))
        height = int(row_data.get("参数5", "1080"))
        
        location = pyautogui.locateOnScreen(
            template_path, 
            region=(x, y, width, height),
            confidence=0.8
        )
        if location:
            x, y = pyautogui.center(location)
            self.log_signal.emit(f"在区域内找到图片: ({x}, {y})")
            return True
        else:
            self.log_signal.emit(f"在区域内未找到图片: {template_path}")
            return False
    
    def screenshot_fullscreen(self, row_data):
        """全屏截图"""
        save_path = row_data.get("参数1", "")
        
        # 处理路径，确保有文件扩展名
        if not save_path:
            self.log_signal.emit("错误：未指定保存路径")
            return
        
        # 处理可能的@符号（如@D:\Pictures）
        save_path = save_path.lstrip('@')
            
        # 如果是目录路径，添加默认文件名
        if os.path.isdir(save_path) or save_path.endswith('\\') or save_path.endswith('/'):
            import datetime
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            save_path = os.path.join(save_path, f"screenshot_{timestamp}.png")
        # 如果没有扩展名，添加.png
        elif not os.path.splitext(save_path)[1]:
            save_path = save_path + ".png"
        
        try:
            screenshot = pyautogui.screenshot()
            screenshot.save(save_path)
            self.log_signal.emit(f"全屏截图保存至: {save_path}")
        except Exception as e:
            self.log_signal.emit(f"全屏截图失败: {str(e)}")
    
    def input_text(self, row_data):
        """输入文字"""
        text = row_data.get("参数1", "")
        
        pyautogui.write(text)
        self.log_signal.emit(f"输入文字: {text}")
    
    def condition(self, row_data):
        """条件判断"""
        condition_type = row_data.get("参数1", "")
        param = row_data.get("参数2", "")
        jump_row = int(row_data.get("参数3", "-1"))
        
        if condition_type == "找图":
            found = self.find_image_fullscreen({"参数1": param})
            if found:
                self.log_signal.emit(f"条件满足，跳转到第 {jump_row} 行")
                return jump_row
        elif condition_type == "识字":
            self.log_signal.emit("识字判断 (需要集成OCR库)")
            
        return None
    
    def stop(self):
        """停止执行"""
        self.running = False


def main():
    app = QApplication(sys.argv)
    window = GameAssistantGUI()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()