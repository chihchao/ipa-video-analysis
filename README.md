# 教學代理人 (IPA) 多模態影片分析與自動編碼工作流程 (IPA Video Analysis Skill)

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![Antigravity Skill](https://img.shields.io/badge/Antigravity-Skill-orange.svg)](https://github.com/google-deepmind)
[![Whisper STT](https://img.shields.io/badge/STT-Faster--Whisper-green.svg)](https://github.com/SYSTRAN/faster-whisper)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

本專案封裝了一套針對**數位教育影音中「教學代理人 (Intelligent Pedagogical Agent, IPA)」**的多模態深度解析與自動化編碼工作流。本流程結合**「網路串流探測 ➔ 視訊／音訊分離擷取 ➔ 語音辨識與時間軸對齊 ➔ 關鍵影格抽樣與視覺特徵分析 ➔ 結構化編碼產出 ➔ 一致性品質抽驗」**，能將線上教學影片自動轉化為符合學術規範的編碼分析報告。

同時作為 **Google Antigravity 官方相容之 Skill**，可直接由對話觸發，或以獨立 CLI 腳本於任何 Python 環境中批次運行。

---

## 🌟 核心特色

1. **多來源串流自動探測 (Universal Stream Probing)**：
   * 支援 **YouTube**（自動適應 Android/Web 串流挑戰）、**Vimeo**（底層 Config API、HLS/DASH 串流解析）、**教育部教育大市集／教育雲**（Medialib M3U8 自動組合）、以及直接 MP4/M3U8 網址。
   * 自動擷取影片發布年份、時長、提供者身分與最高解析度視訊。
2. **多模態影音深度感知 (Multimodal Perception)**：
   * **聽覺軌道**：整合 `faster-whisper`，生成次秒級時間戳記逐字稿，自動校正為台灣正體中文，並智慧偵測「教學提問」、「注意引導」、「知識定義」、「思考示範」與「對話式語言」。
   * **視覺軌道**：整合 Apple Vision 人臉檢測（非 macOS 可用 OpenCV 備援）與 PIL 膚色構圖分析，判斷臉部可見性，並推定身體呈現範圍（真人出鏡／局部手部實物操作／純簡報）。
3. **靈活的編碼表對應 (Codebook Flexibility)**：
   * 支援讀取研究團隊自訂之 Word (`.docx`)、Markdown (`.md`) 編碼表，或直接套用內建的 **9 大區塊、28 個客觀特徵變項**。
4. **學術級多格式匯出 (Multi-format Academic Export)**：
   * **Word (`.docx`)**：自訂主題色彩、斑馬紋交錯底色表格、重點時間軸逐字稿對照與詳實佐證理由。
   * **Excel (`.xlsx`)**：多支影片橫向比對總表，方便團隊進行交叉編碼檢視。
   * **CSV (`.csv`)**：扁平化結構矩陣，可直接匯入 SPSS、R 或 Python 執行量化統計分析。
5. **一致性抽驗與人工覆核標記 (Consistency Check & Review Flags)**：
   * 編碼完成後執行 6 項一致性檢核，並把系統推定或無法判定的變項標為「需人工覆核」。
   * ⚠️ 本工具為**規則式初步編碼**（關鍵詞比對＋人臉／膚色統計），不是視覺語言模型；研究使用時仍需人工編碼與信度檢驗。

---

## 🏗️ 系統處理架構

```mermaid
flowchart TD
    A[輸入: 影片網址 / CSV 清單] --> B[串流探測 probe_stream.py]
    B --> C[媒體擷取 media_extractor.py]
    C -->|視訊軌道| D[關鍵影格抽樣]
    C -->|音訊軌道| E[轉碼 16kHz WAV]
    D --> F[視覺分析 vision_analyzer.py<br>人臉/手部/構圖檢測]
    E --> G[語音辨識 transcriber.py<br>Faster-Whisper & 意圖標記]
    F --> H[編碼推論引擎 ipa_coder.py<br>整合 schema_parser.py]
    G --> H
    H --> I[報告匯出 exporter.py<br>Word / Excel / CSV]
    H --> J[品質抽驗 validator.py<br>6 大一致性規則檢核]
```

---

## 📋 編碼架構標準（9 大區塊與 28 個變項）

| 維度區塊 | 特徵變項名稱 | 編碼類別與取值規範 |
| :--- | :--- | :--- |
| **一、基本資料** | Video ID / 來源 / 發布年份 / 影片長度 | 流水號 (V001...)、教科書／教育平台／公開影片、年份、秒數 |
| **二、IPA基本型態** | 教學者呈現形式 | 真人／虛擬真人／2D動畫／3D角色／其他 |
| **三、視覺擬人化** | 人類外觀程度 / 臉部可見 / 表情 / 身體呈現 / 動作手勢 / 視線面向 | 低／中／高、0/1、無／有限／明顯、頭像／上半身／全身／其他、教學指示性、鏡頭／教材 |
| **四、聽覺擬人化** | 語音類型 / 語調 / 情緒表現 | 真人／自然合成／明顯合成／無語音、中性／表達性、無／弱／明顯 |
| **五、角色—功能** | 主要角色 / 知識講解 / 提問 / 思考示範 / 注意引導 / 鼓勵支持 | expert-like／mentor-like／peer-motivator-like、0/1 二元編碼 |
| **六、社會線索** | 對話式語言 / 直接稱呼學習者 / 禮貌鼓勵語句 | 0/1 二元編碼（含「我們」、「同學們」等口語標記） |
| **七、外觀線索** | 性別呈現 / 年齡組別 / 服裝 | 類別＋不明、兒童／青年／成人、教師／休閒／角色服飾 |
| **八、整體判定** | 擬人化程度 / 主要角色定位 | 低／中／高、expert／mentor／peer-motivator |
| **九、開放紀錄** | 新出現特徵 / 判定困難與備忘 | 質性文字紀錄（如：去背沉浸式講授、局部實物操作手） |

---

## 🚀 快速上手 (Quick Start)

### 1. 安裝環境與相依套件

建議使用 Python 3.10 以上環境：

```bash
git clone https://github.com/chihchao/ipa-video-analysis.git
cd ipa-video-analysis

# 建立並啟動虛擬環境
python3 -m venv .venv
source .venv/bin/activate

# 安裝相依套件
pip install -r requirements.txt

# 安裝系統工具 (確保已安裝 yt-dlp)
brew install yt-dlp  # macOS
```

### 2. 單一影片分析與編碼

```bash
python scripts/pipeline.py \
  --input "https://player.vimeo.com/video/1038132481" \
  --id "V038" \
  --schema "templates/schema_framework1.md" \
  --outdir "output" \
  --format docx,xlsx,csv
```

### 3. 批次處理影片清單 (讀取 CSV)

準備包含 `ID` 與 `URL` 欄位的 CSV 檔案（參考 [sample_input.csv](./templates/sample_input.csv)）：

```bash
python scripts/pipeline.py \
  --input-csv "templates/sample_input.csv" \
  --outdir "output" \
  --format all
```

逐字稿錯字較多時，可加上 `--whisper-model medium`（或 `large-v3`）改用較大的語音辨識模型，正確率較高但速度較慢。

批次執行完成後，除了各支影片專屬的 Word 報告外，系統會自動在輸出目錄生成跨影片彙整總表：
* `output/IPA_Batch_Summary.xlsx`
* `output/IPA_Batch_Summary.csv`

---

## 🔍 一致性抽驗機制 (Consistency Check)

本工作流內建 6 項一致性檢核規則，預設開啟（`--no-validate` 可關閉），結果另存為 `<ID>_validation.json`：

1. **`V_RULE_01` 臉部可見一致性**：影格偵測之臉部出現比例若大於 15%，`臉部可見` 必須為 `1`；反之為 `0`（與編碼器共用同一門檻；偵測不可用時略過）。
2. **`V_RULE_02` 教學提問一致性**：逐字稿若偵測出提問詞或問號，`提問` 必須為 `1`；反之為 `0`。
3. **`V_RULE_03` 語音類型一致性**：音訊有連續語音時，`語音類型` 不得誤判為 `無語音`。
4. **`V_RULE_04` 具身邏輯一致性**：若為局部手部操作，`人類外觀程度` 必須為 `低` 且 `臉部可見` 為 `0`。
5. **`V_RULE_05` 專家角色功能連貫**：若判定為 `expert`，必須具備 `知識講解 == 1`。
6. **`V_RULE_06` 詮釋資料完整性**：長度大於 0，標題與 ID 不可空白。

> ⚠️ 這些規則使用的偵測數據與編碼器相同，只能抓出程式錯誤或手動修改後的矛盾。「一致性通過率」**不是**編碼正確率，也不能當作評分者間信度報告。

### 人工覆核標記

凡是系統只能依畫面型態套用預設值（表情、身體呈現、手勢、視線、呈現形式）、根本無法判定（性別、年齡、服裝、真人或合成語音），或編碼架構標為 `provisional`／`後判定` 的變項，都會：
* 在 Word／Excel 以黃底標示，並在理由欄附上「⚠ 需人工覆核」說明；
* 列入 CSV 的 `Needs_Review` 欄與「判定困難／備忘」；
* 顯示在終端機抽驗報告的最後。

系統無法給出合理類別時，編碼值會寫成 `待人工判定`（例如畫面有人物時的性別、年齡、服裝，或無法區分 2D／3D 的動畫角色），匯入統計軟體前需補填。`影片長度` 以純數字（秒）輸出，方便直接分析。

執行時終端機會顯示類似以下的報告：

```text
============================================================
【一致性抽驗報告】Video ID: V038 - 01_自然6下單元一活動1_1_認識槓桿
抽驗結果: [PASS]　一致性通過率: 100.0%　通過項數: 6 / 6　略過: 0
說明: 本抽驗僅檢查編碼與系統偵測結果是否一致，不代表編碼正確率；請搭配人工覆核清單。
------------------------------------------------------------
 ✅ [V_RULE_01] 視覺擬人化 - 臉部可見: PASS
 ...
 ✅ [V_RULE_06] 詮釋資料完整性: PASS
------------------------------------------------------------
⚠️  需人工覆核 9 項: 教學者呈現形式、人類外觀程度、身體呈現、動作／手勢、視線／面向、語音類型、...
============================================================
```

---

## 📁 專案目錄結構

```text
.
├── README.md               # 專案中文說明文件
├── SKILL.md                # Antigravity Skill 規範主檔
├── requirements.txt        # Python 相依清單
├── LICENSE                 # MIT 授權條款
├── scripts/
│   ├── pipeline.py         # 主控制器 (CLI 進入點)
│   ├── probe_stream.py     # 串流探測與元數據擷取
│   ├── media_extractor.py  # 影音分離下載與關鍵影格抽樣
│   ├── transcriber.py      # Whisper 語音辨識與教學意圖分析
│   ├── vision_analyzer.py  # 影格人臉偵測與視覺特徵分析
│   ├── schema_parser.py    # 編碼表解析器 (.docx / .md)
│   ├── ipa_coder.py        # 多模態編碼推論核心
│   ├── exporter.py         # Word / Excel / CSV 報告生成器
│   └── validator.py        # 自動抽驗與稽核模組
├── templates/
│   ├── schema_framework1.md # 預設 IPA 編碼架構標準
│   └── sample_input.csv    # 批次處理範例輸入檔
└── references/
    └── coding_rules.md     # 28 項維度操作型定義與判準手冊
```

---

## 🤖 作為 Agent Skill 使用

本資料夾符合 Agent Skill 格式（`SKILL.md`），放到代理程式的 skills 資料夾即可被自動發現：
* **Claude Code**：`~/.claude/skills/ipa-video-analysis/`（全域）或專案內 `.claude/skills/ipa-video-analysis/`
* **Google Antigravity**：專案內 `.agents/skills/ipa-video-analysis/` 或全域 `~/.gemini/config/skills/`

`SKILL.md` 的指令以 `<SKILL_DIR>` 代表此資料夾路徑。

### 環境需求
* 人臉偵測：macOS 使用 Apple Vision（需 Xcode Command Line Tools 的 `swift`）；其他系統可 `pip install opencv-python` 作為備援。
* 需安裝 `yt-dlp`；簡轉臺灣正體使用 OpenCC（已列入 `requirements.txt`）。

### 對話觸發語句範例：
* 「請分析這支 YouTube 影片的教學代理人特徵：`https://www.youtube.com/watch?v=...`」
* 「讀取 `videos.csv` 中的所有教學影片，依據架構 1 編碼並輸出為 Excel 總表與個別 Word 報告。」
* 「針對 `V038` 進行編碼並執行品質抽驗。」

---

## 📄 授權條款 (License)

本專案採用 [MIT License](LICENSE) 授權開放。歡迎於學術研究、數位教材評鑑及多媒體教學設計領域自由使用與擴充。
