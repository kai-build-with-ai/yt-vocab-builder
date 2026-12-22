# -*- coding: utf-8 -*-
"""
雲端版每日複習單產生器（不需要 單字總庫.xlsx）

與本機版 daily_review.py 的差別只有「資料來源」：
  本機版：讀 單字總庫.xlsx 的 master 分頁，用「加入日期」欄位算間隔
  雲端版：讀 單字整理表/CSV/noteNN_YYYY-MMDD_單字.csv，日期直接取自檔名
兩者輸出的 Markdown 格式、間隔規則(1/3/7/14/30 天)、上限 25 筆完全相同。

用法
----
  # 步驟一：先問今天需要哪幾個日期的資料（任務據此決定要從 Drive 下載哪些 CSV）
  python3 cloud_review.py due [YYYY-MM-DD]
    → 印出 {"today":..., "due_dates":[...]}  最多 5 個日期

  # 步驟二：把對應的 noteNN_*.csv 放進 <csvdir> 之後產生複習單
  python3 cloud_review.py build <csvdir> <outdir> [YYYY-MM-DD]
    → 產出 <outdir>/今日複習_YYYY-MM-DD.md
"""
import os, re, sys, csv, json, datetime

INTERVALS = [1, 3, 7, 14, 30]
MAX_ITEMS = 25

FNAME_RE = re.compile(r"^(note\d+)_(\d{4})-(\d{2})(\d{2})_單字\.csv$")


def due_dates(today=None):
    today = datetime.date.fromisoformat(today) if today else datetime.date.today()
    return today, [(today - datetime.timedelta(days=d)).isoformat() for d in INTERVALS]


def cloze(sentence, word):
    core = word.strip().split()[0] if word.split() else word
    try:
        return re.compile(re.escape(core), re.I).sub("_____", sentence, count=1)
    except Exception:
        return sentence


def _parse(fname):
    """noteNN_YYYY-MMDD_單字.csv → (note_name, 'YYYY-MM-DD')，不符命名則回 None"""
    m = FNAME_RE.match(fname)
    if not m:
        return None
    note, y, mo, d = m.groups()
    return note, f"{y}-{mo}-{d}"


def build(csvdir, outdir, today=None):
    today, dues = due_dates(today)
    want = {d: INTERVALS[i] for i, d in enumerate(dues)}

    items = []
    for fname in sorted(os.listdir(csvdir)):
        parsed = _parse(fname)
        if not parsed:
            continue
        note, date = parsed
        if date not in want:
            continue
        age = want[date]
        with open(os.path.join(csvdir, fname), encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                w = (row.get("單字／片語") or "").strip()
                if not w:
                    continue
                items.append({
                    "word": w,
                    "pos":  row.get("詞性", ""),
                    "zh":   row.get("中文意思", ""),
                    "orig": row.get("影片中的原句", ""),
                    "ex":   row.get("例句", ""),
                    "syn":  row.get("同義字", ""),
                    "exam": row.get("考試標註", ""),
                    "src":  note,
                    "milestone": age,
                })

    items.sort(key=lambda d: -d["milestone"])
    capped = items[:MAX_ITEMS]

    os.makedirs(outdir, exist_ok=True)
    out = os.path.join(outdir, f"今日複習_{today.isoformat()}.md")
    lines = [f"# 今日複習　{today.isoformat()}\n"]

    if not capped:
        lines.append("今天沒有到期的單字 🎉（依間隔重複規則，第 1/3/7/14/30 天才會排複習）\n")
        open(out, "w", encoding="utf-8").write("\n".join(lines))
        return {"out": out, "due": 0, "due_dates": dues}

    lines.append(f"今天有 **{len(capped)}** 個到期單字（總到期 {len(items)} 個，顯示前 {len(capped)} 個）。先做克漏字，再對答案。\n")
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

    open(out, "w", encoding="utf-8").write("\n".join(lines))
    return {"out": out, "due": len(capped), "total_due": len(items), "due_dates": dues}


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "due":
        today, dues = due_dates(sys.argv[2] if len(sys.argv) > 2 else None)
        print(json.dumps({"today": today.isoformat(), "due_dates": dues}, ensure_ascii=False))
    elif cmd == "build" and len(sys.argv) >= 4:
        print(json.dumps(build(sys.argv[2], sys.argv[3],
                               sys.argv[4] if len(sys.argv) > 4 else None),
                         ensure_ascii=False, indent=2))
    else:
        print(__doc__)
