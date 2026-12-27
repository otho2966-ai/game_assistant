# -*- coding: utf-8 -*-
"""
游戏辅助软件 V2 - 模块化版本 + 鼠标追踪器集成
类似按键精灵的自动化工具，支持CSV配置脚本和技能函数
包含完整的鼠标追踪器功能
"""

import sys
import os
import re
import time
import inspect
import threading
import functools
import traceback
import faulthandler
import pandas as pd
import subprocess
import ctypes
from ctypes import wintypes
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTreeWidget, QTreeWidgetItem, QTableWidget, QTableWidgetItem,
    QPushButton, QLabel, QFileDialog, QSplitter,
    QMessageBox, QHeaderView, QAbstractItemView,
    QGroupBox, QRadioButton, QTextEdit, QStatusBar, QGraphicsScene, QGraphicsPixmapItem, QGraphicsView,
    QTabWidget, QScrollArea, QGridLayout,
    QStyledItemDelegate, QComboBox, QMenu, QCheckBox
)
from PyQt5.QtCore import Qt, QTimer, pyqtSignal, QThread, QEvent, QCoreApplication, QSettings
from PyQt5.QtGui import QPixmap, QImage, QClipboard, QBrush, QColor
from PyQt5.QtWidgets import QStyle
import script_checks
import win32gui
import win32ui
import win32con
import win32api
from PIL import Image


APP_DIR = os.path.dirname(os.path.abspath(__file__))
CRASH_LOG = os.path.join(APP_DIR, '_crash.log')


def guarded(func=None, *, dialog=True):
    """装饰器：捕获槽函数异常，避免未捕获异常导致 PyQt 直接 abort（界面闪退）。

    dialog=False 时只记录日志、不弹窗（用于日志/定时器等高频回调）。
    """
    def deco(f):
        # 记录原函数可接收的位置参数个数：Qt 信号常会多传参数（如 clicked 的 checked），
        # 包装函数是 *args，PyQt 会把这些参数一并传入，需按原签名裁剪掉多余的。
        try:
            params = list(inspect.signature(f).parameters.values())
            max_positional = sum(1 for p in params
                                 if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD))
        except (TypeError, ValueError):
            max_positional = None

        @functools.wraps(f)
        def wrapper(*args, **kwargs):
            if max_positional is not None and len(args) > max_positional:
                args = args[:max_positional]
            try:
                return f(*args, **kwargs)
            except Exception:
                tb = traceback.format_exc()
                print(tb)
                try:
                    with open(CRASH_LOG, 'a', encoding='utf-8') as fh:
                        fh.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] {f.__name__} 出错:\n{tb}\n")
                except Exception:
                    pass
                if dialog:
                    try:
                        QMessageBox.critical(None, "运行错误",
                                             f"操作出错（详情已记录到 _crash.log）：\n\n{tb.splitlines()[-1]}")
                    except Exception:
                        pass
        return wrapper

    if func is None:
        return deco
    return deco(func)


# 鼠标追踪器相关函数
def image_to_pixmap(image):
    """将PIL图像转换为QPixmap"""
    if image.mode == "RGB":
        r, g, b = image.split()
        image = Image.merge("RGB", (b, g, r))
    elif image.mode == "RGBA":
        r, g, b, a = image.split()
        image = Image.merge("RGBA", (b, g, r, a))
    elif image.mode != "RGB" and image.mode != "RGBA":
        image = image.convert("RGB")
    
    data = image.tobytes("raw", "RGB")
    qimage = QImage(data, image.size[0], image.size[1], QImage.Format_RGB888)
    return QPixmap(qimage)


def get_mouse_position():
    """获取鼠标的绝对屏幕坐标"""
    point = win32gui.GetCursorPos()
    return point[0], point[1]


def get_active_window_info():
    """获取当前活动窗口信息"""
    hwnd = win32gui.GetForegroundWindow()
    if not hwnd:
        return None, None, None, None
    
    length = win32gui.GetWindowTextLength(hwnd)
    title = win32gui.GetWindowText(hwnd) if length > 0 else "未命名窗口"
    
    rect = win32gui.GetWindowRect(hwnd)
    client_rect = win32gui.GetClientRect(hwnd)
    
    return hwnd, rect, client_rect, title


def get_mouse_position_in_active_window():
    """获取鼠标在当前活动窗口客户区的相对坐标"""
    hwnd, rect, client_rect, title = get_active_window_info()
    
    if not hwnd:
        return None, None, None
    
    mouse_x, mouse_y = get_mouse_position()
    
    window_left, window_top, window_right, window_bottom = rect
    client_left, client_top, client_right, client_bottom = client_rect
    
    border_width = ((window_right - window_left) - (client_right - client_left)) // 2
    title_bar_height = (window_bottom - window_top) - (client_bottom - client_top) - border_width
    
    rel_x = mouse_x - window_left - border_width
    rel_y = mouse_y - window_top - title_bar_height
    
    return rel_x, rel_y, title


def capture_screen_area(x, y, width=200, height=200, zoom_factor=4):
    """截取屏幕指定区域并放大"""
    left = max(0, x - width // 2)
    top = max(0, y - height // 2)
    
    hdesktop = win32gui.GetDesktopWindow()
    hwndDC = win32gui.GetWindowDC(hdesktop)
    mfcDC = win32ui.CreateDCFromHandle(hwndDC)
    saveDC = mfcDC.CreateCompatibleDC()
    
    saveBitMap = win32ui.CreateBitmap()
    saveBitMap.CreateCompatibleBitmap(mfcDC, width, height)
    saveDC.SelectObject(saveBitMap)
    
    saveDC.BitBlt((0, 0), (width, height), mfcDC, (left, top), win32con.SRCCOPY)
    
    bmpinfo = saveBitMap.GetInfo()
    bmpstr = saveBitMap.GetBitmapBits(True)
    img = Image.frombuffer('RGB', (bmpinfo['bmWidth'], bmpinfo['bmHeight']), bmpstr, 'raw', 'BGRX', 0, 1)
    
    win32gui.DeleteObject(saveBitMap.GetHandle())
    saveDC.DeleteDC()
    mfcDC.DeleteDC()
    win32gui.ReleaseDC(hdesktop, hwndDC)
    
    if zoom_factor > 1:
        img = img.resize((width * zoom_factor, height * zoom_factor), Image.NEAREST)
        
        draw_x = width * zoom_factor // 2
        draw_y = height * zoom_factor // 2
        
        for i in range(img.width):
            img.putpixel((i, draw_y), (255, 0, 0))
            if draw_y + 1 < img.height:
                img.putpixel((i, draw_y + 1), (255, 0, 0))
            if draw_y - 1 >= 0:
                img.putpixel((i, draw_y - 1), (255, 0, 0))
                
        for i in range(img.height):
            img.putpixel((draw_x, i), (255, 0, 0))
            if draw_x + 1 < img.width:
                img.putpixel((draw_x + 1, i), (255, 0, 0))
            if draw_x - 1 >= 0:
                img.putpixel((draw_x - 1, i), (255, 0, 0))
    
    return img


class ClickEvent(QEvent):
    """自定义点击事件类"""
    ClickEventType = QEvent.Type(QEvent.registerEventType())
    
    def __init__(self, position, click_type):
        super().__init__(ClickEvent.ClickEventType)
        self.position = position
        self.click_type = click_type


class SkillFunction:
    """技能函数管理器"""
    
    def __init__(self, skill_dir, button_config):
        self.skill_dir = skill_dir
        self.skills = {}
        self.button_config = button_config
        self.current_process = None
        self.load_skills()

    def load_skills(self):
        """加载所有技能函数"""
        for filename in os.listdir(self.skill_dir):
            if filename.endswith('.py') and not filename.startswith('_'):
                skill_name = filename[:-3]
                skill_path = os.path.join(self.skill_dir, filename)
                self.skills[skill_name] = skill_path

    def execute(self, skill_name, args):
        """执行技能函数（使用 Popen，可被 cancel() 立即中断）"""
        if skill_name not in self.skills:
            return False, f"技能不存在: {skill_name}"

        # 强制子进程使用 UTF-8 输出，避免中文在不同控制台编码下乱码
        env = os.environ.copy()
        env['PYTHONIOENCODING'] = 'utf-8'
        env['PYTHONUTF8'] = '1'
        cmd = [sys.executable, self.skills[skill_name]] + [str(arg) for arg in args]

        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    text=True, encoding='utf-8', errors='ignore', env=env)
            self.current_process = proc
            try:
                # 放宽超时时间，避免 delay 等耗时功能被误杀（30 秒 -> 10 分钟）
                stdout, stderr = proc.communicate(timeout=600)
            except subprocess.TimeoutExpired:
                proc.kill()
                stdout, stderr = proc.communicate()
                return False, "执行超时（超过 600 秒）"
            finally:
                self.current_process = None

            if proc.returncode == 0:
                return True, (stdout or "").strip()
            # 失败时优先显示 stderr，没有则用 stdout（如“未找到图片”）
            return False, ((stderr or "").strip() or (stdout or "").strip())
        except Exception as e:
            self.current_process = None
            return False, str(e)

    def cancel(self):
        """中断当前正在执行的技能子进程"""
        proc = self.current_process
        if proc and proc.poll() is None:
            try:
                proc.kill()
            except Exception:
                pass


class _HotkeyMSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", wintypes.POINT),
    ]


