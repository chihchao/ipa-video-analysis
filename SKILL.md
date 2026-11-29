---
name: ipa-video-analysis
description: >-
  Automated multimodal pedagogical agent (IPA) video coding and analysis pipeline.
  Extracts video/audio streams, runs speech-to-text with timestamps, samples keyframes
  and detects faces/gestures, codes pedagogical agent dimensions, exports to Word/Excel/CSV,
  and performs automated validation checks. Use whenever the user asks to analyze, code,
  or evaluate educational videos for pedagogical agents (IPA), from URLs or CSV files,
  or output coding results to Word, Excel, or CSV.
---

# 教學代理人 (IPA) 多模態影片分析與自動編碼工作流程

本 Skill 封裝了一套完整的**「網路串流探測 ➔ 視訊／音訊分離擷取 ➔ 語音辨識與時間軸對齊 ➔ 關鍵影格抽樣與視覺特徵分析 ➔ 結構化編碼產出 ➔ 一致性抽驗」**端到端自動化管線。

## 核心功能與支援

1. **影片輸入來源**：
   * **對話直接輸入**：單一或多個網址（支援 YouTube、Vimeo、教育大市集/教育雲、直接 MP4/M3U8）。
   * **批次 CSV 輸入**：讀取包含 `URL`、`ID`（選填）、`Title`（選填）欄位的 CSV 檔案。
2. **編碼表來源**：
   * **Word 文件**：如 `教學代理人(IPA)特徵維度與編碼架構1.docx`、`架構2.docx`、`架構3.docx`。
   * **Markdown 文件**：如 `templates/schema_framework1.md`。
   * **內建預設架構**：自動啟用 9 大區塊、28 個客觀特徵變項。
3. **輸出報告格式**：
   * **Word (`.docx`)**：學術報告排版、表頭色彩、斑馬紋交錯底色、逐字稿對照與佐證細節。
   * **Excel (`.xlsx`)**：單一或多支影片橫向比對總表，便於量化統計。
   * **CSV (`.csv`)**：扁平化資料表，適合匯入 SPSS、R 或 Python。
4. **自動化一致性抽驗 (Validation Check)**：
   * 編碼完成後執行 6 項一致性檢核，並列出需人工覆核的變項（詳見下方說明與限制）。

---

## 執行流程與指令

以下指令中的 `<SKILL_DIR>` 代表本 Skill 所在資料夾，依使用的代理程式而定，例如：
* Claude Code：`~/.claude/skills/ipa-video-analysis` 或專案內 `.claude/skills/ipa-video-analysis`
* Google Antigravity：專案內 `.agents/skills/ipa-video-analysis`

Python 請使用已安裝 `requirements.txt` 的環境（例如專案的 `.venv/bin/python3`）。

### 1. 單一影片分析編碼

當使用者在對話中提供影片網址與指定編號時（例如 `V038`）：

```bash
.venv/bin/python3 <SKILL_DIR>/scripts/pipeline.py \
  --input "<影片網址>" \
  --id "<編號, 如 V038>" \
  --schema "IPA特徵架構分析報告/教學代理人(IPA)特徵維度與編碼架構1.docx" \
  --outdir "IPA特徵架構分析報告" \
  --format docx,xlsx,csv
```

### 2. 批次影片分析編碼（讀取 CSV）

當使用者提供 CSV 檔（或指定資料夾中的清單）時：

```bash
.venv/bin/python3 <SKILL_DIR>/scripts/pipeline.py \
  --input-csv "videos.csv" \
  --schema "IPA特徵架構分析報告/教學代理人(IPA)特徵維度與編碼架構1.docx" \
  --outdir "IPA特徵架構分析報告" \
  --format all
```

該指令會依序處理清單中所有影片（單支失敗會略過並在最後列出），分別產出個別報告，並彙整產出總表：
* `IPA特徵架構分析報告/IPA_Batch_Summary.xlsx`
* `IPA特徵架構分析報告/IPA_Batch_Summary.csv`

---

## 模組結構說明

