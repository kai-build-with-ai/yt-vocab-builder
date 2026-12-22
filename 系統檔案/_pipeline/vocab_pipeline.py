# -*- coding: utf-8 -*-
"""
單字 pipeline 核心
功能：
  - detect_unique(text)        通用重複偵測（有些頻道會重播片段，字幕常重複兩遍）
  - verify_sentences(rows,txt) 原句逐字驗證 QC
  - process_note(note_dict)    去重→接編號→append master→產 PDF(橫式,含Top10複習)→產 CSV→寫 log

用法（CLI）：
  python3 vocab_pipeline.py process note.json [字幕.txt]   # 附字幕檔會自動做原句檢查
  python3 vocab_pipeline.py verify  note.json [字幕.txt]   # 只跑原句驗證
note.json 結構見 README 或 examples/sample_note.json。
可用環境變數 VOCAB_WORKSPACE 覆寫工作資料夾根目錄（測試用）。
資料夾結構（成品優先）：
  <根>/單字整理表/PDF, /單字整理表/CSV, /每日複習, /單字總庫.xlsx,
  <根>/系統檔案/_pipeline, /系統檔案/待處理字幕, /系統檔案/processed_videos.csv
"""
import os, sys, csv, re, json, datetime

def _root():
    env = os.environ.get("VOCAB_WORKSPACE")
    if env:
        return env
    # 腳本位於 <根>/系統檔案/_pipeline/ → 往上三層即工作資料夾根目錄
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

ROOT      = _root()
MASTER    = os.path.join(ROOT, "單字總庫.xlsx")
PDF_DIR   = os.path.join(ROOT, "單字整理表", "PDF")
CSV_DIR   = os.path.join(ROOT, "單字整理表", "CSV")
LOG       = os.path.join(ROOT, "系統檔案", "processed_videos.csv")
CACHE_DIR = os.path.join(ROOT, "系統檔案", "待處理字幕")
REVIEW_DIR= os.path.join(ROOT, "每日複習")

# ---------- 文字工具 ----------
def _norm(s):
    s = (s or "").lower()
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s

def detect_unique(text):
    """偵測字幕是否整段重複播放，回傳 (唯一字幕, 是否截斷, 重複起點index)。
    通用作法：取開頭一段 shingle，找它第二次出現的位置；若出現在 30% 之後，
    視為重播，取前半為唯一內容。"""
    t = re.sub(r"\s+", " ", (text or "")).strip()
    n = len(t)
    if n < 400:
        return t, False, -1
    # 有些頻道會把片段重播一次，字幕會重複兩遍；用開頭第 5~85 字當特徵（避開開場雜訊）
    shingle = t[5:85]
    if len(shingle) < 40:
        return t, False, -1
    # 從特徵字串結束後開始找它的下一次出現；若出現在 30% 之後即視為重播
    second = t.find(shingle, len(shingle) + 10)
    if second != -1 and second > 0.30 * n:
        return t[:second].strip(), True, second
    return t, False, -1

def verify_sentences(rows, transcript):
    """檢查每個原句是否逐字（正規化後）出現在字幕中。回傳 mismatch 清單。"""
    nt = _norm(transcript)
    bad = []
    for r in rows:
        word, orig = r[0], r[3]
        parts = [p for p in re.split(r"\.\.\.|…", orig) if _norm(p)]
        ok = all(_norm(p) in nt for p in parts) if parts else False
        if not ok:
            bad.append(word)
    return bad

# ---------- 主流程 ----------
def _next_note_name(last_note_number):
    return "note%02d" % (last_note_number + 1)