class GlobalHotkeyThread(QThread):
    """全局热键：F9=运行脚本，F10=停止脚本（窗口不在前台也有效）。"""

    run_signal = pyqtSignal()
    stop_signal = pyqtSignal()
    doubao_signal = pyqtSignal()
    log_signal = pyqtSignal(str)

    VK_F8 = 0x77
    VK_F9 = 0x78
    VK_F10 = 0x79
    WM_HOTKEY = 0x0312
    MOD_NOREPEAT = 0x4000
    PM_REMOVE = 0x0001

    def __init__(self, parent=None):
        super().__init__(parent)
        self._running = True

    def run(self):
        user32 = ctypes.windll.user32
        try:
            user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int,
                                              wintypes.UINT, wintypes.UINT]
            user32.RegisterHotKey.restype = wintypes.BOOL
            user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
            user32.UnregisterHotKey.restype = wintypes.BOOL
            user32.PeekMessageW.argtypes = [ctypes.POINTER(_HotkeyMSG), wintypes.HWND,
                                            wintypes.UINT, wintypes.UINT, wintypes.UINT]
            user32.PeekMessageW.restype = wintypes.BOOL
        except Exception:
            pass

        ok8 = bool(user32.RegisterHotKey(None, 3, self.MOD_NOREPEAT, self.VK_F8))
        ok9 = bool(user32.RegisterHotKey(None, 1, self.MOD_NOREPEAT, self.VK_F9))
        ok10 = bool(user32.RegisterHotKey(None, 2, self.MOD_NOREPEAT, self.VK_F10))
        if not (ok9 and ok10):
            self.log_signal.emit(
                "⚠️ F9/F10 全局热键注册失败：可能被其他程序占用"
                "（如果 answer_bot 独立热键模式在运行，请先停止它）")
            try:
                user32.UnregisterHotKey(None, 1)
                user32.UnregisterHotKey(None, 2)
                user32.UnregisterHotKey(None, 3)
            except Exception:
                pass
            return

        hotkey_help = "F8=豆包工作台，F9=运行脚本，F10=停止脚本"
        if not ok8:
            hotkey_help = "F8 被占用；F9=运行脚本，F10=停止脚本"
        self.log_signal.emit(f"⌨️ 全局热键已启用：{hotkey_help}")
        msg = _HotkeyMSG()
        try:
            while self._running:
                if user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, self.PM_REMOVE):
                    if msg.message == self.WM_HOTKEY:
                        try:
                            hotkey_id = int(msg.wParam)
                        except Exception:
                            hotkey_id = 0
                        if hotkey_id == 1:
                            self.log_signal.emit("F9：运行脚本")
                            self.run_signal.emit()
                        elif hotkey_id == 2:
                            self.log_signal.emit("F10：停止脚本")
                            self.stop_signal.emit()
                        elif hotkey_id == 3:
                            self.log_signal.emit("F8：豆包工作台")
                            self.doubao_signal.emit()
                else:
                    time.sleep(0.05)
        finally:
            try:
                user32.UnregisterHotKey(None, 1)
                user32.UnregisterHotKey(None, 2)
                user32.UnregisterHotKey(None, 3)
            except Exception:
                pass
            self.log_signal.emit("全局热键已释放")

    def stop(self):
        self._running = False
        try:
            self.wait(2000)
        except Exception:
            pass


