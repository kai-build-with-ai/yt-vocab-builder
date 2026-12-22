#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
取 YouTube 自動字幕 → 存成 待處理_NN_<video_id>.txt，並補寫 _manifest.csv

為什麼用 yt-dlp
---------------
YouTube 已經把字幕的程式化取用關掉了（2026-09 實測）：
  - timedtext 端點      → HTTP 200 但 body 為空
  - get_transcript API  → HTTP 400
所以字幕要在「你自己的電腦」用 yt-dlp 抓（它會處理 YouTube 的 JS 驗證）。

前置作業（只需做一次）
----------------------
  macOS:   brew install yt-dlp
  Windows: winget install yt-dlp
  其他:    pip install yt-dlp

用法（在本資料夾執行）
----------------------
  python3 fetch_subs.py --all --playlist <播放清單網址>   # 整個清單，還沒抓過的全抓
  python3 fetch_subs.py --all --dry-run                  # 先看會抓哪些
  python3 fetch_subs.py --all --limit 30                 # 只抓接下來 30 部
  python3 fetch_subs.py <video_id> ...                   # 自己指定影片

播放清單網址也可以用環境變數 YT_PLAYLIST 設定，就不用每次輸入 --playlist。

編號與處理順序
--------------
playlist_order 等於影片在播放清單裡的位置。處理時挑 status=pending 且
playlist_order 最小的那筆，所以清單越前面的影片越先處理。

