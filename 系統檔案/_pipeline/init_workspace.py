# -*- coding: utf-8 -*-
"""
第一次使用前執行一次：建立資料夾結構和空白的 單字總庫.xlsx

用法
----
  python3 init_workspace.py
可用環境變數 VOCAB_WORKSPACE 指定工作資料夾根目錄（預設是本 repo 根目錄）。
已經存在的檔案不會被覆蓋，可安全重複執行。
"""
import os, sys

def _root():
    return os.environ.get("VOCAB_WORKSPACE") or os.path.dirname(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

ROOT = _root()
MASTER = os.path.join(ROOT, "單字總庫.xlsx")
HEADERS = ["編號", "單字／片語", "詞性", "中文意思", "影片中的原句", "例句",
           "同義字", "考試標註", "用途標註", "來源 note", "加入日期"]
FOLDERS = [
    os.path.join("單字整理表", "PDF"),
    os.path.join("單字整理表", "CSV"),
    "每日複習",
    os.path.join("系統檔案", "待處理字幕", "已處理"),
]


def run():
    import openpyxl
    from openpyxl.styles import Font
    for f in FOLDERS:
        os.makedirs(os.path.join(ROOT, f), exist_ok=True)

    if os.path.exists(MASTER):
        print(f"已存在，略過：{MASTER}")
        return

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "master"
    ws.append(HEADERS)
    for c in ws[1]:
        c.font = Font(bold=True)
    ws.freeze_panes = "A2"

    meta = wb.create_sheet("_meta")
    meta.append(["key", "value"])
    meta.append(["last_word_id", 0])
    meta.append(["last_note_number", 0])
    wb.save(MASTER)
    print(f"已建立：{MASTER}")


if __name__ == "__main__":
    run()
