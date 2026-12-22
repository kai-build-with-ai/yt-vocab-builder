# -*- coding: utf-8 -*-
"""
每日間隔複習產生器
依「加入日期」用間隔重複(SRS)挑出今天到期的單字，產生克漏字複習單。
間隔：加入後第 1、3、7、14、30 天複習（可調 INTERVALS）。
用法： python3 daily_review.py [YYYY-MM-DD]
輸出： 每日複習/今日複習_YYYY-MM-DD.md
可用環境變數 VOCAB_WORKSPACE 覆寫工作資料夾根目錄。
"""
import os, sys, re, datetime, random

INTERVALS = [1, 3, 7, 14, 30]
MAX_ITEMS = 25

def _root():
    return os.environ.get("VOCAB_WORKSPACE") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ROOT = _root()
MASTER = os.path.join(ROOT, "單字總庫.xlsx")
REVIEW_DIR = os.path.join(ROOT, "每日複習")

def cloze(sentence, word):
    core = word.strip().split()[0] if word.split() else word
    try:
        return re.compile(re.escape(core), re.I).sub("_____", sentence, count=1)
    except Exception:
        return sentence

def run(today=None):
    import openpyxl
    today = datetime.date.fromisoformat(today) if today else datetime.date.today()
    wb = openpyxl.load_workbook(MASTER)
    ws = wb["master"]
    due = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        if not row[1] or not row[10]:
            continue
        try:
            added = datetime.date.fromisoformat(str(row[10])[:10])
        except Exception:
            continue
        age = (today - added).days
        if age in INTERVALS:
            milestone = age
            due.append({"word":row[1],"pos":row[2],"zh":row[3],"orig":row[4],
                        "ex":row[5],"syn":row[6],"exam":row[7],"src":row[9],
                        "age":age,"milestone":milestone})
    # 較久的里程碑優先，數量上限
    due.sort(key=lambda d: -d["milestone"])
    capped = due[:MAX_ITEMS]

    os.makedirs(REVIEW_DIR, exist_ok=True)
    out = os.path.join(REVIEW_DIR, f"今日複習_{today.isoformat()}.md")
    lines = []
    lines.append(f"# 今日複習　{today.isoformat()}\n")
    if not capped:
        lines.append("今天沒有到期的單字 🎉（依間隔重複規則，第 1/3/7/14/30 天才會排複習）\n")
        open(out,"w",encoding="utf-8").write("\n".join(lines))
        return {"out":out, "due":0}

    lines.append(f"今天有 **{len(capped)}** 個到期單字（總到期 {len(due)} 個，顯示前 {len(capped)} 個）。先做克漏字，再對答案。\n")
    lines.append("## 第一部分：克漏字（先別看答案）\n")
    for i, d in enumerate(capped, 1):
        lines.append(f"{i}. （{d['zh']}）{cloze(d['orig'], d['word'])}")
    lines.append("\n## 第二部分：中翻英自我測驗\n")
    for i, d in enumerate(capped, 1):
        lines.append(f"{i}. {d['zh']}　→ ____________（{d['pos']}）")
    lines.append("\n---\n## 解答\n")
    lines.append("| # | 單字 | 詞性 | 中文 | 同義字 | 距加入 |")
    lines.append("|---|------|------|------|--------|--------|")
    for i, d in enumerate(capped, 1):
        lines.append(f"| {i} | **{d['word']}** | {d['pos']} | {d['zh']} | {d['syn']} | 第 {d['milestone']} 天 |")
    open(out,"w",encoding="utf-8").write("\n".join(lines))
    return {"out":out, "due":len(capped), "total_due":len(due)}

if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else None
    print(run(arg))