def process_note(note):
    import openpyxl
    rows      = note["rows"]                  # [[word,pos,zh,orig,ex,syn,exam,use], ...]
    title     = note["title"]
    summary   = note["summary"]
    date      = note.get("date") or datetime.date.today().isoformat()
    video_id  = note.get("video_id", "")
    url       = note.get("url", "")
    review10  = note.get("review_top10", [])  # [{word,category,reason}]
    transcript= note.get("transcript", "")

    wb = openpyxl.load_workbook(MASTER)
    ws = wb["master"]
    existing = set()
    for row in ws.iter_rows(min_row=2, values_only=True):
        if row[1]:
            existing.add(str(row[1]).strip().lower())
    meta = wb["_meta"]; mrow = {}
    for r in range(2, meta.max_row+1):
        k = meta.cell(r,1).value
        if k: mrow[k] = r
    last_word_id = int(meta.cell(mrow["last_word_id"],2).value)
    last_note_no = int(meta.cell(mrow["last_note_number"],2).value)
    note_name = note.get("note_name") or _next_note_name(last_note_no)

    # QC：原句驗證
    qc_bad = verify_sentences(rows, transcript) if transcript else ["(無字幕可驗證)"]

    new_rows, gid, skipped = [], last_word_id, []
    for w in rows:
        if w[0].strip().lower() in existing:
            skipped.append(w[0]); continue
        gid += 1
        existing.add(w[0].strip().lower())
        ws.append([gid, w[0], w[1], w[2], w[3], w[4], w[5], w[6], w[7], note_name, date])
        new_rows.append((len(new_rows)+1, gid)+tuple(w))

    meta.cell(mrow["last_word_id"],2).value = gid
    meta.cell(mrow["last_note_number"],2).value = last_note_no + 1
    wb.save(MASTER)

    # CSV
    os.makedirs(CSV_DIR, exist_ok=True)
    csv_path = os.path.join(CSV_DIR, f"{note_name}_{date.replace('-','')[:4]}-{date[5:7]}{date[8:10]}_單字.csv")
    with open(csv_path,"w",newline="",encoding="utf-8-sig") as f:
        wr = csv.writer(f)
        wr.writerow(["編號","單字／片語","詞性","中文意思","影片中的原句","例句","同義字","考試標註","用途標註"])
        for r in new_rows:
            wr.writerow([r[0], r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9]])

    # PDF
    pdf_path = os.path.join(PDF_DIR, f"{note_name}_{date.replace('-','')[:4]}-{date[5:7]}{date[8:10]}_{_safe(title)}.pdf")
    os.makedirs(PDF_DIR, exist_ok=True)
    _make_pdf(pdf_path, note_name, title, date, summary, new_rows, review10,
              source=note.get("source", "YouTube"))

    # log
    new_log = not os.path.exists(LOG)
    with open(LOG,"a",newline="",encoding="utf-8-sig") as f:
        wr = csv.writer(f)
        if new_log: wr.writerow(["note","video_id","url","title","date","words_added"])
        wr.writerow([note_name, video_id, url, title, date, len(new_rows)])

    return {"note": note_name, "added": len(new_rows), "skipped_dup": skipped,
            "gid_range": (last_word_id+1, gid), "qc_mismatch": qc_bad,
            "pdf": pdf_path, "csv": csv_path}

def _safe(s):
    return re.sub(r'[\\/:*?"<>|]', '', s)[:40].strip()

