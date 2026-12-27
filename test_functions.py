# -*- coding: utf-8 -*-
"""
测试游戏辅助软件的所有功能
"""

import sys
import os
import time

# 添加当前目录到路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import Qt
from game_assistant import GameAssistantGUI

def test_all_functions():
    """测试所有功能"""
    app = QApplication(sys.argv)
    window = GameAssistantGUI()
    window.show()
    
    print("=" * 50)
    print("开始测试游戏辅助软件的所有功能")
    print("=" * 50)
    
    # 测试1: 添加所有功能按钮
    print("\n[测试1] 添加所有功能按钮")
    functions_to_test = [
        (1, "截图"),
        (2, "左键点击"),
        (3, "识字"),
        (4, "全屏找图"),
        (5, "局部找图"),
        (6, "全屏截图"),
        (7, "输入文字"),
        (8, "条件判断"),
        (9, "循环开始"),
        (10, "循环结束"),
        (11, "延迟")
    ]
    
    for func_id, func_name in functions_to_test:
        window.insert_function(func_id)
        print(f"  ✓ 添加功能: {func_name}")
        time.sleep(0.1)
    
    print(f"  总共添加了 {len(functions_to_test)} 个功能")
    
    # 测试2: 检查表格行数
    print("\n[测试2] 检查表格行数")
    row_count = window.table.rowCount()
    print(f"  表格行数: {row_count}")
    assert row_count == len(functions_to_test), f"预期 {len(functions_to_test)} 行，实际 {row_count} 行"
    print("  ✓ 表格行数正确")
    
    # 测试3: 检查第一行内容（截图功能）
    print("\n[测试3] 检查截图功能的参数")
    item_func = window.table.item(0, 1)
    item_param1 = window.table.item(0, 2)
    item_desc = window.table.item(0, 7)
    
    print(f"  功能名称: {item_func.text()}")
    print(f"  参数1: {item_param1.text()}")
    print(f"  说明: {item_desc.text()}")
    
    assert item_func.text() == "截图", "功能名称应为'截图'"
    assert item_param1.text().startswith("D:\\"), "参数1应以D:\\开头"
    print("  ✓ 截图功能参数正确")
    
    # 测试4: 检查全屏找图功能
    print("\n[测试4] 检查全屏找图功能的参数")
    item_func = window.table.item(3, 1)
    item_param1 = window.table.item(3, 2)
    
    print(f"  功能名称: {item_func.text()}")
    print(f"  参数1: {item_param1.text()}")
    
    assert item_func.text() == "全屏找图", "功能名称应为'全屏找图'"
    assert item_param1.text().startswith("D:\\"), "参数1应以D:\\开头"
    print("  ✓ 全屏找图功能参数正确")
    
    # 测试5: 检查循环功能
    print("\n[测试5] 检查循环功能")
    loop_start_row = 8
    loop_end_row = 9
    
    item_start_func = window.table.item(loop_start_row, 1)
    item_end_func = window.table.item(loop_end_row, 1)
    
    print(f"  循环开始: {item_start_func.text()}")
    print(f"  循环结束: {item_end_func.text()}")
    
    assert item_start_func.text() == "循环开始", "应为'循环开始'"
    assert item_end_func.text() == "循环结束", "应为'循环结束'"
    print("  ✓ 循环功能正确")
    
    # 测试6: 保存脚本
    print("\n[测试6] 测试保存脚本")
    window.current_file = None
    window.save_to_file(r"D:\code\game_assistant\test_output.csv")
    
    if os.path.exists(r"D:\code\game_assistant\test_output.csv"):
        print("  ✓ 脚本保存成功")
        with open(r"D:\code\game_assistant\test_output.csv", 'r', encoding='utf-8') as f:
            lines = f.readlines()
            print(f"  保存了 {len(lines)} 行数据")
    else:
        print("  ✗ 脚本保存失败")
    
    # 测试7: 加载脚本
    print("\n[测试7] 测试加载脚本")
    try:
        window.load_script(r"D:\code\game_assistant\test_output.csv")
        print(f"  ✓ 脚本加载成功，共 {window.table.rowCount()} 行")
    except Exception as e:
        print(f"  ✗ 脚本加载失败: {e}")
    
    # 测试8: 删除行
    print("\n[测试8] 测试删除行")
    window.table.selectRow(0)
    original_count = window.table.rowCount()
    window.delete_selected_row()
    new_count = window.table.rowCount()
    
    print(f"  删除前: {original_count} 行")
    print(f"  删除后: {new_count} 行")
    assert new_count == original_count - 1, "应该删除了一行"
    print("  ✓ 删除行功能正常")
    
    # 测试9: 添加新行
    print("\n[测试9] 测试添加新行")
    before_add = window.table.rowCount()
    window.add_new_row()
    after_add = window.table.rowCount()
    
    print(f"  添加前: {before_add} 行")
    print(f"  添加后: {after_add} 行")
    assert after_add == before_add + 1, "应该添加了一行"
    print("  ✓ 添加新行功能正常")
    
    # 测试10: 检查资源管理器
    print("\n[测试10] 检查资源管理器")
    print(f"  当前目录: {window.current_dir}")
    assert window.current_dir == "D:\\", "默认目录应为D:\\"
    print("  ✓ 资源管理器默认目录正确")
    
    print("\n" + "=" * 50)
    print("所有功能测试完成！")
    print("=" * 50)
    
    # 保持窗口打开
    sys.exit(app.exec_())

if __name__ == "__main__":
    test_all_functions()