class FunctionDelegate(QStyledItemDelegate):
    """『功能』列的下拉编辑器：直接从 button_config.csv 的功能列表里选，避免手打错字。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.names = []

    def set_names(self, names):
        self.names = list(names)

    def createEditor(self, parent, option, index):
        combo = QComboBox(parent)
        combo.setEditable(True)
        combo.setInsertPolicy(QComboBox.NoInsert)
        combo.addItems(self.names)
        # 选中已有内容，方便直接输入筛选
        combo.lineEdit().selectAll()
        return combo

    def setEditorData(self, editor, index):
        text = str(index.data(Qt.EditRole) or '')
        editor.setCurrentText(text)

    def setModelData(self, editor, model, index):
        model.setData(index, editor.currentText().strip(), Qt.EditRole)

    def updateEditorGeometry(self, editor, option, index):
        editor.setGeometry(option.rect)


class ParamDelegate(QStyledItemDelegate):
    """参数列编辑器：该参数有固定可选值时给下拉框，否则退回普通文本编辑。"""

    def __init__(self, param_map, parent=None):
        # param_map: {功能名: {列号: 参数名}}
        super().__init__(parent)
        self.param_map = param_map or {}

    def _options(self, index):
        func = str(index.sibling(index.row(), 1).data(Qt.EditRole) or '').strip()
        name = self.param_map.get(func, {}).get(index.column(), '')
        return script_checks.get_param_options(func, name)

    def createEditor(self, parent, option, index):
        opts = self._options(index)
        if not opts:
            return super().createEditor(parent, option, index)
        combo = QComboBox(parent)
        combo.setEditable(True)
        combo.setInsertPolicy(QComboBox.NoInsert)
        combo.addItems(opts)
        return combo

    def setEditorData(self, editor, index):
        if isinstance(editor, QComboBox):
            editor.setCurrentText(str(index.data(Qt.EditRole) or ''))
        else:
            super().setEditorData(editor, index)

    def setModelData(self, editor, model, index):
        if isinstance(editor, QComboBox):
            model.setData(index, editor.currentText().strip(), Qt.EditRole)
        else:
            super().setModelData(editor, model, index)

    def updateEditorGeometry(self, editor, option, index):
        editor.setGeometry(option.rect)


class GameAssistantGUI(QMainWindow):
    """游戏辅助软件主界面 V2 - 集成鼠标追踪器"""

    # 脚本表格列定义（序号 + 功能 + 参数1~6 + 返回参数 + 说明）
    COLUMNS = ["序号", "功能", "参数1", "参数2", "参数3", "参数4", "参数5", "参数6", "返回参数", "说明"]
    PARAM_COLUMNS = ["参数1", "参数2", "参数3", "参数4", "参数5", "参数6"]
    RETURN_COLUMN = "返回参数"

    def __init__(self):
        super().__init__()
        self.setWindowTitle("游戏辅助软件 V2 + 鼠标追踪器")
        self.setGeometry(100, 100, 1600, 1000)
        
        # 初始化变量
        self.current_file = None
        self.script_running = False
        self.execution_thread = None
        self._dirty = False          # 脚本是否有未保存的修改
        self._loading = False        # 批量填充表格时屏蔽 itemChanged
        self._problem_items = []     # 运行前校验被标色的单元格
        
        # 获取技能目录
        self.skill_dir = os.path.join(os.path.dirname(__file__), 'skill_function')
        self.button_config = self.load_button_config()
        self.skill_manager = SkillFunction(self.skill_dir, self.button_config)
        
        # 鼠标追踪器状态
        self.tracking = False
        self.stop_event = threading.Event()
        self.click_positions = []
        self.global_click_listener = None
        self.pixmap_item = None
        
        # 创建UI
        self.create_ui()
        self._restore_run_options()
        
        # 初始化鼠标追踪器
        self.init_mouse_tracker()

        # 全局热键：F8=豆包工作台，F9=运行脚本，F10=停止脚本
        self.hotkey_thread = GlobalHotkeyThread(self)
        self.hotkey_thread.run_signal.connect(self.run_script)
        self.hotkey_thread.stop_signal.connect(self.stop_script)
        self.hotkey_thread.doubao_signal.connect(self.focus_doubao_tab)
        self.hotkey_thread.log_signal.connect(self.show_log)
        self.hotkey_thread.start()

    def load_button_config(self):
        """加载按钮配置CSV"""
        config_path = os.path.join(os.path.dirname(__file__), 'button_config.csv')
        try:
            df = pd.read_csv(config_path, encoding='utf-8', on_bad_lines='skip')
            config = []
            for _, row in df.iterrows():
                # 参数1~参数6 汇总为参数名列表（跳过空列）
                params = []
                for key in self.PARAM_COLUMNS:
                    value = row.get(key)
                    if pd.notna(value) and str(value).strip():
                        params.append(str(value).strip())
                config.append({
                    'name': str(row.get('按钮名称', '')) if pd.notna(row.get('按钮名称')) else '',
                    'emoji': str(row.get('Emoji图标', '')) if pd.notna(row.get('Emoji图标')) else '',
                    'id': row.get('功能ID', ''),
                    'file': str(row.get('Python文件', '')) if pd.notna(row.get('Python文件')) else '',
                    'params': params,
                    'return': str(row.get('返回参数', '')) if pd.notna(row.get('返回参数')) else '',
                    'desc': str(row.get('功能描述', '')) if pd.notna(row.get('功能描述')) else ''
                })
            print(f"成功加载 {len(config)} 个按钮配置")
            return config
        except Exception as e:
            print(f"加载按钮配置失败: {e}")
            print("使用默认配置...")
            return [
                {'name': '截图', 'emoji': '📸', 'id': 1, 'file': 'screenshot.py', 'params': ['save_path', 'x', 'y', 'width', 'height'], 'return': '路径', 'desc': '局部截图功能'},
                {'name': '左键点击', 'emoji': '🖱️', 'id': 2, 'file': 'click.py', 'params': ['x', 'y'], 'return': '', 'desc': '左键点击功能'},
                {'name': '延迟', 'emoji': '⏱️', 'id': 9, 'file': 'delay.py', 'params': ['seconds'], 'return': '', 'desc': '延迟功能'},
            ]
    
    # ---------------- 设置 / 最近文件 / 未保存标记 ----------------
    def _settings(self):
        return QSettings('GameAssistant', 'GameAssistant')

    def _recent_files(self):
        val = self._settings().value('recent_files', [])
        if isinstance(val, str):
            val = [val]
        return [str(p) for p in (val or []) if p]

    def _remember_recent(self, path):
        try:
            path = os.path.abspath(path)
            items = [p for p in self._recent_files() if os.path.normcase(p) != os.path.normcase(path)]
            items.insert(0, path)
            s = self._settings()
            s.setValue('recent_files', items[:8])
            s.setValue('last_dir', os.path.dirname(path))
        except Exception:
            pass

    def _default_dir(self):
        d = str(self._settings().value('last_dir', '') or '')
        return d if d and os.path.isdir(d) else APP_DIR

    @guarded
    def show_recent_menu(self):
        """弹出最近打开过的脚本列表"""
        menu = QMenu(self)
        files = self._recent_files()
        if not files:
            act = menu.addAction('（暂无最近文件）')
            act.setEnabled(False)
        for p in files:
            act = menu.addAction(p)
            act.triggered.connect(lambda checked=False, path=p: self.load_script(path))
        menu.exec_(self.recent_btn.mapToGlobal(self.recent_btn.rect().bottomLeft()))

    def _set_dirty(self, dirty):
        self._dirty = bool(dirty)
        self._update_title()

    def _update_title(self):
        name = os.path.basename(self.current_file) if self.current_file else '未命名'
        mark = ' *' if self._dirty else ''
        self.setWindowTitle(f"游戏辅助软件 V2 + 鼠标追踪器 - {name}{mark}")

    def _confirm_discard(self):
        """有未保存修改时询问 保存/不保存/取消，返回 True 表示可以继续。"""
        if not self._dirty:
            return True
        ret = QMessageBox.question(
            self, "未保存的修改", "当前脚本有未保存的修改，是否保存？",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
            QMessageBox.Save)
        if ret == QMessageBox.Save:
            self.save_script()
            return not self._dirty
        return ret == QMessageBox.Discard

    def _restore_run_options(self):
        s = self._settings()

        def _flag(key):
            v = s.value(key, False)
            if isinstance(v, str):
                return v.lower() in ('1', 'true', 'yes')
            return bool(v)

        self.run_from_selected_chk.setChecked(_flag('run_from_selected'))
        self.stop_on_error_chk.setChecked(_flag('stop_on_error'))
        self.dry_run_chk.setChecked(_flag('dry_run'))

    def _save_run_options(self):
        s = self._settings()
        s.setValue('run_from_selected', self.run_from_selected_chk.isChecked())
        s.setValue('stop_on_error', self.stop_on_error_chk.isChecked())
        s.setValue('dry_run', self.dry_run_chk.isChecked())

    # ---------------- 参数提示 / 校验标色 ----------------
    def _cell_text(self, row, col):
        item = self.table.item(row, col)
        return item.text().strip() if item else ''

    def _config_by_name(self, func):
        for cfg in self.button_config:
            if cfg['name'] == func:
                return cfg
        return None

    def update_param_hint(self, *_args):
        """显示当前行每个参数的含义（表格下方提示条 + 列头 tooltip）。"""
        if not hasattr(self, 'param_hint'):
            return
        for i in range(len(self.PARAM_COLUMNS)):
            hitem = self.table.horizontalHeaderItem(i + 2)
            if hitem is not None:
                hitem.setToolTip(f"参数{i + 1}")
        normal = ("color:#333; background:#f3f6fa; padding:4px 6px;"
                  " border:1px solid #d0d7e2; border-radius:3px;")
        warn = ("color:#8a4b00; background:#fff6d6; padding:4px 6px;"
                " border:1px solid #e6c76a; border-radius:3px;")

        row = self.table.currentRow()
        if row < 0 or row >= self.table.rowCount():
            self.param_hint.setStyleSheet(normal)
            self.param_hint.setText("提示：选中一行可查看该功能每个参数的含义；双击『功能』单元格可从下拉列表选择功能。")
            return
        func = self._cell_text(row, 1)
        if not func:
            self.param_hint.setStyleSheet(normal)
            self.param_hint.setText(f"第 {row + 1} 行还没有选功能：双击『功能』单元格，从下拉列表里选一个。")
            return
        cfg = self._config_by_name(func)
        if cfg is None:
            self.param_hint.setStyleSheet(warn)
            self.param_hint.setText(f"⚠️ 第 {row + 1} 行：未知功能「{func}」，button_config.csv 里没有它，运行时会报错。")
            return

        names = list(cfg.get('params', []))[:len(self.PARAM_COLUMNS)]
        mapping = []
        for i, name in enumerate(names):
            mapping.append(f"参数{i + 1}={name}")
            hitem = self.table.horizontalHeaderItem(i + 2)
            if hitem is not None:
                hitem.setToolTip(f"参数{i + 1} = {name}")
        head = f"第 {row + 1} 行 · {cfg.get('name', func)}"
        if mapping:
            head += " ｜ " + "  ".join(mapping)
        desc = cfg.get('desc', '') or ''
        self.param_hint.setStyleSheet(normal)
        self.param_hint.setText(head + ("\n" + desc if desc else ""))

    @guarded(dialog=False)
    def on_item_changed(self, item):
        """单元格被编辑：标记未保存、刷新参数提示、清掉旧的校验标色。"""
        if self._loading:
            return
        self._set_dirty(True)
        if item.row() == self.table.currentRow():
            self.update_param_hint()
        if self._problem_items:
            self._clear_problem_marks()

    def _clear_problem_marks(self):
        items = getattr(self, '_problem_items', [])
        self._problem_items = []
        prev = self._loading
        self._loading = True
        try:
            for it in items:
                try:
                    it.setBackground(QBrush())
                except RuntimeError:
                    pass  # 行已被删除
        finally:
            self._loading = prev

    def _mark_problems(self, levels):
        """按 {行号: 'error'|'warn'} 给『功能』单元格标色。"""
        self._clear_problem_marks()
        prev = self._loading
        self._loading = True
        try:
            for row, level in levels.items():
                item = self.table.item(row, 1)
                if item is None:
                    continue
                item.setBackground(QColor(255, 214, 214) if level == 'error' else QColor(255, 244, 196))
                self._problem_items.append(item)
        finally:
            self._loading = prev

    def create_ui(self):
        """创建用户界面 - 主区域为标签页：脚本编辑器 / 资源管理器 / 鼠标追踪器"""
        main_widget = QWidget()
        self.setCentralWidget(main_widget)

        main_layout = QVBoxLayout(main_widget)
        main_layout.setContentsMargins(4, 4, 4, 4)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        # 第1栏：脚本编辑器（占满整个主区域）
        self.tabs.addTab(self.create_editor_panel(), "📝 脚本编辑器")
        # 第2栏：资源管理器
        self.tabs.addTab(self.create_file_panel(), "📁 资源管理器")
        # 第3栏：鼠标追踪器
        self.tabs.addTab(self.create_mouse_tracker_panel(), "🖱️ 鼠标追踪器")
        # 第4栏：豆包工作台（解释/代码/工具自动分类）
        try:
            from doubao_bot.workbench import DoubaoWorkbench
            self.doubao_workbench = DoubaoWorkbench()
            self.tabs.addTab(self.doubao_workbench, "🤖 豆包工作台")
        except Exception as exc:
            print(f"加载豆包工作台失败: {exc}")

        main_layout.addWidget(self.tabs)

    def focus_doubao_tab(self):
        """F8：切到豆包工作台并聚焦输入框。"""
        for i in range(self.tabs.count()):
            if "豆包工作台" in self.tabs.tabText(i):
                self.tabs.setCurrentIndex(i)
                widget = self.tabs.widget(i)
                if hasattr(widget, "input_edit"):
                    widget.input_edit.setFocus()
                break

    def create_mouse_tracker_panel(self):
        """创建鼠标追踪器面板 - 完整功能"""
        panel = QWidget()
        layout = QVBoxLayout(panel)
        
        # 标题
        title = QLabel("🖱️ 鼠标追踪器")
        title.setStyleSheet("font-weight: bold; font-size: 16px; padding: 5px; background-color: #e0e0e0; border-radius: 5px;")
        layout.addWidget(title)
        
        # 坐标模式选择
        mode_group = QGroupBox("坐标模式")
        mode_layout = QHBoxLayout()
        self.screenRadio = QRadioButton("全屏坐标")
        self.screenRadio.setChecked(True)
        self.windowRadio = QRadioButton("窗口坐标")
        mode_layout.addWidget(self.screenRadio)
        mode_layout.addWidget(self.windowRadio)
        mode_layout.addStretch()
        mode_group.setLayout(mode_layout)
        layout.addWidget(mode_group)
        
        # 控制按钮
        control_layout = QHBoxLayout()
        self.toggleButton = QPushButton("开始追踪")
        self.clearButton = QPushButton("清空点击记录")
        self.copyButton = QPushButton("复制点击记录")
        control_layout.addWidget(self.toggleButton)
        control_layout.addWidget(self.clearButton)
        control_layout.addWidget(self.copyButton)
        control_layout.addStretch()
        layout.addLayout(control_layout)
        
        # 内容区域
        content_layout = QHBoxLayout()
        
        # 左侧：鼠标信息
        info_group = QGroupBox("当前鼠标信息")
        info_layout = QVBoxLayout()
        self.windowLabel = QLabel("当前窗口:")
        self.hwndLabel = QLabel("当前窗口句柄：")
        self.coordLabel = QLabel("坐标 X: 0, Y: 0")
        info_layout.addWidget(self.windowLabel)
        info_layout.addWidget(self.hwndLabel)
        info_layout.addWidget(self.coordLabel)
        self.clickText = QTextEdit()
        self.clickText.setReadOnly(True)
        info_layout.addWidget(self.clickText)
        info_group.setLayout(info_layout)
        
        # 右侧：放大镜
        graphics_group = QGroupBox("放大镜")
        graphics_layout = QVBoxLayout()
        self.graphics_scene = QGraphicsScene()
        self.graphicsView = QGraphicsView()
        self.graphicsView.setScene(self.graphics_scene)
        self.graphicsView.setMinimumSize(300, 300)
        self.graphicsView.setMaximumSize(300, 300)
        graphics_layout.addWidget(self.graphicsView)
        graphics_group.setLayout(graphics_layout)
        
        content_layout.addWidget(info_group, 2)
        content_layout.addWidget(graphics_group, 1)
        layout.addLayout(content_layout)
        
        # 状态栏
        self.trackerStatusBar = QStatusBar()
        self.trackerStatusBar.showMessage("就绪")
        layout.addWidget(self.trackerStatusBar)
        
        return panel
    
    def init_mouse_tracker(self):
        """初始化鼠标追踪器"""
        # 定时器
        self.trackerTimer = QTimer()
        self.trackerTimer.timeout.connect(self.update_tracker_display)
        
        # 连接按钮信号
        self.toggleButton.clicked.connect(self.toggle_tracking)
        self.clearButton.clicked.connect(self.clear_clicks)
        self.copyButton.clicked.connect(self.copy_clicks)
    
    @guarded
    def toggle_tracking(self):
        """切换追踪状态"""
        if not self.tracking:
            self.start_tracking()
        else:
            self.stop_tracking()
    
    def start_tracking(self):
        """开始追踪鼠标位置"""
        self.tracking = True
        self.toggleButton.setText("停止追踪")
        self.stop_event.clear()
        self.trackerStatusBar.showMessage("正在追踪鼠标位置...")
        
        # 启动全局点击监听
        self.start_global_click_listener()
        
        # 启动定时器更新显示
        self.trackerTimer.start(50)
    
    def stop_tracking(self):
        """停止追踪鼠标位置"""
        self.tracking = False
        self.toggleButton.setText("开始追踪")
        self.stop_event.set()
        self.trackerStatusBar.showMessage("已停止追踪")
        
        # 停止全局点击监听
        self.stop_global_click_listener()
        
        # 停止定时器
        self.trackerTimer.stop()
    
    def start_global_click_listener(self):
        """启动全局点击监听"""
        def listen():
            last_state = False
            while not self.stop_event.is_set():
                left_button_state = win32api.GetAsyncKeyState(win32con.VK_LBUTTON)
                current_state = bool(left_button_state & 0x8000)
                
                if current_state and not last_state:
                    time.sleep(0.01)
                    QCoreApplication.postEvent(self, ClickEvent(get_mouse_position(), "全局点击"))
                
                last_state = current_state
                time.sleep(0.01)
        
        self.global_click_listener = threading.Thread(target=listen, daemon=True)
        self.global_click_listener.start()
    
    def stop_global_click_listener(self):
        """停止全局点击监听"""
        pass
    
    @guarded(dialog=False)
    def update_tracker_display(self):
        """更新鼠标追踪器显示"""
        if not self.tracking:
            return
        
        x, y = get_mouse_position()
        
        if self.windowRadio.isChecked():
            rel_x, rel_y, window_title = get_mouse_position_in_active_window()
            if rel_x is not None and rel_y is not None:
                display_x, display_y = rel_x, rel_y
                window_text = f"当前窗口: {window_title}"
                hwnd, _, _, _ = get_active_window_info()
                hwnd_text = f"当前窗口句柄: {hwnd}"
            else:
                display_x, display_y = x, y
                window_text = "当前窗口: 无"
                hwnd_text = "当前窗口句柄: 无"
        else:
            display_x, display_y = x, y
            window_text = "坐标模式: 全屏"
            hwnd_text = "当前窗口句柄: N/A"
        
        self.windowLabel.setText(window_text)
        self.hwndLabel.setText(hwnd_text)
        self.coordLabel.setText(f"坐标 X: {display_x}, Y: {display_y}")
        
        magnified_img = capture_screen_area(x, y, 100, 100, 3)
        self.update_magnifier(magnified_img)
    
    def update_magnifier(self, image):
        """更新放大镜显示"""
        pixmap = image_to_pixmap(image)
        
        if self.pixmap_item is None:
            self.pixmap_item = QGraphicsPixmapItem(pixmap)
            self.graphics_scene.addItem(self.pixmap_item)
        else:
            self.pixmap_item.setPixmap(pixmap)
        
        rect = pixmap.rect()
        self.graphics_scene.setSceneRect(float(rect.x()), float(rect.y()), 
                                         float(rect.width()), float(rect.height()))
    
    def customEvent(self, event):
        """处理自定义事件"""
        if isinstance(event, ClickEvent):
            self.record_click(event.position, event.click_type)
    
    def event(self, event):
        """事件处理器"""
        if event.type() == ClickEvent.ClickEventType:
            self.customEvent(event)
            return True
        return super().event(event)
    
    @guarded(dialog=False)
    def record_click(self, position, click_type):
        """记录点击事件"""
        x, y = position
        
        hwnd, _, _, window_title = get_active_window_info()
        if hwnd is None:
            hwnd = "无"
            window_title = "无活动窗口"
        
        rel_x, rel_y, _ = get_mouse_position_in_active_window()
        if rel_x is None or rel_y is None:
            rel_x, rel_y = "N/A", "N/A"
        
        click_info = (f"[{click_type}] "
                     f"窗口: {window_title} | "
                     f"句柄: {hwnd} | "
                     f"全屏坐标: ({x}, {y}) | "
                     f"窗口坐标: ({rel_x}, {rel_y})\n")
        
        self.click_positions.append(click_info)
        self.clickText.append(click_info)
        self.clickText.verticalScrollBar().setValue(
            self.clickText.verticalScrollBar().maximum())
        
        self.trackerStatusBar.showMessage(f"已记录点击 #{len(self.click_positions)}: ({x}, {y})", 3000)
    
    def clear_clicks(self):
        """清空点击记录"""
        self.click_positions.clear()
        self.clickText.clear()
        self.trackerStatusBar.showMessage("已清空所有点击记录", 3000)
    
    def copy_clicks(self):
        """复制点击记录到剪贴板"""
        if not self.click_positions:
            self.trackerStatusBar.showMessage("没有点击记录可复制", 3000)
            return
        
        all_clicks = "".join(self.click_positions)
        clipboard = QApplication.clipboard()
        clipboard.setText(all_clicks)
        
        self.trackerStatusBar.showMessage(f"已复制 {len(self.click_positions)} 条点击记录到剪贴板", 3000)
    
    def create_file_panel(self):
        """创建文件资源管理器面板"""
        panel = QWidget()
        layout = QVBoxLayout(panel)
        
        title = QLabel("资源管理器")
        title.setStyleSheet("font-weight: bold; font-size: 14px;")
        layout.addWidget(title)
        
        self.file_tree = QTreeWidget()
        self.file_tree.setHeaderLabels(["文件名"])
        self.file_tree.itemDoubleClicked.connect(self.on_file_double_clicked)
        layout.addWidget(self.file_tree)
        
        refresh_btn = QPushButton("刷新")
        refresh_btn.clicked.connect(self.refresh_file_tree)
        layout.addWidget(refresh_btn)
        
        self.current_dir = APP_DIR  # 默认显示项目目录（原来固定扫整个 D 盘，又慢又不相关）
        self.refresh_file_tree()
        
        return panel
    
    def refresh_file_tree(self):
        """刷新文件树"""
        self.file_tree.clear()
        
        root_item = QTreeWidgetItem(self.file_tree, [self.current_dir])
        root_item.setExpanded(True)
        
        try:
            for item in os.listdir(self.current_dir):
                item_path = os.path.join(self.current_dir, item)
                tree_item = QTreeWidgetItem(root_item, [item])
                tree_item.setData(0, Qt.UserRole, item_path)
                
                if os.path.isdir(item_path):
                    tree_item.setIcon(0, self.style().standardIcon(getattr(QStyle, 'SP_DirIcon', 37)))
                    try:
                        for sub_item in os.listdir(item_path):
                            sub_path = os.path.join(item_path, sub_item)
                            sub_tree_item = QTreeWidgetItem(tree_item, [sub_item])
                            sub_tree_item.setData(0, Qt.UserRole, sub_path)
                    except:
                        pass
                else:
                    tree_item.setIcon(0, self.style().standardIcon(getattr(QStyle, 'SP_FileIcon', 36)))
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
    
    @guarded
    def on_file_double_clicked(self, item, column):
        """文件双击事件"""
        file_path = item.data(0, Qt.UserRole)
        if not file_path:
            return
        
        if os.path.isfile(file_path):
            if file_path.endswith('.csv'):
                self.load_script(file_path)
            elif file_path.lower().endswith(('.png', '.jpg', '.jpeg', '.bmp')):
                QMessageBox.information(self, "图片信息", f"图片路径: {file_path}")
    
    def create_editor_panel(self):
        """脚本编辑器（主区域）：左侧脚本表格 + 右侧功能按钮，下方为行操作/控制栏/日志"""
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(6, 6, 6, 6)

        # ---- 上半部分：左右分栏（左=脚本编辑器表格，右=功能按钮）----
        splitter = QSplitter(Qt.Horizontal)

        # 左侧：脚本编辑器表格
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 0, 0)

        table_label = QLabel("脚本编辑器")
        table_label.setStyleSheet("font-weight: bold; font-size: 14px;")
        left_layout.addWidget(table_label)

        self.table = QTableWidget()
        self.table.setColumnCount(len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels(self.COLUMNS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)

        # 编辑器：功能列用下拉框选择；有固定可选值的参数列也给下拉框
        param_map = {}
        for cfg in self.button_config:
            param_map[cfg['name']] = {i + 2: name for i, name in enumerate(cfg['params'][:len(self.PARAM_COLUMNS)])}
        self.func_delegate = FunctionDelegate(self.table)
        self.func_delegate.set_names([cfg['name'] for cfg in self.button_config])
        self.table.setItemDelegateForColumn(1, self.func_delegate)
        self.param_delegate = ParamDelegate(param_map, self.table)
        for col in range(2, 2 + len(self.PARAM_COLUMNS)):
            self.table.setItemDelegateForColumn(col, self.param_delegate)

        self.table.itemChanged.connect(self.on_item_changed)
        self.table.currentCellChanged.connect(self.update_param_hint)

        left_layout.addWidget(self.table, 1)

        # 参数提示条：显示当前行功能每个参数的含义
        self.param_hint = QLabel("提示：选中一行可查看该功能每个参数的含义；双击『功能』单元格可从下拉列表选择功能。")
        self.param_hint.setWordWrap(True)
        self.param_hint.setTextInteractionFlags(Qt.TextSelectableByMouse)
        left_layout.addWidget(self.param_hint)
        splitter.addWidget(left_widget)

        # 右侧：功能按钮（可滚动，两列排布）
        btn_group = QGroupBox("功能按钮（点击插入功能）")
        btn_group_layout = QVBoxLayout(btn_group)
        btn_group_layout.setContentsMargins(6, 6, 6, 6)

        btn_container = QWidget()
        btn_grid = QGridLayout(btn_container)
        btn_grid.setContentsMargins(0, 0, 0, 0)
        btn_grid.setHorizontalSpacing(4)
        btn_grid.setVerticalSpacing(3)

        # 每行 2 个，按钮紧凑、靠左靠上排列；多余空间留在右下方，不拉伸按钮
        buttons_per_row = 2
        rows = 0
        for i, config in enumerate(self.button_config):
            btn = QPushButton(f"{config['emoji']} {config['name']}")
            btn.setToolTip(config.get('desc', ''))
            btn.setMinimumWidth(110)
            btn.setMaximumWidth(150)
            btn.setFixedHeight(26)
            btn.clicked.connect(lambda checked, cfg=config: self.insert_function(cfg))
            r, c = divmod(i, buttons_per_row)
            btn_grid.addWidget(btn, r, c, Qt.AlignLeft | Qt.AlignTop)
            rows = r + 1
        # 尾部保留一个空列/空行吸收多余空间 -> 按钮不被拉伸
        btn_grid.setColumnStretch(buttons_per_row, 1)
        btn_grid.setRowStretch(rows, 1)

        btn_scroll = QScrollArea()
        btn_scroll.setWidgetResizable(True)
        btn_scroll.setFrameShape(QScrollArea.NoFrame)
        btn_scroll.setWidget(btn_container)
        btn_scroll.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        btn_group_layout.addWidget(btn_scroll)
        splitter.addWidget(btn_group)

        splitter.setStretchFactor(0, 4)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([1050, 300])
        layout.addWidget(splitter, 1)

        # ---- 行操作按钮 ----
        row_btn_layout = QHBoxLayout()
        add_row_btn = QPushButton("➕ 添加新行")
        add_row_btn.clicked.connect(self.add_new_row)
        del_row_btn = QPushButton("➖ 删除选中行")
        del_row_btn.clicked.connect(self.delete_selected_row)
        up_row_btn = QPushButton("⬆️ 上移")
        up_row_btn.clicked.connect(lambda: self.move_selected_row(-1))
        down_row_btn = QPushButton("⬇️ 下移")
        down_row_btn.clicked.connect(lambda: self.move_selected_row(1))
        row_btn_layout.addWidget(add_row_btn)
        row_btn_layout.addWidget(del_row_btn)
        row_btn_layout.addWidget(up_row_btn)
        row_btn_layout.addWidget(down_row_btn)
        row_btn_layout.addStretch()
        layout.addLayout(row_btn_layout)

        # ---- 控制栏 ----
        layout.addWidget(self.create_control_panel())

        # ---- 运行日志 ----
        log_group = QGroupBox("运行日志")
        log_layout = QVBoxLayout(log_group)
        log_layout.setContentsMargins(6, 6, 6, 6)
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setMinimumHeight(110)
        self.log_text.setMaximumHeight(220)
        log_layout.addWidget(self.log_text)
        layout.addWidget(log_group)

        return panel
    
    def create_control_panel(self):
        """创建控制面板"""
        panel = QWidget()
        layout = QHBoxLayout(panel)
        
        new_btn = QPushButton("📄 新建脚本")
        new_btn.clicked.connect(self.new_script)
        layout.addWidget(new_btn)
        
        open_btn = QPushButton("📂 打开脚本")
        open_btn.clicked.connect(self.open_script)
        layout.addWidget(open_btn)
        
        save_btn = QPushButton("💾 保存脚本")
        save_btn.clicked.connect(self.save_script)
        layout.addWidget(save_btn)
        
        save_as_btn = QPushButton("💾 另存为")
        save_as_btn.clicked.connect(self.save_as_script)
        layout.addWidget(save_as_btn)

        self.recent_btn = QPushButton("🕘 最近打开")
        self.recent_btn.setToolTip("最近打开/保存过的脚本（最多 8 个）")
        self.recent_btn.clicked.connect(self.show_recent_menu)
        layout.addWidget(self.recent_btn)
        
        layout.addStretch()

        self.run_from_selected_chk = QCheckBox("从选中行开始")
        self.run_from_selected_chk.setToolTip("勾选后，从表格里选中（高亮）的那一行开始执行；不勾选则从头执行。")
        layout.addWidget(self.run_from_selected_chk)

        self.stop_on_error_chk = QCheckBox("出错时停止")
        self.stop_on_error_chk.setToolTip("勾选后，任意一行执行失败就立即停止脚本，并在日志里指出是哪一行。")
        layout.addWidget(self.stop_on_error_chk)

        self.dry_run_chk = QCheckBox("试运行(不移动鼠标)")
        self.dry_run_chk.setToolTip("勾选后，『移动到选项』『老师指答案』『移动到题头』的 move 参数会被强制改为 no：只计算答案和坐标，不移动鼠标。")
        layout.addWidget(self.dry_run_chk)

        self.run_btn = QPushButton("▶️ 运行脚本")
        self.run_btn.clicked.connect(self.run_script)
        layout.addWidget(self.run_btn)
        
        self.stop_btn = QPushButton("⏹️ 停止脚本")
        self.stop_btn.clicked.connect(self.stop_script)
        self.stop_btn.setEnabled(False)
        layout.addWidget(self.stop_btn)
        
        return panel
    
    @guarded
    def add_new_row(self):
        """添加新行"""
        row = self.table.rowCount()
        self.table.insertRow(row)
        
        self.table.setItem(row, 0, QTableWidgetItem(str(row + 1)))

        for col in range(1, len(self.COLUMNS)):
            self.table.setItem(row, col, QTableWidgetItem(""))
    
    @guarded
    def delete_selected_row(self):
        """删除选中的行"""
        selected_rows = set()
        for item in self.table.selectedItems():
            selected_rows.add(item.row())
        
        if selected_rows:
            for row in sorted(selected_rows, reverse=True):
                self.table.removeRow(row)
            
            self.renumber_rows()
    
    def renumber_rows(self):
        """重新编号行"""
        for row in range(self.table.rowCount()):
            self.table.setItem(row, 0, QTableWidgetItem(str(row + 1)))

    @guarded
    def move_selected_row(self, direction):
        """上移/下移选中的行（direction: -1 上移, 1 下移）"""
        rows = sorted({item.row() for item in self.table.selectedItems()})
        if not rows:
            return
        if direction < 0:
            if rows[0] == 0:
                return
            targets = rows
        else:
            if rows[-1] == self.table.rowCount() - 1:
                return
            targets = list(reversed(rows))

        for row in targets:
            self.swap_rows(row, row + direction)

        self.table.clearSelection()
        for row in rows:
            new_row = row + direction
            for col in range(self.table.columnCount()):
                item = self.table.item(new_row, col)
                if item:
                    item.setSelected(True)

    def swap_rows(self, r1, r2):
        """交换两行内容"""
        for col in range(self.table.columnCount()):
            a = self.table.item(r1, col)
            b = self.table.item(r2, col)
            text_a = a.text() if a else ""
            text_b = b.text() if b else ""
            self.table.setItem(r1, col, QTableWidgetItem(text_b))
            self.table.setItem(r2, col, QTableWidgetItem(text_a))
        self.renumber_rows()

    @guarded
    def insert_function(self, config):
        """插入功能"""
        self.add_new_row()
        row = self.table.rowCount() - 1

        self.table.setItem(row, 1, QTableWidgetItem(config['name']))

        # 默认值规则：文本用引号包裹，数值直接用，变量用裸名字
        default_values = {
            'save_path': '"D:\\"',
            'x': '0',
            'y': '0',
            'width': '1920',
            'height': '1080',
            'text': '"请输入文字"',
            'seconds': '1.0',
            'key': '"enter"',
            'confidence': '0.8',
            'times': '10',
            'presses': '1',
            'button': '"left"',
            'clicks': '1',
            'interval': '0.0',
            # 控制结构参数默认值
            '条件': '',
            '循环次数': '10',
            '最大次数': '100',
            '超时秒数': '60',
            '变量名': 'count',
            '值': '0',
            '赋值': 'x=0',
            '窗口名': '"请输入窗口标题关键字"',
            # 新增功能参数默认值
            'duration': '0.2',
            'ms': '300',
            'freq': '800',
            'x1': '0',
            'y1': '0',
            'x2': '0',
            'y2': '0',
            'hwnd': 'hwnd',
            'topmost': '1',
            'title': '"提示"',
            'command': '"echo hello"',
            'url': '"https://www.baidu.com"',
            'path': '"D:\\"',
            'keys': '"ctrl,c"',
            '文本': '"请输入内容"',
            # 枚举型参数：给出常用默认值，插入后直接可用（下拉框里也能改）
            'move': 'yes',
            'return_mode': 'coord',
            'output_mode': 'letters',
            'context': 'none',
            'profile': 'deepseek',
            'new_chat': 'yes',
            'dry_run': 'no',
            'action': 'status',
            'route': 'code',
            'readonly': 'no',
            'topmost': '1',
            'include_coords': 'no',
            'min_score': '0.3',
            'save_capture': 'yes',
            'style': 'exam',
        }

        for i, param_name in enumerate(config['params']):
            if i >= len(self.PARAM_COLUMNS):
                break
            param_name = param_name.strip()
            if param_name == 'mode':
                # mode 在不同功能里含义不同：写入文件是 w/a，其余是截图来源
                default = 'w' if config['name'] == '写入文件' else 'screen'
            else:
                default = default_values.get(param_name, '')
            self.table.setItem(row, i + 2, QTableWidgetItem(default))

        # 返回参数列：预填该功能建议的返回变量名
        self.table.setItem(row, 2 + len(self.PARAM_COLUMNS), QTableWidgetItem(config.get('return', '')))
        self.table.setItem(row, len(self.COLUMNS) - 1, QTableWidgetItem(config['desc']))
    
    @guarded
    def new_script(self):
        """新建脚本（有未保存修改时先询问）"""
        if not self._confirm_discard():
            return
        self._loading = True
        try:
            self._clear_problem_marks()
            self.table.setRowCount(0)
        finally:
            self._loading = False
        self.current_file = None
        self._set_dirty(False)
        self.update_param_hint()
    
    @guarded
    def open_script(self):
        """打开脚本"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "打开脚本文件", self._default_dir(), "CSV文件 (*.csv)"
        )
        
        if file_path:
            self.load_script(file_path)
    
    @guarded
    def load_script(self, file_path):
        """加载脚本（先读文件，确认未保存修改后再替换表格）"""
        try:
            # keep_default_na=False + dtype=str：空白单元格保持为空，不会被读成 'nan'
            df = pd.read_csv(file_path, encoding='utf-8-sig', keep_default_na=False, dtype=str)
        except Exception as e:
            QMessageBox.critical(self, "错误", f"加载脚本失败: {str(e)}")
            return

        if not self._confirm_discard():
            return

        self._loading = True
        try:
            self._clear_problem_marks()
            self.table.setRowCount(0)

            for _, row in df.iterrows():
                row_num = self.table.rowCount()
                self.table.insertRow(row_num)

                for col in range(min(len(row), len(self.COLUMNS))):
                    text = str(row.iloc[col])
                    # 兼容历史上被写成 nan 的文件，读入时还原为空白
                    if text.strip().lower() in ('nan', 'none'):
                        text = ''
                    self.table.setItem(row_num, col, QTableWidgetItem(text))
        finally:
            self._loading = False

        self.current_file = file_path
        self._set_dirty(False)
        self._remember_recent(file_path)
        self.update_param_hint()
        self.show_log(f"📂 已打开脚本: {file_path}")
    
    @guarded
    def save_script(self):
        """保存脚本"""
        if self.current_file:
            self.save_to_file(self.current_file)
        else:
            self.save_as_script()
    
    @guarded
    def save_as_script(self):
        """另存为脚本"""
        if self.current_file:
            start_dir = os.path.dirname(self.current_file)
            start_name = os.path.basename(self.current_file)
        else:
            start_dir = self._default_dir()
            start_name = 'new_script.csv'
        file_path, _ = QFileDialog.getSaveFileName(
            self, "保存脚本文件", os.path.join(start_dir, start_name), "CSV文件 (*.csv)"
        )
        
        if file_path:
            self.save_to_file(file_path)
    
    @guarded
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
            
            df = pd.DataFrame(data, columns=self.COLUMNS)
            df.to_csv(file_path, index=False, encoding='utf-8-sig')
            
            self.current_file = file_path
            self._set_dirty(False)
            self._remember_recent(file_path)
            self.show_log(f"💾 已保存: {file_path}")
            try:
                self.statusBar().showMessage(f"已保存: {file_path}", 5000)
            except Exception:
                pass
            
        except Exception as e:
            QMessageBox.critical(self, "错误", f"保存脚本失败: {str(e)}")
    
    @guarded
    def run_script(self):
        """运行脚本：先做运行前校验并定位问题行，再启动执行线程"""
        # 防止重复启动线程（旧线程仍在运行会因对象被回收而崩溃）
        if self.execution_thread is not None and self.execution_thread.isRunning():
            QMessageBox.warning(self, "提示", "脚本正在运行中，请先停止。")
            return
        if self.table.rowCount() == 0:
            QMessageBox.warning(self, "警告", "没有可执行的脚本！")
            return

        script_data = []
        for row in range(self.table.rowCount()):
            row_data = {}
            for col in range(self.table.columnCount()):
                item = self.table.item(row, col)
                row_data[self.table.horizontalHeaderItem(col).text()] = item.text() if item else ""
            script_data.append(row_data)

        # ---- 1) 运行前校验：功能名 / 块配对 / 引号 / 多余参数 ----
        problems = script_checks.validate_script(script_data, self.button_config)
        errors = [p for p in problems if p['level'] == 'error']
        warns = [p for p in problems if p['level'] == 'warn']
        levels = {}
        for p in problems:
            if levels.get(p['row']) != 'error':
                levels[p['row']] = p['level']
        self._mark_problems(levels)
        for p in problems:
            tag = "❌" if p['level'] == 'error' else "⚠️"
            self.show_log(f"{tag} 运行前检查 第 {p['row'] + 1} 行: {p['message']}")

        def _brief(items):
            lines = [f"第 {p['row'] + 1} 行: {p['message']}" for p in items[:8]]
            if len(items) > 8:
                lines.append(f"... 还有 {len(items) - 8} 条，详见运行日志")
            return "\n".join(lines)

        if errors:
            first = errors[0]['row']
            self.table.setCurrentCell(first, 1)
            item = self.table.item(first, 1)
            if item is not None:
                self.table.scrollToItem(item)
            QMessageBox.warning(self, "运行前检查未通过",
                                f"发现 {len(errors)} 个错误，已定位到第 {first + 1} 行：\n\n" + _brief(errors))
            return
        if warns:
            ret = QMessageBox.question(
                self, "运行前检查", f"发现 {len(warns)} 个警告：\n\n" + _brief(warns) + "\n\n仍要运行吗？",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
            if ret != QMessageBox.Yes:
                return

        # ---- 2) 从选中行开始 ----
        start_index = 0
        if self.run_from_selected_chk.isChecked():
            selected = sorted({i.row() for i in self.table.selectedItems()})
            if not selected:
                QMessageBox.information(self, "从选中行开始", "勾选了『从选中行开始』，请先在表格里选中一行。")
                return
            start_index = selected[0]
            if script_checks.block_depth(script_data)[start_index] > 0:
                ret = QMessageBox.question(
                    self, "从选中行开始",
                    f"第 {start_index + 1} 行位于 if/for/while/when 块内部，从中间开始可能缺少块的开头或结尾。\n\n"
                    f"仍要从这一行开始吗？",
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
                if ret != QMessageBox.Yes:
                    return

        stop_on_error = self.stop_on_error_chk.isChecked()
        dry_run = self.dry_run_chk.isChecked()
        self._save_run_options()

        self.script_running = True
        self.run_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)

        self.execution_thread = ScriptExecutionThread(
            script_data, self.skill_manager,
            start_index=start_index, stop_on_error=stop_on_error, dry_run=dry_run)
        self.execution_thread.log_signal.connect(self.show_log)
        self.execution_thread.finished.connect(self.on_script_finished)
        self.execution_thread.start()
    
    @guarded
    def stop_script(self):
        """停止脚本（立即中断正在执行的技能子进程）"""
        self.script_running = False
        if self.skill_manager:
            self.skill_manager.cancel()
        if self.execution_thread:
            self.execution_thread.stop()
    
    @guarded
    def on_script_finished(self):
        """脚本执行完成"""
        self.run_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.script_running = False
    
    @guarded(dialog=False)
    def show_log(self, message):
        """显示日志（先写界面面板，再输出到控制台；控制台编码失败不影响面板）"""
        # 先写界面日志面板（Qt 是 Unicode 安全的，绝不会因编码失败丢日志）
        if hasattr(self, 'log_text'):
            timestamp = time.strftime("%H:%M:%S")
            self.log_text.append(f"[{timestamp}] {message}")
            self.log_text.verticalScrollBar().setValue(
                self.log_text.verticalScrollBar().maximum())
        # 再打印到控制台，单独兜底（GBK 控制台无法显示 emoji 时不至于抛异常）
        try:
            print(f"[脚本日志] {message}")
        except Exception:
            try:
                sys.stdout.write(f"[脚本日志] {message}\n")
            except Exception:
                pass
    
    def closeEvent(self, event):
        """关闭窗口时的处理：确认未保存修改，保存运行选项，停止追踪与脚本线程"""
        try:
            if not self._confirm_discard():
                event.ignore()
                return
        except Exception:
            pass
        try:
            self._save_run_options()
        except Exception:
            pass
        try:
            self.stop_tracking()
        except Exception:
            pass
        try:
            if self.execution_thread is not None and self.execution_thread.isRunning():
                self.execution_thread.stop()
                if self.skill_manager:
                    self.skill_manager.cancel()
                self.execution_thread.wait(3000)
        except Exception:
            pass
        try:
            if getattr(self, "hotkey_thread", None) is not None:
                self.hotkey_thread.stop()
        except Exception:
            pass
        event.accept()


class ScriptExecutionThread(QThread):
    """脚本执行线程 V2 - 支持 if/for/while/when 控制结构与变量"""

    log_signal = pyqtSignal(str)

    # 控制结构关键字
    BLOCK_START = {'if开始': 'if', 'for开始': 'for', 'while开始': 'while', 'when开始': 'when'}
    BLOCK_END = {'if结束': 'if', 'for结束': 'for', 'while结束': 'while', 'when结束': 'when'}

    def __init__(self, script_data, skill_manager, start_index=0, stop_on_error=False, dry_run=False):
        super().__init__()
        self.script_data = script_data
        self.skill_manager = skill_manager
        self.running = True
        self.variables = {}
        self.start_index = max(0, int(start_index or 0))   # 从第几行开始（0 基）
        self.stop_on_error = bool(stop_on_error)           # 某行失败后是否立即停止
        self.dry_run = bool(dry_run)                       # 试运行：move=yes 强制改 no
        self._last_failed = False
        # 预处理结果：块起始 -> 匹配的结束行；if起始 -> 否则行；否则行 -> if起始
        self.match_end = {}
        self.else_index = {}
        self.else_to_if = {}
        self.syntax_error = None

    # ---------------- 工具方法 ----------------
    @staticmethod
    def _func(stmt):
        return str(stmt.get("功能", "") or "").strip()

    @staticmethod
    def _to_int(value, default):
        try:
            return int(str(value).strip())
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _to_float(value, default):
        try:
            return float(str(value).strip())
        except (TypeError, ValueError):
            return default

    def lookup_skill(self, function):
        """根据功能名查找技能文件"""
        for config in self.skill_manager.button_config:
            if config['name'] == function and config['file']:
                return config['file']
        return None

    def format_step(self, stmt):
        """把一条语句格式化为『功能名【参数...】→ $返回变量』，用于日志显示"""
        func = self._func(stmt)
        args = []
        for i in range(1, 7):
            raw = stmt.get(f'参数{i}', '')
            if raw is None or str(raw) == '':
                continue
            raw = str(raw)
            if '=' in raw or ';' in raw:
                # 赋值/表达式（如设定变量）原样显示
                args.append(raw)
                continue
            resolved = self.resolve_arg(raw)
            is_text = (len(raw) >= 2 and raw[0] in self.QUOTE_PAIRS and raw[-1] == self.QUOTE_PAIRS[raw[0]])
            is_var = (not is_text) and (raw.startswith('$') or '[' in raw or raw in self.variables)
            args.append(f"{raw}={resolved}" if is_var else str(resolved))
        text = func
        if args:
            text += "【" + ", ".join(args) + "】"
        ret = str(stmt.get('返回参数', '') or '').strip().lstrip('$').strip()
        if ret:
            text += f" → {ret}"
        return text

    QUOTE_PAIRS = {'"': '"', "'": "'", '“': '”', '‘': '’'}

    def resolve_arg(self, value):
        """参数解析规则：
        - 用引号包裹 = 纯文本（支持英文 " ' 与中文 “ ” ‘ ’），返回去掉引号的文本
        - 不加引号 = 变量：按名字/下标取值
        - 支持下标：变量名[i]（元组或逗号分隔字符串，从 0 开始）
        - 为兼容旧写法，也支持 $变量名
        - 未定义的裸名字按文本原样使用
        """
        value = "" if value is None else str(value)
        if value == "":
            return ""

        # 1) 引号包裹 -> 文本
        if len(value) >= 2 and value[0] in self.QUOTE_PAIRS and value[-1] == self.QUOTE_PAIRS[value[0]]:
            return value[1:-1]

        # 2) 变量 / 下标取值
        expr = value[1:] if value.startswith('$') else value
        m = re.match(r'^([^\[]+)\[(\d+)\]$', expr)
        if m:
            base = self.variables.get(m.group(1).strip())
            idx = int(m.group(2))
            if isinstance(base, (tuple, list)):
                return str(base[idx]) if 0 <= idx < len(base) else ''
            if base is not None:
                parts = [p.strip() for p in str(base).split(',')]
                return parts[idx] if 0 <= idx < len(parts) else ''
            return ''

        if expr in self.variables:
            return str(self.variables[expr])

        # 3) 未定义：$ 视为变量（空），其它按文本
        if value.startswith('$'):
            return ''
        return value

    # ---------------- 语法预处理 ----------------
    def preprocess(self):
        """扫描整段脚本，建立块匹配关系并做括号配对检查"""
        stack = []
        for i, stmt in enumerate(self.script_data):
            func = self._func(stmt)
            if func in self.BLOCK_START:
                stack.append((self.BLOCK_START[func], i))
            elif func == '否则':
                if not stack or stack[-1][0] != 'if':
                    self.syntax_error = f"第 {i + 1} 行的『否则』没有对应的『if开始』"
                    return False
                self.else_index[stack[-1][1]] = i
                self.else_to_if[i] = stack[-1][1]
            elif func in self.BLOCK_END:
                kind = self.BLOCK_END[func]
                if not stack or stack[-1][0] != kind:
                    self.syntax_error = f"第 {i + 1} 行的『{func}』没有对应的『{kind}开始』"
                    return False
                _, start = stack.pop()
                self.match_end[start] = i
        if stack:
            kind, start = stack[-1]
            self.syntax_error = f"第 {start + 1} 行的『{kind}开始』缺少对应的『{kind}结束』"
            return False
        return True

    # ---------------- 主循环 ----------------
    def run(self):
        # 整个 run() 都做异常兜底：QThread.run 若有异常逃逸，PyQt 会直接 abort 进程（闪退）
        try:
            if not self.preprocess():
                self.log_signal.emit(f"❌ 语法错误: {self.syntax_error}")
                return

            notes = []
            if self.start_index > 0:
                notes.append(f"从第 {self.start_index + 1} 行开始")
            if self.dry_run:
                notes.append("试运行：不移动鼠标")
            self.log_signal.emit("▶️ 脚本开始执行" + (f"（{'；'.join(notes)}）" if notes else ""))
            stmts = self.script_data
            n = len(stmts)
            pc = min(self.start_index, n)
            loop_stack = []

            while self.running and pc < n:
                stmt = stmts[pc]
                func = self._func(stmt)
                if not func:
                    pc += 1
                    continue

                # 每行都记录：功能名【参数...】，有返回值时附带 → $变量
                self.log_signal.emit(f"第 {pc + 1} 行: {self.format_step(stmt)}")
                self._last_failed = False
                failed_row = pc

                try:
                    pc = self.step(func, stmt, pc, loop_stack)
                except Exception as step_err:
                    tb = traceback.format_exc()
                    self.log_signal.emit(f"❌ 第 {pc + 1} 行执行出错: {step_err}")
                    try:
                        with open(CRASH_LOG, 'a', encoding='utf-8') as fh:
                            fh.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] 第{pc + 1}行 ({func}):\n{tb}\n")
                    except Exception:
                        pass
                    self._last_failed = True
                    pc += 1

                if self._last_failed and self.stop_on_error:
                    self.log_signal.emit(f"⛔ 第 {failed_row + 1} 行执行失败，已按『出错时停止』结束脚本")
                    self.running = False
                    break

            if self.running:
                self.log_signal.emit("✅ 脚本执行完成")
            else:
                self.log_signal.emit("⏹️ 脚本已停止")
        except Exception as outer:
            tb = traceback.format_exc()
            print(tb)
            try:
                self.log_signal.emit(f"❌ 执行线程异常: {outer}")
                with open(CRASH_LOG, 'a', encoding='utf-8') as fh:
                    fh.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] 执行线程:\n{tb}\n")
            except Exception:
                pass

    def step(self, func, stmt, pc, loop_stack):
        """执行单条语句，返回下一条语句的行号"""

        # ---------- if ----------
        if func == 'if开始':
            if self.eval_expr(stmt.get('参数1', '')):
                return pc + 1
            if pc in self.else_index:
                return self.else_index[pc] + 1
            return self.match_end[pc] + 1

        if func == '否则':
            # 执行完 then 分支后遇到否则：跳到 if结束 之后
            return self.match_end[self.else_to_if[pc]] + 1

        if func == 'if结束':
            return pc + 1

        # ---------- for ----------
        if func == 'for开始':
            count = self._to_int(stmt.get('参数1', ''), 10)
            if count <= 0:
                return self.match_end[pc] + 1
            loop_stack.append({'kind': 'for', 'start': pc, 'end': self.match_end[pc],
                               'iter': 1, 'count': count})
            return pc + 1

        if func == 'for结束':
            frame = loop_stack[-1] if loop_stack else None
            if frame and frame['kind'] == 'for':
                if frame['iter'] < frame['count']:
                    frame['iter'] += 1
                    return frame['start'] + 1
                loop_stack.pop()
            return pc + 1

        # ---------- while ----------
        if func == 'while开始':
            if not self.eval_expr(stmt.get('参数1', '')):
                return self.match_end[pc] + 1
            max_iter = self._to_int(stmt.get('参数2', ''), 100)
            loop_stack.append({'kind': 'while', 'start': pc, 'end': self.match_end[pc],
                               'iter': 1, 'max': max_iter, 'cond': stmt})
            return pc + 1

        if func == 'while结束':
            frame = loop_stack[-1] if loop_stack else None
            if frame and frame['kind'] == 'while':
                if frame['iter'] < frame['max'] and self.eval_expr(frame['cond'].get('参数1', '')):
                    frame['iter'] += 1
                    return frame['start'] + 1
                if frame['iter'] >= frame['max']:
                    self.log_signal.emit(f"⚠️ while 循环达到最大次数 {frame['max']}，已强制退出")
                loop_stack.pop()
            return pc + 1

        # ---------- when（条件成立时执行一次，可设超时）----------
        if func == 'when开始':
            timeout = self._to_float(stmt.get('参数2', ''), 60.0)
            deadline = time.time() + timeout
            while self.running:
                if self.eval_expr(stmt.get('参数1', '')):
                    loop_stack.append({'kind': 'when', 'start': pc, 'end': self.match_end[pc]})
                    return pc + 1
                if time.time() >= deadline:
                    self.log_signal.emit(f"⚠️ when 等待超时（{timeout} 秒），跳过该块")
                    return self.match_end[pc] + 1
                time.sleep(0.2)
            return self.match_end[pc] + 1

        if func == 'when结束':
            if loop_stack and loop_stack[-1]['kind'] == 'when':
                loop_stack.pop()
            return pc + 1

        # ---------- 跳出（break）----------
        if func == '跳出':
            if loop_stack:
                frame = loop_stack.pop()
                return frame['end'] + 1
            return pc + 1

        # ---------- 停止脚本 ----------
        if func == '停止脚本':
            self.log_signal.emit("⏹️ 收到『停止脚本』，结束运行")
            self.running = False
            return pc + 1

        # ---------- 设定变量 ----------
        # 参数1~参数6 都可用，每格可写一个或多个「变量名=值」，多个用分号分隔，
        # 例：参数1 填  x=coordinates[0]; y=coordinates[1]
        # 兼容旧写法：没有 '=' 时，按 参数1=变量名、参数2=值 处理
        if func == '设定变量':
            pieces = [str(stmt.get(f'参数{i}', '') or '').strip() for i in range(1, 7)]
            pieces = [p for p in pieces if p]
            did_assign = False
            if any('=' in p for p in pieces):
                for group in pieces:
                    for assign in group.split(';'):
                        assign = assign.strip()
                        if not assign:
                            continue
                        if '=' not in assign:
                            self.log_signal.emit(f"    ⚠️ 忽略（缺少 = ）: {assign}")
                            continue
                        name, val = assign.split('=', 1)
                        name = name.strip()
                        if not name:
                            continue
                        value = self.eval_value(val)
                        self.variables[name] = value
                        self.log_signal.emit(f"    变量 {name} = {value}")
                        did_assign = True
            if not did_assign:
                # 兼容旧写法
                name = str(stmt.get('参数1', '') or '').strip()
                if name:
                    value = self.eval_value(stmt.get('参数2', ''))
                    self.variables[name] = value
                    self.log_signal.emit(f"    变量 {name} = {value}")
            return pc + 1

        # ---------- 普通技能 ----------
        self.exec_normal(stmt)
        return pc + 1

    # ---------------- 条件 / 表达式 ----------------
    def eval_expr(self, expr):
        """计算条件表达式。支持比较式（A op B）或技能调用（功能 参数...）"""
        expr = str(expr or '').strip()
        if not expr:
            return False

        m = re.match(r'^(.*?)\s*(==|!=|>=|<=|>|<)\s*(.*)$', expr)
        if m:
            left = self.resolve_arg(m.group(1).strip())
            right = self.resolve_arg(m.group(3).strip())
            return self._compare(left, m.group(2), right)

        # 技能调用：第一段是功能名，其余是参数
        parts = expr.split()
        func = parts[0]
        args = parts[1:]
        success, out = self.run_skill_value(func, args)
        self.variables['结果'] = out
        self.variables['成功'] = '1' if success else '0'
        return success

    @staticmethod
    def _compare(left, op, right):
        try:
            l, r = float(left), float(right)
        except (TypeError, ValueError):
            l, r = str(left), str(right)
        return {
            '==': l == r, '!=': l != r,
            '>': l > r, '<': l < r,
            '>=': l >= r, '<=': l <= r,
        }[op]

    def eval_value(self, raw):
        """计算赋值的值：支持 变量、文本(引号)、下标、数字，以及简单运算（a+1）"""
        raw = str(raw or '').strip()
        m = re.match(r'^\$?([A-Za-z_\u4e00-\u9fff][\w\u4e00-\u9fff]*)\s*([+\-*/])\s*(.+)$', raw)
        if m:
            a = self._to_float(self.variables.get(m.group(1), 0), 0.0)
            b = self._to_float(self.resolve_arg(m.group(3).strip()), 0.0)
            if m.group(2) == '+':
                res = a + b
            elif m.group(2) == '-':
                res = a - b
            elif m.group(2) == '*':
                res = a * b
            else:
                res = a / b if b else 0
            return str(int(res)) if res == int(res) else str(res)
        # 其余按变量/文本解析（支持 $name、$name[0]）
        return self.resolve_arg(raw)

    # ---------------- 技能调用 ----------------
    def run_skill_value(self, function, args):
        """执行技能并返回值（用于条件判断）"""
        skill_file = self.lookup_skill(function)
        if not skill_file:
            self.log_signal.emit(f"❌ 条件中的未知功能: {function}")
            self._last_failed = True
            return False, ''
        resolved = [self.resolve_arg(a) for a in args]
        return self.skill_manager.execute(skill_file.replace('.py', ''), resolved)

    def exec_normal(self, stmt):
        """执行普通技能行"""
        function = self._func(stmt)
        skill_file = self.lookup_skill(function)
        if not skill_file:
            self.log_signal.emit(f"❌ 未知功能: {function}")
            self._last_failed = True
            return False, ''

        args = [self.resolve_arg(stmt.get(f'参数{i}', '')) for i in range(1, 7)]
        while args and args[-1] == '':
            args.pop()

        # 试运行模式：把 move=yes 统一改成 no，只算答案/坐标，不移动鼠标
        if self.dry_run:
            params = script_checks.find_skill_for_dry_run(self.skill_manager.button_config, function)
            args, changed = script_checks.apply_dry_run(params, args)
            if changed:
                self.log_signal.emit("    🛡️ 试运行：move 已由 yes 改为 no（不移动鼠标）")

        success, result = self.skill_manager.execute(skill_file.replace('.py', ''), args)
        if not success:
            self._last_failed = True
        icon = '✔️' if success else '✖️'
        # 展示时去掉内部的 RETURN: 标记行
        display = "\n".join(line for line in (result or "").splitlines()
                            if not line.startswith("RETURN:"))
        self.log_signal.emit(f"    {icon} {function}: {display}")

        # 按“返回参数”列把返回值写入变量（多值以元组形式存储）
        self.assign_return(stmt, result, success)
        return success, result

    @staticmethod
    def extract_return(output):
        """从技能输出中提取返回值（优先 RETURN: 标记，否则取最后一行）"""
        if not output:
            return ''
        m = re.search(r'RETURN:(.+)', str(output), re.S)
        if m:
            return m.group(1).strip()
        lines = [line for line in str(output).splitlines() if line.strip()]
        return lines[-1].strip() if lines else ''

    def assign_return(self, stmt, output, success):
        """根据『返回参数』列，把技能返回值写入变量。

        - 该列填【变量名】（定义）：不加引号、不加 $；误加 $ 会自动去掉
        - 多值返回值（技能输出 "(a, b)" 形式）以元组存储，可用 变量名[0] 取值
        """
        name = str(stmt.get('返回参数', '') or '').strip().lstrip('$').strip()
        if not name:
            return
        if not success:
            self.variables[name] = ''
            self.log_signal.emit(f"    ↩️ 返回 {name} = (失败，置空)")
            return

        stored = self._to_value(self.extract_return(output))
        self.variables[name] = stored
        self.log_signal.emit(f"    ↩️ 返回 {name} = {stored}")

    @staticmethod
    def _to_value(text):
        """返回值文本转换：'(a, b)' -> 元组；纯整数 -> int；其它 -> 字符串"""
        text = str(text or '').strip()
        if text.startswith('(') and text.endswith(')'):
            parts = [p.strip() for p in text[1:-1].split(',') if p.strip() != '']
            return tuple(int(p) if p.lstrip('-').isdigit() else p for p in parts)
        if text.lstrip('-').isdigit():
            return int(text)
        return text

    def stop(self):
        """停止执行"""
        self.running = False