* [`pipeline.py`](./scripts/pipeline.py)：主控制器，協調整合探測、擷取、轉錄、視覺檢測、編碼、匯出與抽驗。
* [`probe_stream.py`](./scripts/probe_stream.py)：探測影片來源平台（Vimeo/YouTube/教育大市集），解析底層串流與詮釋資料。
* [`media_extractor.py`](./scripts/media_extractor.py)：呼叫 `yt-dlp` 與 `FFmpeg` 下載視訊並抽樣關鍵影格、轉換 16kHz WAV 音訊。
* [`transcriber.py`](./scripts/transcriber.py)：使用 `faster-whisper` 產出帶時間軸之台灣正體逐字稿，並自動辨識提問、引導語等教學線索。
* [`vision_analyzer.py`](./scripts/vision_analyzer.py)：呼叫 Apple Vision（或 OpenCV 備援）人臉檢測與膚色構圖分析，判別臉部可見度、身體呈現型態。
* [`schema_parser.py`](./scripts/schema_parser.py)：解析 Word/Markdown 編碼表架構。
* [`ipa_coder.py`](./scripts/ipa_coder.py)：規則式編碼引擎，配對逐字稿證據並標記需人工覆核的變項。
* [`exporter.py`](./scripts/exporter.py)：產出符合學術規範的 `.docx`、`.xlsx` 與 `.csv`。
* [`validator.py`](./scripts/validator.py)：執行 6 項一致性抽驗並輸出 JSON 報告。

---

## 抽驗核對機制說明（Quality Assurance）

在每一次編碼產出後（除非加上 `--no-validate`），系統會自動執行以下 6 項**一致性**檢核，結果同時寫入 `<ID>_validation.json`：
1. **臉部檢驗一致性**：含人臉影格比例 > 15%（與編碼器共用同一門檻），`臉部可見` 必須為 `1`，否則為 `0`；人臉偵測不可用時略過（SKIP）。
2. **提問檢驗一致性**：若逐字稿中偵測到疑問詞或問句，`提問` 必須為 `1`；反之為 `0`。
3. **語音類型檢驗**：若轉錄出語句，`語音類型` 不得標記為 `無語音`。
4. **具身性邏輯檢驗**：若 `身體呈現` 標為手部局部操作，`人類外觀程度` 必須為 `低` 且 `臉部可見` 必須為 `0`。
5. **角色功能一致性**：若為 `expert-like`，`知識講解` 必須為 `1`。
6. **詮釋資料完整性**：時長必須大於 0，標題與 ID 不可空白。

> ⚠️ 這些檢核使用的偵測數據與編碼器相同，只能抓出程式錯誤或手動修改後的矛盾。「一致性通過率」**不是**編碼正確率，也不能當作評分者間信度。

## 人工覆核標記

編碼器會把以下變項標為「需人工覆核」（Word／Excel 黃底、CSV 的 `Needs_Review` 欄、「判定困難／備忘」列出清單）：
* 只能依畫面型態套用預設值者：表情、身體呈現、動作／手勢、視線／面向、教學者呈現形式。
* 系統無法判定者：性別呈現、年齡組別、服裝（有人物時）、語音類型（無法區分真人與 TTS）。
* 編碼架構標記為 `provisional` 或 `後判定` 者，以及編碼架構中沒有自動規則的變項。

系統無法給出任何合理類別時，編碼值會寫成 **`待人工判定`**（例如畫面有人物時的性別、年齡、服裝；標題只寫「動畫」而無法區分 2D／3D 的教學者呈現形式）。匯入統計軟體前必須全部補填。

回覆使用者時，務必說明本工具為**規則式初步編碼**，並列出需人工覆核的項目。

## 選用參數

* `--whisper-model`：語音辨識模型，預設 `small`；可改 `medium` 或 `large-v3` 提升逐字稿正確率（較慢）。
* `--no-validate`：略過一致性抽驗。

## 環境需求與限制

* 人臉偵測優先使用 macOS Apple Vision（需 Xcode Command Line Tools 的 `swift`）；非 macOS 可安裝 `opencv-python` 作為備援，兩者皆無時臉部相關變項會標為需人工判定。
* 需安裝 `yt-dlp`；簡轉臺灣正體使用 OpenCC（`opencc-python-reimplemented`），未安裝時退回內建小字典。
