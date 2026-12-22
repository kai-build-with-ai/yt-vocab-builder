# YT 英文單字整理器（yt-vocab-builder）

把 YouTube 英文影片變成單字學習表。

丟一個播放清單進去，它會幫你：

1. 抓下每部影片的英文字幕
2. 請 AI 挑出中高級（CEFR B2–C1）單字和片語，標註多益／雅思／托福
3. 自動去掉學過的字，存進一個 Excel「單字總庫」
4. 每部影片產出一份 **PDF 單字表**（橫式 A4，可列印）＋ **CSV**
5. 每天產出一份 **複習單**，照第 1、3、7、14、30 天的間隔幫你複習

成品長這樣：[`examples/sample_單字表.pdf`](examples/sample_單字表.pdf)、[`examples/sample_今日複習.md`](examples/sample_今日複習.md)

| 單字／片語 | 詞性 | 中文意思 | 影片中的原句 | 例句 | 同義字 | 考試標註 | 用途標註 |
|---|---|---|---|---|---|---|---|
| allocate | 動詞 | 分配、撥出 | …struggle to **allocate** your limited resources | The school allocated extra funds to the library. | assign, distribute | TOEIC / IELTS 高頻 | ✍️ 正式書寫 |

---

## 它是怎麼運作的

```
YouTube 播放清單
   │  ① fetch_subs.py（用 yt-dlp 抓字幕）
   ▼
系統檔案/待處理字幕/待處理_NN_<影片ID>.txt
   │  ② 把字幕 + extract_to_json_prompt.md 貼給 AI → 得到 note.json
   ▼
note.json
   │  ③ vocab_pipeline.py（去重、編號、檢查原句、產出檔案）
   ▼
單字整理表/PDF、單字整理表/CSV、單字總庫.xlsx
   │  ④ daily_review.py（每天跑一次）
   ▼
每日複習/今日複習_YYYY-MM-DD.md
```

**為什麼第 ② 步要用 AI？** 挑單字、寫中文意思和例句需要判斷力，程式做不好。這裡不綁定任何一家 AI，Claude、ChatGPT、Gemini 都可以。程式負責其他所有雜事，並且會檢查 AI 抄的「影片原句」是不是真的出現在字幕裡，避免 AI 亂編。

---

## 教學：從零開始

### 0. 你需要準備

- 一台電腦（Mac / Windows / Linux 都可以）
- Python 3.9 以上（終端機輸入 `python3 --version` 確認）
- 任何一個 AI 對話工具（Claude、ChatGPT…）

### 1. 下載這個專案

```bash
git clone https://github.com/kai-build-with-ai/yt-vocab-builder.git
cd yt-vocab-builder
```

不會用 git 的話：在本頁按綠色 **Code** 按鈕 → **Download ZIP**，解壓縮後在終端機 `cd` 進資料夾。

### 2. 安裝需要的工具

```bash
pip3 install -r requirements.txt
```

再安裝抓字幕用的 yt-dlp（三選一）：

```bash
brew install yt-dlp      # Mac（有裝 Homebrew）
winget install yt-dlp    # Windows
pip3 install yt-dlp      # 其他
```

### 3. 建立資料夾和空白的單字總庫（只做一次）

```bash
python3 系統檔案/_pipeline/init_workspace.py
```

會建立 `單字總庫.xlsx`、`單字整理表/`、`每日複習/`、`系統檔案/待處理字幕/`。

### 4. 抓字幕

找一個你想學的英文 YouTube 播放清單，複製網址：

```bash
cd 系統檔案/_pipeline
python3 fetch_subs.py --all --playlist "https://www.youtube.com/playlist?list=你的清單ID" --dry-run   # 先看會抓哪些
python3 fetch_subs.py --all --playlist "https://www.youtube.com/playlist?list=你的清單ID" --limit 5  # 先抓 5 部試試
cd ../..
```

只想抓單一影片：`python3 fetch_subs.py 影片ID`（網址 `watch?v=` 後面那串）。

字幕會存在 `系統檔案/待處理字幕/`，並記錄在 `_manifest.csv`。已經抓過的會自動略過，可以重複執行。

### 5. 請 AI 挑單字

1. 打開 [`系統檔案/extract_to_json_prompt.md`](系統檔案/extract_to_json_prompt.md)，複製 code block 裡的文字
2. 貼到 AI 對話框，**附上一份字幕檔**（`待處理_NN_xxx.txt`）
3. 把 AI 回覆的 JSON 存成 `note.json`（放哪都可以，例如專案根目錄）

JSON 長什麼樣子可以參考 [`examples/sample_note.json`](examples/sample_note.json)。

### 6. 產出單字表

```bash
python3 系統檔案/_pipeline/vocab_pipeline.py process note.json 系統檔案/待處理字幕/待處理_01_xxxxxxx.txt
```

最後面附上字幕檔，程式會檢查原句。跑完會印出：

- `added`：新增幾個字
- `skipped_dup`：之前學過、被略過的字
- `qc_mismatch`：原句對不上字幕的字（空的 `[]` 代表全部正確）