def _make_pdf(out_pdf, note_name, title, date, summary, rows, review10, source="YouTube"):
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.units import mm
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, KeepTogether
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    try: pdfmetrics.registerFont(UnicodeCIDFont('STSong-Light'))
    except Exception: pass
    CJ, EN = 'STSong-Light', 'Helvetica'

    h1  = ParagraphStyle('h1', fontName=CJ, fontSize=16, leading=20, spaceAfter=4)
    sub = ParagraphStyle('sub',fontName=CJ, fontSize=9, leading=13, textColor=colors.HexColor('#555'), spaceAfter=10)
    h2  = ParagraphStyle('h2', fontName=CJ, fontSize=12, leading=16, spaceBefore=8, spaceAfter=4, textColor=colors.HexColor('#1a3c6e'))
    body= ParagraphStyle('body',fontName=CJ, fontSize=10, leading=14, spaceAfter=8)
    cell= ParagraphStyle('cell',fontName=CJ, fontSize=8, leading=10)
    cEn = ParagraphStyle('cEn', fontName=EN, fontSize=8, leading=9.5)
    hc  = ParagraphStyle('hc',  fontName=CJ, fontSize=8.5, leading=10, textColor=colors.white)
    rv  = ParagraphStyle('rv',  fontName=CJ, fontSize=9, leading=12.5, spaceAfter=2, leftIndent=6)

    def emoji_strip(s): return re.sub(r'[^\w\s一-鿿／/。，、！？().:;\-–]', '', s).strip()
    def boldt(sent, word):
        core = word.replace("one's","").strip().split()[0] if word.split() else word
        try: return re.compile(re.escape(core), re.I).sub(lambda m:"<b>%s</b>"%m.group(0), sent, count=1)
        except Exception: return sent

    doc = SimpleDocTemplate(out_pdf, pagesize=landscape(A4),
                            leftMargin=12*mm, rightMargin=10*mm, topMargin=12*mm, bottomMargin=10*mm)
    E = []
    E.append(Paragraph(f"{note_name} 英文單字整理", h1))
    E.append(Paragraph(f"來源主題：{title} │ 日期：{date} │ 收錄單字：{len(rows)} 個 │ 來源：{source}", sub))
    E.append(Paragraph("影片主題", h2))
    E.append(Paragraph(summary, body))
    E.append(Paragraph("單字清單（依影片出現順序）", h2))
    header = [Paragraph(x, hc) for x in ["#","單字／片語","詞性","中文意思","影片中的原句","例句","同義字","考試標註","用途標註"]]
    data = [header]
    for r in rows:
        local, gid, word, pos, zh, orig, ex, syn, exam, use = r
        data.append([Paragraph(str(local),cEn), Paragraph(word,cEn), Paragraph(pos,cell),
                     Paragraph(zh,cell), Paragraph(boldt(orig,word),cEn), Paragraph(ex,cEn),
                     Paragraph(syn,cEn), Paragraph(exam,cell), Paragraph(emoji_strip(use),cell)])
    t = Table(data, colWidths=[22,84,40,96,200,196,80,58,42], repeatRows=1)
    t.setStyle(TableStyle([
        ('BACKGROUND',(0,0),(-1,0),colors.HexColor('#1a3c6e')),
        ('GRID',(0,0),(-1,-1),0.4,colors.HexColor('#ccc')),
        ('VALIGN',(0,0),(-1,-1),'TOP'),
        ('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#f4f7fb')]),
        ('TOPPADDING',(0,0),(-1,-1),2.5),('BOTTOMPADDING',(0,0),(-1,-1),2.5),
        ('LEFTPADDING',(0,0),(-1,-1),3),('RIGHTPADDING',(0,0),(-1,-1),3),
    ]))
    E.append(t)

    if review10:
        groups = {"考試準備":[], "口說強化":[], "寫作提升":[]}
        for it in review10:
            groups.setdefault(it.get("category","考試準備"), []).append(it)
        rv_data = [[Paragraph("類別", hc), Paragraph("單字／片語", hc), Paragraph("推薦原因", hc)]]
        span_cmds = []
        rownum = 1
        for g, items in groups.items():
            if not items: continue
            start = rownum
            for i, it in enumerate(items):
                rv_data.append([
                    Paragraph(g if i == 0 else "", cell),
                    Paragraph(it.get('word',''), cEn),
                    Paragraph(it.get('reason',''), cell),
                ])
                rownum += 1
            if rownum - start > 1:
                span_cmds.append(('SPAN', (0, start), (0, rownum-1)))
        rt = Table(rv_data, colWidths=[90, 150, 578], repeatRows=1)
        rt.setStyle(TableStyle([
            ('BACKGROUND',(0,0),(-1,0),colors.HexColor('#1a3c6e')),
            ('GRID',(0,0),(-1,-1),0.4,colors.HexColor('#ccc')),
            ('VALIGN',(0,0),(-1,-1),'TOP'),
            ('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#f4f7fb')]),
            ('TOPPADDING',(0,0),(-1,-1),3),('BOTTOMPADDING',(0,0),(-1,-1),3),
            ('LEFTPADDING',(0,0),(-1,-1),4),('RIGHTPADDING',(0,0),(-1,-1),4),
        ] + span_cmds))
        E.append(KeepTogether([Paragraph("重點複習清單（最值得熟記的 10 個）", h2), Spacer(1,4), rt]))
    doc.build(E)
    return out_pdf

# ---------- CLI ----------
if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd in ("process","verify") and len(sys.argv) > 2:
        note = json.load(open(sys.argv[2], encoding="utf-8"))
        # 可選第三個參數：字幕檔路徑，用來做「原句逐字檢查」
        if len(sys.argv) > 3 and os.path.exists(sys.argv[3]):
            raw = open(sys.argv[3], encoding="utf-8").read()
            note["transcript"] = detect_unique(raw)[0]
        if cmd == "verify":
            print("QC mismatch:", verify_sentences(note["rows"], note.get("transcript","")))
        else:
            res = process_note(note)
            print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(__doc__)