def _install_crash_logging():
    """启用底层崩溃转储与全局异常记录，便于定位闪退原因"""
    # 输出流强制 UTF-8 + 行缓冲：避免 GBK 控制台因 emoji 抛 UnicodeEncodeError，
    # 同时保证崩溃/异常信息能及时写出（否则 abort 会丢缓冲）
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8', errors='backslashreplace', line_buffering=True)
        except Exception:
            try:
                stream.reconfigure(line_buffering=True)
            except Exception:
                pass

    try:
        fh = open(CRASH_LOG, 'a', encoding='utf-8')
        faulthandler.enable(fh, all_threads=True)
    except Exception:
        try:
            faulthandler.enable()
        except Exception:
            pass

    def _excepthook(exctype, value, tb):
        text = "".join(traceback.format_exception(exctype, value, tb))
        print(text)
        try:
            with open(CRASH_LOG, 'a', encoding='utf-8') as f:
                f.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] 未捕获异常:\n{text}\n")
        except Exception:
            pass

    sys.excepthook = _excepthook

    def _thread_excepthook(args):
        text = "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback))
        print(text)
        try:
            with open(CRASH_LOG, 'a', encoding='utf-8') as f:
                f.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] 线程 {args.thread.name} 未捕获异常:\n{text}\n")
        except Exception:
            pass

    threading.excepthook = _thread_excepthook


def main():
    _install_crash_logging()
    app = QApplication(sys.argv)
    window = GameAssistantGUI()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()