冪等性：manifest / processed_videos.csv 裡已有的 video_id、或
待處理_NN_<id>.txt 已存在，都會自動略過，可安全重複執行。
"""
import os, sys, csv, json, re, subprocess, tempfile, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
WS   = os.path.dirname(HERE)                      # 系統檔案/
PEND = os.path.join(WS, "待處理字幕")
MANIFEST = os.path.join(PEND, "_manifest.csv")

PLAYLIST = os.environ.get("YT_PLAYLIST", "")   # 或用 --playlist <網址> 指定


def have_ytdlp():
    try:
        subprocess.run(["yt-dlp", "--version"], capture_output=True, check=True)
        return True
    except Exception:
        return False


PROCESSED = os.path.join(WS, "processed_videos.csv")


def known_video_ids():
    """
    已經碰過的 video_id → 一律略過。同時查三個來源：
      _manifest.csv         快取紀錄
      processed_videos.csv  已完成的 note 紀錄
      待處理字幕/ 與 已處理/ 的檔名
    """
    ids = set()

    for path, col in ((MANIFEST, "video_id"), (PROCESSED, "video_id")):
        if os.path.exists(path):
            with open(path, encoding="utf-8-sig") as f:
                for row in csv.DictReader(f):
                    vid = (row.get(col) or "").strip()
                    if vid:
                        ids.add(vid)

    for folder in (PEND, os.path.join(PEND, "已處理")):
        if os.path.isdir(folder):
            for fn in os.listdir(folder):
                m = re.match(r"待處理_.+?_(.+)\.txt$", fn)
                if m:
                    ids.add(m.group(1))
    return ids


def enumerate_playlist(url):
    """用 yt-dlp 列出整個清單：[(position, video_id, title), ...]"""
    p = subprocess.run(
        ["yt-dlp", "--flat-playlist", "--no-warnings",
         "--print", "%(playlist_index)s\t%(id)s\t%(title)s", url],
        capture_output=True, text=True)
    out = []
    for line in p.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) >= 2 and parts[0].strip().isdigit():
            out.append((int(parts[0]), parts[1].strip(),
                        (parts[2] if len(parts) > 2 else "").strip()))
    return out


def fetch_subs(video_id, outdir):
    url = "https://www.youtube.com/watch?v=" + video_id
    for fmt in ("json3", "vtt"):
        subprocess.run([
            "yt-dlp", "--skip-download", "--no-warnings",
            "--write-auto-subs", "--sub-langs", "en",
            "--sub-format", fmt,
            "-o", os.path.join(outdir, "%(id)s.%(ext)s"),
            url,
        ], capture_output=True)
        for f in os.listdir(outdir):
            if f.startswith(video_id) and f.endswith(("." + fmt, ".en." + fmt)):
                return os.path.join(outdir, f), fmt
    return None, None


def json3_to_text(path):
    j = json.load(open(path, encoding="utf-8"))
    parts = []
    for ev in j.get("events", []):
        if "segs" in ev:
            parts.append("".join(s.get("utf8", "") for s in ev["segs"]))
    return " ".join(parts)


def vtt_to_text(path):
    """自動字幕的 vtt 是滾動式、每行會重複，需要去重。"""
    lines, seen = [], set()
    for raw in open(path, encoding="utf-8"):
        s = raw.strip()
        if (not s or s.startswith(("WEBVTT", "Kind:", "Language:", "NOTE"))
                or "-->" in s or s.isdigit()):
            continue
        s = re.sub(r"<[^>]+>", "", s).strip()
        if s and s not in seen:
            seen.add(s)
            lines.append(s)
    return " ".join(lines)


def clean(text):
    return re.sub(r"\s+", " ", text.replace("​", "").replace("\xa0", " ")).strip()


def append_manifest(order, vid, title, txt_name):
    newfile = not os.path.exists(MANIFEST)
    with open(MANIFEST, "a", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        if newfile:
            w.writerow(["cached_at", "video_id", "url", "title",
                        "playlist_order", "status", "txt_file"])
        w.writerow([datetime.date.today().isoformat(), vid,
                    f"https://www.youtube.com/watch?v={vid}", title,
                    order, "pending", txt_name])


def main():
    argv  = sys.argv[1:]
    dry   = "--dry-run" in argv
    do_all = "--all" in argv
    limit = None
    if "--limit" in argv:
        try:
            limit = int(argv[argv.index("--limit") + 1])
        except Exception:
            sys.exit("--limit 後面要接數字")
    playlist = PLAYLIST
    if "--playlist" in argv:
        try:
            playlist = argv[argv.index("--playlist") + 1]
        except Exception:
            sys.exit("--playlist 後面要接播放清單網址")
    skip = {playlist}
    explicit = [a for a in argv if not a.startswith("--") and not a.isdigit() and a not in skip]

    if not have_ytdlp():
        sys.exit("找不到 yt-dlp。請先安裝：brew install yt-dlp（或 pip install yt-dlp）")

    known = known_video_ids()

    if do_all:
        if not playlist:
            sys.exit("請用 --playlist <網址> 或環境變數 YT_PLAYLIST 指定播放清單")
        print("列舉播放清單…")
        entries = enumerate_playlist(playlist)
        if not entries:
            sys.exit("yt-dlp 列不出清單內容，請確認網路或清單網址")
        print(f"清單共 {len(entries)} 部，已有 {len(known)} 部，"
              f"待抓 {sum(1 for p,v,t in entries if v not in known)} 部\n")
        todo = [(p, v, t) for p, v, t in entries if v not in known]
    elif explicit:
        todo = [(None, v, "") for v in explicit if v not in known]
    else:
        sys.exit("請指定 --all 或影片 ID。用法見檔頭說明。")

    if limit:
        todo = todo[:limit]

    os.makedirs(PEND, exist_ok=True)
    done, failed = [], []

    for i, (order, vid, title) in enumerate(todo, 1):
        nn = f"{order:02d}" if order else "xx"
        name = f"待處理_{nn}_{vid}.txt"
        out = os.path.join(PEND, name)

        if dry:
            print(f"  [{i}/{len(todo)}] order {nn}  {vid}  {title[:50]}")
            continue

        print(f"  [{i}/{len(todo)}] order {nn}  {vid} …", end="", flush=True)
        with tempfile.TemporaryDirectory() as td:
            path, fmt = fetch_subs(vid, td)
            if not path:
                print(" 取不到英文字幕")
                failed.append((nn, vid, "無英文字幕"))
                continue
            text = clean(json3_to_text(path) if fmt == "json3" else vtt_to_text(path))

        if len(text) < 500:
            print(f" 字幕過短（{len(text)}）")
            failed.append((nn, vid, f"字幕過短 {len(text)} 字元"))
            continue

        with open(out, "w", encoding="utf-8") as f:
            f.write(text)
        wc = len(text.split())
        append_manifest(order or "", vid, title, name)
        done.append((nn, vid, title, wc))
        print(f" {wc} words")

    print(f"\n=== 完成 {len(done)} 部 ===")
    for nn, vid, title, wc in done:
        print(f"  order {nn}  {vid}  {wc:>6} words  {title[:45]}")
    if failed:
        print(f"\n=== 失敗 {len(failed)} 部 ===")
        for nn, vid, why in failed:
            print(f"  order {nn}  {vid}  {why}")
    if done:
        tot = sum(d[3] for d in done)
        print(f"\n總計 {tot:,} words，存到：{PEND}")


if __name__ == "__main__":
    main()
