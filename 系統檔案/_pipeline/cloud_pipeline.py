# -*- coding: utf-8 -*-
"""
雲端版單字 pipeline（不需要 單字總庫.xlsx，不需要本機資料夾）

設計理念
--------
雲端 session 只能透過 Google Drive connector 一進一出搬檔案，無法掛載硬碟，
也無法把 139KB 的 單字總庫.xlsx 來回搬運（base64 會超過單次輸出上限）。

因此本腳本把「累積狀態」壓縮成兩個極小的檔案：
  系統檔案/_cloud/index_words.txt   全部已收錄單字（小寫，一行一個）→ 用來去重
  系統檔案/_cloud/meta.json         {"last_word_id":N, "last_note_number":M}
而「完整資料」則沿用既有的 單字整理表/CSV/noteNN_*.csv（Drive 上已經有了）。
單字總庫.xlsx 降級為衍生檔案，由本機 rebuild_master.py 定期合併重建。

用法
----
  python3 cloud_pipeline.py process <note.json> <workdir>

<workdir> 須事先放好（由任務從 Drive 下載）：
  <workdir>/index_words.txt
  <workdir>/meta.json
輸出寫回 <workdir>/out/：
  noteNN_YYYY-MMDD_單字.csv     → 上傳到 Drive 單字整理表/CSV/
  noteNN_YYYY-MMDD_<title>.pdf  → 上傳到 Drive 單字整理表/PDF/
  index_words.txt               → 覆蓋 Drive 系統檔案/_cloud/index_words.txt
  meta.json                     → 覆蓋 Drive 系統檔案/_cloud/meta.json
  note_backup.json              → 上傳到 Drive 系統檔案/_cloud/notes/（供本機重建 PDF/xlsx）
並在 stdout 印出一份 JSON 摘要（含每個輸出檔的 sha256 與 byte 數，供上傳後驗證）。
"""
import os, sys, csv, json, hashlib, datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vocab_pipeline import verify_sentences, _make_pdf, _safe   # 沿用既有 PDF 排版，格式完全一致


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def process(note_path, workdir):
    note = json.load(open(note_path, encoding="utf-8"))
    rows       = note["rows"]                 # [[word,pos,zh,orig,ex,syn,exam,use], ...]
    title      = note["title"]
    summary    = note["summary"]
    date       = note.get("date") or datetime.date.today().isoformat()
    video_id   = note.get("video_id", "")
    url        = note.get("url", "")
    review10   = note.get("review_top10", [])
    transcript = note.get("transcript", "")

    outdir = os.path.join(workdir, "out")
    os.makedirs(outdir, exist_ok=True)

    # ---- 讀入累積狀態 ----
    idx_path = os.path.join(workdir, "index_words.txt")
    existing = set()
    index_lines = []
    if os.path.exists(idx_path):
        with open(idx_path, encoding="utf-8") as f:
            for line in f:
                w = line.strip()
                if w:
                    index_lines.append(w)
                    existing.add(w.lower())

    meta = json.load(open(os.path.join(workdir, "meta.json"), encoding="utf-8"))
    last_word_id = int(meta["last_word_id"])
    last_note_no = int(meta["last_note_number"])
    note_name = note.get("note_name") or ("note%02d" % (last_note_no + 1))

    # ---- QC：原句必須逐字出現在字幕中 ----
    qc_bad = verify_sentences(rows, transcript) if transcript else ["(無字幕可驗證)"]

    # ---- 去重 + 接續全域編號（與 vocab_pipeline.process_note 同邏輯）----
    new_rows, gid, skipped = [], last_word_id, []
    for w in rows:
        key = w[0].strip().lower()
        if key in existing:
            skipped.append(w[0])
            continue
        gid += 1
        existing.add(key)
        index_lines.append(w[0].strip())
        new_rows.append((len(new_rows) + 1, gid) + tuple(w))

    datetag = f"{date[:4]}-{date[5:7]}{date[8:10]}"

    # ---- CSV（欄位、編碼與本機版完全一致：utf-8-sig）----
    csv_name = f"{note_name}_{datetag}_單字.csv"
    csv_path = os.path.join(outdir, csv_name)
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        wr = csv.writer(f)
        wr.writerow(["編號", "單字／片語", "詞性", "中文意思", "影片中的原句",
                     "例句", "同義字", "考試標註", "用途標註"])
        for r in new_rows:
            wr.writerow([r[0], r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9]])

    # ---- PDF（沿用 vocab_pipeline._make_pdf，橫式 A4，排版與本機版一致）----
    pdf_name = f"{note_name}_{datetag}_{_safe(title)}.pdf"
    pdf_path = os.path.join(outdir, pdf_name)
    _make_pdf(pdf_path, note_name, title, date, summary, new_rows, review10,
              source=note.get("source", "YouTube"))

    # ---- 更新累積狀態 ----
    new_idx = os.path.join(outdir, "index_words.txt")
    with open(new_idx, "w", encoding="utf-8") as f:
        f.write("\n".join(index_lines) + "\n")

    new_meta = os.path.join(outdir, "meta.json")
    meta["last_word_id"] = gid
    meta["last_note_number"] = last_note_no + 1
    meta["updated_at"] = date
    with open(new_meta, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    # ---- note 備份（去掉字幕全文以縮小體積；供本機重建 PDF / xlsx）----
    backup = {k: v for k, v in note.items() if k != "transcript"}
    backup["note_name"] = note_name
    backup["gid_range"] = [last_word_id + 1, gid]
    backup["rows_added"] = [list(r[2:]) for r in new_rows]
    bk_path = os.path.join(outdir, f"{note_name}.json")
    with open(bk_path, "w", encoding="utf-8") as f:
        json.dump(backup, f, ensure_ascii=False, indent=2)

    files = {}
    for p in (csv_path, pdf_path, new_idx, new_meta, bk_path):
        files[os.path.basename(p)] = {"path": p, "bytes": os.path.getsize(p), "sha256": _sha(p)}

    return {
        "note": note_name,
        "date": date,
        "added": len(new_rows),
        "skipped_dup": skipped,
        "gid_range": [last_word_id + 1, gid],
        "qc_mismatch": qc_bad,
        "video_id": video_id,
        "url": url,
        "title": title,
        "csv_name": csv_name,
        "pdf_name": pdf_name,
        "files": files,
    }


if __name__ == "__main__":
    if len(sys.argv) < 4 or sys.argv[1] != "process":
        print(__doc__)
        sys.exit(1)
    print(json.dumps(process(sys.argv[2], sys.argv[3]), ensure_ascii=False, indent=2))
