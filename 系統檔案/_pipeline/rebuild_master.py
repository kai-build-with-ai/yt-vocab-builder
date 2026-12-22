# -*- coding: utf-8 -*-
"""
本機合併器：把雲端任務產生的 note 併回 單字總庫.xlsx

雲端 session 搬不動 139KB 的 xlsx，所以雲端只產出輕量檔案（note CSV / PDF /
複習單 / _cloud/noteNN.json）。這支腳本在你自己的電腦上執行，把還沒併入的 note
補寫進 單字總庫.xlsx，並補產任何缺漏的 PDF。可以重複執行，具備冪等性
（已併入的 note 會自動略過）。

用法
----
  python3 rebuild_master.py            # 檢查並合併
  python3 rebuild_master.py --dry-run  # 只報告，不寫入
可用環境變數 VOCAB_WORKSPACE 覆寫工作資料夾根目錄。
"""
import os, sys, json, datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vocab_pipeline import _make_pdf, _safe

def _root():
    return os.environ.get("VOCAB_WORKSPACE") or os.path.dirname(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

ROOT      = _root()
MASTER    = os.path.join(ROOT, "單字總庫.xlsx")
NOTES_DIR = os.path.join(ROOT, "系統檔案", "_cloud", "notes")
PDF_DIR   = os.path.join(ROOT, "單字整理表", "PDF")
LOG       = os.path.join(ROOT, "系統檔案", "processed_videos.csv")


def run(dry=False):
    import openpyxl, csv
    if not os.path.isdir(NOTES_DIR):
        return {"status": "no_cloud_notes", "merged": []}

    wb = openpyxl.load_workbook(MASTER)
    ws = wb["master"]

    have_notes, have_words = set(), set()
    for row in ws.iter_rows(min_row=2, values_only=True):
        if row[9]:
            have_notes.add(str(row[9]).strip())
        if row[1]:
            have_words.add(str(row[1]).strip().lower())

    meta = wb["_meta"]
    mrow = {meta.cell(r, 1).value: r for r in range(2, meta.max_row + 1) if meta.cell(r, 1).value}
    last_word_id = int(meta.cell(mrow["last_word_id"], 2).value)
    last_note_no = int(meta.cell(mrow["last_note_number"], 2).value)

    merged, pdfs_made = [], []
    for fname in sorted(os.listdir(NOTES_DIR)):
        if not fname.endswith(".json"):
            continue
        note = json.load(open(os.path.join(NOTES_DIR, fname), encoding="utf-8"))
        name = note.get("note_name") or os.path.splitext(fname)[0]
        if name in have_notes:
            continue

        date = note.get("date") or datetime.date.today().isoformat()
        rows = note.get("rows_added") or note.get("rows") or []

        added = []
        for w in rows:
            key = str(w[0]).strip().lower()
            if key in have_words:
                continue
            last_word_id += 1
            have_words.add(key)
            ws.append([last_word_id, w[0], w[1], w[2], w[3], w[4], w[5], w[6], w[7], name, date])
            added.append((len(added) + 1, last_word_id) + tuple(w))

        last_note_no = max(last_note_no, int(name.replace("note", "") or 0))
        merged.append({"note": name, "date": date, "added": len(added)})

        # 缺 PDF 就補產（雲端上傳失敗時的保險）
        datetag = f"{date[:4]}-{date[5:7]}{date[8:10]}"
        pdf_path = os.path.join(PDF_DIR, f"{name}_{datetag}_{_safe(note.get('title',''))}.pdf")
        if added and not os.path.exists(pdf_path) and not dry:
            os.makedirs(PDF_DIR, exist_ok=True)
            _make_pdf(pdf_path, name, note.get("title", ""), date,
                      note.get("summary", ""), added, note.get("review_top10", []),
                      source=note.get("source", "YouTube"))
            pdfs_made.append(os.path.basename(pdf_path))

        # 補寫 processed_videos.csv
        if added and not dry:
            seen = set()
            if os.path.exists(LOG):
                with open(LOG, encoding="utf-8-sig") as f:
                    seen = {r[0] for r in csv.reader(f) if r}
            if name not in seen:
                with open(LOG, "a", newline="", encoding="utf-8-sig") as f:
                    csv.writer(f).writerow([name, note.get("video_id", ""), note.get("url", ""),
                                            note.get("title", ""), date, len(added)])

    if merged and not dry:
        meta.cell(mrow["last_word_id"], 2).value = last_word_id
        meta.cell(mrow["last_note_number"], 2).value = last_note_no
        wb.save(MASTER)

    return {"status": "ok", "dry_run": dry, "merged": merged,
            "pdfs_generated": pdfs_made,
            "last_word_id": last_word_id, "last_note_number": last_note_no}


if __name__ == "__main__":
    print(json.dumps(run("--dry-run" in sys.argv), ensure_ascii=False, indent=2))
