# 教學代理人 (IPA) 多模態影片分析與自動編碼工作流程 (IPA Video Analysis Skill)

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![Agent Skill](https://img.shields.io/badge/Agent-Skill-orange.svg)](./SKILL.md)
[![Whisper STT](https://img.shields.io/badge/STT-Faster--Whisper-green.svg)](https://github.com/SYSTRAN/faster-whisper)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

本專案封裝了一套針對**數位教育影音中「教學代理人 (Intelligent Pedagogical Agent, IPA)」**的多模態深度解析與自動化編碼工作流。本流程結合**「網路串流探測 ➔ 視訊／音訊分離擷取 ➔ 語音辨識與時間軸對齊 ➔ 關鍵影格抽樣與視覺特徵分析 ➔ 結構化編碼產出 ➔ 一致性品質抽驗」**，能將線上教學影片自動轉化為符合學術規範的編碼分析報告。

同時是一個 **Agent Skill**（Claude Code、Google Antigravity 等可讀取 `SKILL.md` 的代理程式），可直接由對話觸發，或以獨立 CLI 腳本於任何 Python 環境中批次運行。

---

## 🌟 核心特色

1. **多來源串流自動探測 (Universal Stream Probing)**：
   * 支援 **YouTube**（自動適應 Android/Web 串流挑戰）、**Vimeo**（底層 Config API、HLS/DASH 串流解析）、**教育部教育大市集／教育雲**（Medialib M3U8 自動組合）、以及直接 MP4/M3U8 網址。
   * 自動擷取影片發布年份、時長、提供者身分，並下載 720p 以下（含音軌）的影片供分析。
2. **多模態影音深度感知 (Multimodal Perception)**：
   * **聽覺軌道**：整合 `faster-whisper`，生成次秒級時間戳記逐字稿並轉為臺灣正體中文；以關鍵詞找出提問、注意引導、知識講解、鼓勵等候選句，再由 Agent 讀完整逐字稿依語境判定（判為 1 須引用原句，程式核對原句存在）。
   * **視覺軌道**：整合 Apple Vision 人臉檢測（非 macOS 可用 OpenCV 備援）與 PIL 膚色構圖分析，判斷臉部可見性並區分畫面型態（人物出鏡／局部手部實物操作／純簡報）；人物出鏡時的身體範圍、外觀等交由 Agent 覆核。
3. **靈活的編碼表對應 (Codebook Flexibility)**：
   * 支援讀取研究團隊自訂之 Word (`.docx`)、Markdown (`.md`) 編碼表，或直接套用內建的 **9 大區塊、30 個特徵變項**。
   * 更換編碼表時，新增或改選項的變項會改為「待人工判定」交由 Agent 覆核；改名的變項可用對照檔沿用內建規則（見「更換編碼表」）。
4. **學術級多格式匯出 (Multi-format Academic Export)**：
   * **Word (`.docx`)**：自訂主題色彩、斑馬紋交錯底色表格、重點時間軸逐字稿對照與詳實佐證理由。
   * **Excel (`.xlsx`)**：多支影片橫向比對總表，方便團隊進行交叉編碼檢視。
   * **CSV (`.csv`)**：扁平化結構矩陣，可直接匯入 SPSS、R 或 Python 執行量化統計分析。
5. **Agent 覆核、一致性抽驗與人工比對 (Review, Consistency Check & Evaluation)**：
   * 規則引擎無法可靠判定的變項會寫入覆核表，由 Agent 看影格總覽與逐字稿填寫初判，經選項檢查後才寫回。
   * 編碼完成後執行 8 項一致性檢核；`evaluate.py` 可與研究者的人工編碼比對，計算一致率與 Cohen's kappa。
   * ⚠️ 腳本本身是**規則式初步編碼**（關鍵詞比對＋人臉／膚色統計），Agent 初判也可能出錯；研究使用時仍需人工抽查與信度檢驗。

---

## 🏗️ 系統處理架構

分工：**腳本擷取證據並檢查格式 → Agent 看證據判斷 → 研究者最後確認 → 與人工編碼比對**。

```mermaid
flowchart TD
    P[環境檢查 pipeline.py --check] --> A[輸入: 影片網址 / CSV 清單]
    A --> B[串流探測 probe_stream.py]
    B --> C[媒體擷取 media_extractor.py<br>快取影片、音訊、影格、影格總覽]
    C --> F[視覺分析 vision_analyzer.py<br>每格人臉數、膚色比例]
    C --> G[語音辨識 transcriber.py<br>逐字稿與教學線索]
    F --> H[規則式編碼 ipa_coder.py]
    G --> H
    H --> E[證據 evidence.json<br>覆核表 review.json]
    E --> R[Agent 覆核<br>看影格與逐字稿填 decision]
    R --> AP[review.py apply<br>檢查選項後寫回]
    AP --> I[報告 Word / Excel / CSV]
    AP --> J[一致性抽驗 validator.py<br>8 項規則含選項檢核]
    I --> EV[evaluate.py<br>與人工編碼比對 kappa]
```

---

## 📋 編碼架構標準（9 大區塊與 30 個變項）

| 維度區塊 | 特徵變項名稱 | 編碼類別與取值規範 |
| :--- | :--- | :--- |
| **一、基本資料** | Video ID / 來源 / 發布年份 / 影片長度 | 流水號 (V001...)、教科書／教育平台／公開影片／其他、年份／不明、秒數 |
| **二、IPA基本型態** | 教學者呈現形式 | 真人／虛擬真人／2D動畫／3D角色／其他 |
| **三、視覺擬人化** | 人類外觀程度 / 臉部可見 / 表情 / 身體呈現 / 動作手勢 / 視線面向 | 低／中／高、0/1、無／有限／明顯、頭像／上半身／全身／其他、無／一般／教學指示性、鏡頭／教材／混合／不明 |
| **四、聽覺擬人化** | 語音類型 / 語調 / 情緒表現 | 真人／自然合成／明顯合成／無語音、中性／表達性／其他、無／弱／明顯 |
| **五、角色—功能** | 主要角色 / 知識講解 / 提問 / 思考示範 / 注意引導 / 鼓勵支持 | expert-like／mentor-like／peer-motivator-like／mixed、其餘 0/1 二元編碼 |
| **六、社會線索** | 對話式語言 / 直接稱呼學習者 / 禮貌鼓勵語句 | 0/1 二元編碼（含「我們」、「同學們」等口語標記） |
| **七、外觀線索** | 性別呈現 / 年齡組別 / 服裝 | 類別＋不明、兒童／青年／成人／年長／不明、教師／專業／休閒／角色服裝／其他 |
| **八、整體判定** | 擬人化程度 / 主要角色定位 | 低／中／高、expert／mentor／peer-motivator／mixed |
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

# 安裝相依套件（含 yt-dlp，不需另外用 brew 安裝）
pip install -r requirements.txt
```

* 未啟動虛擬環境也能執行：直接用 `.venv/bin/python3 scripts/pipeline.py ...`，yt-dlp 會從同一個環境找到。
* 第一次轉錄會自動下載 Whisper 模型（`small` 約 480 MB），需要網路。
* macOS 的人臉偵測需要 Xcode Command Line Tools（`xcode-select --install`）。
* 作為 Agent Skill 使用時，Agent 執行 `--check` 發現缺套件，會**先徵求你的同意**，再把套件裝進專案的 `.venv`。

### 2. 檢查環境與編碼表

```bash
python scripts/pipeline.py --check --schema "templates/schema_framework1.md"
```

有 ❌ 項目時依提示修正後再執行（缺套件時會列出一行完整的安裝指令）；⚠️ 為可繼續的警告。
跳過 `--check` 直接執行時，若缺套件會立即停止並顯示安裝指令。

### 3. 單一影片分析與編碼

```bash
python scripts/pipeline.py \
  --input "https://player.vimeo.com/video/1038132481" \
  --id "V038" \
  --schema "templates/schema_framework1.md" \
  --outdir "output" \
  --format docx,xlsx,csv
```

### 4. 批次處理影片清單 (讀取 CSV)

準備包含 `ID`、`URL` 欄位的 CSV 檔案，可另加 `Title` 欄（影片抓不到標題時使用；參考 [sample_input.csv](./templates/sample_input.csv)）。單支失敗不會中斷批次，結束時列出失敗清單：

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

### 5. Agent 覆核與套用

每支影片會產生 `<ID>_review.json`（需判定的變項與允許值）、`<ID>_evidence.json`（完整逐字稿、每格偵測數據）
與 `scratch/<ID>/contact_sheet.jpg`（影格總覽）。Agent 或研究者依 [`references/agent_review.md`](references/agent_review.md)
填好 `decision` 後：

```bash
python scripts/review.py apply --outdir output     # 檢查選項、寫回、重新匯出報告與總表
python scripts/review.py status --outdir output    # 查看各影片覆核進度
python scripts/review.py apply --outdir output --id V001 V002   # 只套用指定影片（預設為所有有覆核表的影片）
```

不在編碼表選項內或缺理由的決定不會寫入，會列出錯誤（結束碼 1），修正後重跑即可。

### 6. 與人工編碼比對（評估正確率）

```bash
python scripts/evaluate.py template --system output/IPA_Batch_Summary.csv --out gold.csv   # 產生空白人工編碼表
python scripts/evaluate.py compare --system output/IPA_Batch_Summary.csv --gold gold.csv --out eval_report.csv
```

輸出逐變項一致率、Cohen's kappa 與不一致清單。系統為「待人工判定」的格子另計，不納入一致率。

### 常用參數

| 參數 | 說明 |
| :--- | :--- |
| `--check` | 只檢查環境與編碼表（套件、yt-dlp、FFmpeg、人臉偵測器、Whisper 模型是否已下載、編碼表變項） |
| `--resume` | 批次時略過已有 `<ID>_coded.json` 的影片，中斷後可接續 |
| `--force` | 忽略快取，重新下載、抽影格與轉錄 |
| `--whisper-model` | 語音模型，預設 `small`，可改 `medium`／`large-v3` |
| `--no-validate` | 略過一致性抽驗 |
| `--aliases` | 變項對照檔（JSON），讓改名的變項沿用內建規則 |

### 更換編碼表

區塊、變項、順序與選項一律以你提供的編碼表為準；內建規則依**變項名稱**套用：

| 編碼表的變化 | 系統行為 |
| :--- | :--- |
| 刪除區塊或變項 | 不輸出，相關抽驗規則略過 |
| 新增變項（沒有內建規則） | 編碼為「待人工判定」並列入覆核表，由 Agent 依編碼表的定義與選項判定 |
| 既有變項**改名** | 預設視為新變項；用對照檔或備註欄指定沿用的內建規則（見下） |
| 既有變項**改選項** | 規則值仍在新選項內就照用；不在（例如外觀改成 1–5）就改為「待人工判定」交由覆核 |

改名的變項有兩種方式沿用規則：
* 備註欄寫 `規則：提問`（Word 編碼表的第 4 欄、Markdown 表格的第 3 欄）。
* 或準備 JSON 對照檔（參考 [variable_aliases.example.json](./templates/variable_aliases.example.json)），執行時加 `--aliases aliases.json`。

`--check` 會列出沒有規則的變項（並提示名稱相近的內建變項）、已套用的對照，以及選項與內建規則不同的變項。

### 測試

```bash
python -m unittest discover -s tests   # 離線執行，不下載影片、不載入 Whisper
```

---

## 🔍 一致性抽驗機制 (Consistency Check)

本工作流內建 8 項一致性檢核規則，預設開啟（`--no-validate` 可關閉），結果另存為 `<ID>_validation.json`：

1. **`V_RULE_01` 臉部可見一致性**：影格偵測之臉部出現比例若大於 15%，`臉部可見` 必須為 `1`；反之為 `0`（與編碼器共用同一門檻；偵測不可用時略過）。
2. **`V_RULE_02` 教學提問一致性**：逐字稿若偵測出提問詞或問號，`提問` 必須為 `1`；反之為 `0`（已由 Agent 依逐字稿判定時略過）。
3. **`V_RULE_03` 語音類型一致性**：音訊有連續語音時，`語音類型` 不得誤判為 `無語音`。
4. **`V_RULE_04` 具身邏輯一致性**：若為局部手部操作，`人類外觀程度` 必須為 `低` 且 `臉部可見` 為 `0`。
5. **`V_RULE_05` 專家角色功能連貫**：若判定為 `expert`，必須具備 `知識講解 == 1`。
6. **`V_RULE_06` 詮釋資料完整性**：長度大於 0，標題與 ID 不可空白。
7. **`V_RULE_07` 編碼值符合編碼表**：每個編碼值都必須是編碼表列出的選項（或「其他 說明」、「待人工判定」），擋下拼錯或手動改錯的值。
8. **`V_RULE_08` 鼓勵與禮貌／鼓勵語句連貫**：`鼓勵／情感支持` 為 `1` 時，`禮貌／鼓勵語句` 必須為 `1`。

> ⚠️ 這些規則使用的偵測數據與編碼器相同，只能抓出程式錯誤或手動修改後的矛盾。「一致性通過率」**不是**編碼正確率，也不能當作評分者間信度報告。

### 人工覆核標記

凡是系統只能依畫面型態套用預設值（表情、身體呈現、手勢、視線、呈現形式）、需依逐字稿語境判斷（提問、知識講解、思考示範、注意引導、鼓勵、對話式語言、直接稱呼、禮貌／鼓勵語句、主要角色）、根本無法判定（性別、年齡、服裝、真人或合成語音），或編碼架構標為 `provisional`／`後判定` 的變項，都會：
* 在 Word／Excel 以黃底標示，並在理由欄附上「⚠ 需人工覆核」說明（經 Agent 判定並套用的變項改為藍底，理由前加「[Agent 判定]」，CSV 列入 `Agent_Coded` 欄）；
* 列入 CSV 的 `Needs_Review` 欄與「判定困難／備忘」；
* 顯示在終端機抽驗報告的最後。

系統無法給出合理類別時，編碼值會寫成 `待人工判定`（例如畫面有人物時的性別、年齡、服裝，或無法區分 2D／3D 的動畫角色），匯入統計軟體前需補填。`影片長度` 以純數字（秒）輸出，方便直接分析。

執行時終端機會顯示類似以下的報告：

```text
============================================================
【一致性抽驗報告】Video ID: V038 - 01_自然6下單元一活動1_1_認識槓桿
抽驗結果: [PASS]　一致性通過率: 100.0%　通過項數: 8 / 8　略過: 0
說明: 本抽驗僅檢查編碼與系統偵測結果是否一致，不代表編碼正確率；請搭配人工覆核清單。
------------------------------------------------------------
 ✅ [V_RULE_01] 視覺擬人化 - 臉部可見: PASS
 ...
 ✅ [V_RULE_06] 詮釋資料完整性: PASS
 ✅ [V_RULE_07] 編碼值符合編碼表選項: PASS
 ✅ [V_RULE_08] 鼓勵與禮貌／鼓勵語句連貫性: PASS
------------------------------------------------------------
⚠️  需人工覆核 9 項: 教學者呈現形式、人類外觀程度、身體呈現、動作／手勢、視線／面向、語音類型、...
============================================================
```

---

## 📁 專案目錄結構

```text
.
├── README.md
├── LICENSE
├── SKILL.md                 # Agent 操作流程（Skill 主檔）
├── requirements.txt
├── scripts/
│   ├── pipeline.py          # 主控制器：--check／編碼／證據／覆核表
│   ├── preflight.py         # 環境與編碼表檢查
│   ├── probe_stream.py      # 串流探測與詮釋資料
│   ├── media_extractor.py   # 下載、音訊、影格、影格總覽（含快取）
│   ├── transcriber.py       # Whisper 語音辨識與教學線索
│   ├── vision_analyzer.py   # 人臉偵測（Apple Vision／OpenCV）與膚色分析
│   ├── schema_parser.py     # 編碼表解析與選項檢核
│   ├── ipa_coder.py         # 規則式編碼
│   ├── review.py            # Agent／人工覆核：status、apply
│   ├── validator.py         # 8 項一致性抽驗
│   ├── exporter.py          # Word／Excel／CSV
│   └── evaluate.py          # 與人工編碼比對（一致率、kappa）
├── references/
│   ├── coding_rules.md      # 變項操作型定義與抽驗規則
│   └── agent_review.md      # Agent 覆核規則
├── templates/
│   ├── schema_framework1.md # 預設編碼架構
│   ├── variable_aliases.example.json  # 變項改名對照範例
│   └── sample_input.csv     # 批次範例
└── tests/
    └── test_ipa.py          # 離線單元測試
```

---

## 🤖 作為 Agent Skill 使用

本資料夾符合 Agent Skill 格式（`SKILL.md`），放到代理程式的 skills 資料夾即可被自動發現：
* **Claude Code**：`~/.claude/skills/ipa-video-analysis/`（全域）或專案內 `.claude/skills/ipa-video-analysis/`
* **Google Antigravity**：專案內 `.agents/skills/ipa-video-analysis/`（全域位置依 Antigravity 版本設定）

`SKILL.md` 的指令以 `<SKILL_DIR>` 代表此資料夾路徑。

### 環境需求
* 人臉偵測：macOS 使用 Apple Vision（需 Xcode Command Line Tools 的 `swift`）；其他系統可 `pip install opencv-python` 作為備援。
* `yt-dlp` 與簡轉臺灣正體的 OpenCC 都已列入 `requirements.txt`。

### 對話觸發語句範例：
* 「請分析這支 YouTube 影片的教學代理人特徵：`https://www.youtube.com/watch?v=...`」
* 「讀取 `videos.csv` 中的所有教學影片，依據架構 1 編碼並輸出為 Excel 總表與個別 Word 報告。」
* 「針對 `V038` 進行編碼並執行品質抽驗。」

---

## 📄 授權條款 (License)

本專案採用 [MIT License](LICENSE) 授權開放。歡迎於學術研究、數位教材評鑑及多媒體教學設計領域自由使用與擴充。