成品在 `單字整理表/PDF/` 和 `單字整理表/CSV/`，全部單字累積在 `單字總庫.xlsx`。

處理完的字幕檔，可以手動移到 `系統檔案/待處理字幕/已處理/`。

### 7. 每天產出複習單

```bash
python3 系統檔案/_pipeline/daily_review.py
```

會在 `每日複習/` 產生今天的複習單：克漏字 → 中翻英 → 解答。今天沒有到期的字也會告訴你。

### 8.（選用）設成每天自動跑

**Mac / Linux**：終端機輸入 `crontab -e`，加一行（每天早上 8 點）：

```
0 8 * * * cd /你的路徑/yt-vocab-builder && python3 系統檔案/_pipeline/daily_review.py
```

**Windows**：用「工作排程器」新增每日工作，執行 `python` 並把參數設成 `系統檔案\_pipeline\daily_review.py`，起始位置設成專案資料夾。

**用 AI Agent 全自動**：如果你用 Claude（或其他能操作電腦的 AI agent），可以把第 5、6 步交給它：「每天挑一份還沒處理的字幕，照 extract_to_json_prompt.md 挑單字，存成 note.json，再跑 vocab_pipeline.py」。

---

## 檔案說明

```
yt-vocab-builder/
├── README.md
├── requirements.txt
├── 系統檔案/
│   ├── extract_to_json_prompt.md    給 AI 的指令（輸出 JSON，給程式用）← 推薦
│   ├── vocab_prompt.md              給 AI 的指令（輸出表格，給人看）
│   └── _pipeline/
│       ├── init_workspace.py        建立資料夾和空白單字總庫
│       ├── fetch_subs.py            抓 YouTube 字幕
│       ├── vocab_pipeline.py        核心：去重、編號、原句檢查、產出 PDF/CSV
│       ├── daily_review.py          每日間隔複習單
│       ├── cloud_pipeline.py        雲端版（不用 Excel，見下方）
│       ├── cloud_review.py          雲端版複習單
│       └── rebuild_master.py        把雲端版的成果合併回 單字總庫.xlsx
└── examples/                        示範用的字幕、note.json 和成品
```

執行後才會出現（已列在 `.gitignore`，不會被上傳）：
`單字總庫.xlsx`、`單字整理表/`、`每日複習/`、`系統檔案/待處理字幕/`、`系統檔案/processed_videos.csv`

### 雲端版是什麼？

如果你的 AI agent 是在雲端執行、只能透過 Google Drive 之類的方式搬檔案，搬一個越來越大的 Excel 很麻煩。雲端版把「學過哪些字」壓縮成一個純文字清單 `index_words.txt` 和一個 `meta.json`，不需要 Excel：

```bash
python3 系統檔案/_pipeline/cloud_pipeline.py process note.json <工作資料夾>
python3 系統檔案/_pipeline/cloud_review.py due              # 今天要複習哪幾天的字
python3 系統檔案/_pipeline/cloud_review.py build <CSV資料夾> <輸出資料夾>
```

之後在自己電腦上跑 `rebuild_master.py`，就能把雲端產生的成果併回 `單字總庫.xlsx`。只在本機使用的話，不需要管雲端版。

---

## 可以自己調整的地方

| 想改什麼 | 改哪裡 |
|---|---|
| 單字程度、考試類型、欄位 | `extract_to_json_prompt.md` |
| 複習間隔（預設 1/3/7/14/30 天） | `daily_review.py` 的 `INTERVALS` |
| 每天複習幾個字（預設 25） | `daily_review.py` 的 `MAX_ITEMS` |
| PDF 排版、顏色、欄寬 | `vocab_pipeline.py` 的 `_make_pdf` |
| 資料存在別的資料夾 | 設定環境變數 `VOCAB_WORKSPACE=/你的路徑` |
| 不想每次打播放清單網址 | 設定環境變數 `YT_PLAYLIST=清單網址` |

---

## 常見問題

**Q：PDF 裡的中文顯示成空白？**
PDF 用的是 Adobe 內建的中文字型（不額外夾帶字型檔，檔案比較小）。Mac 預覽程式、Adobe Reader、Chrome 都能正常顯示；少數 Linux 檢視器缺中文字型包才會空白。

**Q：`fetch_subs.py` 顯示「取不到英文字幕」？**
那部影片沒有英文字幕（連自動字幕都沒有），會自動跳過。

**Q：`qc_mismatch` 有出現單字？**
代表 AI 給的「影片中的原句」在字幕裡找不到，通常是 AI 改寫了句子。請 AI 改成逐字照抄字幕，或自己修 `note.json` 後重跑 `verify`：
`python3 系統檔案/_pipeline/vocab_pipeline.py verify note.json 字幕.txt`

**Q：字幕可以分享嗎？**
字幕和影片內容屬於原作者。這個工具是讓你抓來「自己學習」用的，請不要把抓下來的字幕或含原句的單字表公開散布。

---

## 授權

MIT License。可以自由使用、修改、分享，商業用途也可以，只要保留授權聲明。
