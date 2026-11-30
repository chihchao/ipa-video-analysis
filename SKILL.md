---
name: ipa-video-analysis
description: >-
  Multimodal coding pipeline for pedagogical agents (IPA) in educational videos.
  Downloads video from URLs or a CSV list, transcribes speech with timestamps, samples
  keyframes and detects faces, applies rule-based coding against a Word/Markdown codebook,
  then has the agent review frames and transcript to fill judgment variables, validates
  every code against the codebook, and exports Word/Excel/CSV. Use whenever the user asks
  to analyze, code, or evaluate educational videos for pedagogical agents (IPA / 教學代理人),
  or to compare automatic codes with human coding.
---

# 教學代理人 (IPA) 影片編碼工作流程

分工原則：**腳本負責擷取證據與檢查格式，Agent 負責看證據做判斷，研究者做最後確認。**
每一步都有可檢查的輸出檔，錯誤會當場以訊息回報，修正後重跑即可。

以下 `<SKILL_DIR>` 代表本 Skill 資料夾（Claude Code：`~/.claude/skills/ipa-video-analysis` 或專案
`.claude/skills/ipa-video-analysis`；Antigravity：`.agents/skills/ipa-video-analysis`）。
`<PY>` 代表已安裝 `requirements.txt` 的 Python（例如專案的 `.venv/bin/python3`）。

## 步驟

### 1. 環境與編碼表檢查（每次新環境或新編碼表都先跑）

```bash
<PY> <SKILL_DIR>/scripts/pipeline.py --check --schema "<編碼表.docx 或 .md>"
```

有 ❌ 先依訊息修正再繼續；⚠️ 可繼續，但要告知使用者影響（例如無人臉偵測器）。
編碼表路徑錯誤或格式無法解析會直接報錯，不會偷偷改用內建架構。

**使用者的編碼表和內建架構不同時**（`--check` 會列出）：
* 「沒有自動判定規則」的變項：若提示「可能是：X」，**先問使用者**它是不是 X 改名；是的話在備註欄寫
  `規則：X`，或建立 JSON 對照檔 `{"新名稱": "X"}` 並在之後每個指令加 `--aliases <檔案>`。不要自己猜對照。
  真正的新變項會編為「待人工判定」，由你在步驟 3 依編碼表的定義判定。
* 「選項與內建規則不同」的變項：規則值不在新選項內時會變成「待人工判定」，同樣在步驟 3 判定。

### 2. 規則式編碼與證據擷取

單支影片：
```bash
<PY> <SKILL_DIR>/scripts/pipeline.py --input "<網址>" --id V038 --schema "<編碼表>" --outdir "<輸出資料夾>"
```

批次（CSV 欄位 `ID`、`URL`、`Title`；`--resume` 會略過已完成的影片，中斷後可接續）：
```bash
<PY> <SKILL_DIR>/scripts/pipeline.py --input-csv videos.csv --schema "<編碼表>" --outdir "<輸出資料夾>" --format all --resume
```

下載、影格與逐字稿會快取在 `<輸出資料夾>/scratch/<ID>/`，重跑不會重新下載；`--force` 才會全部重做。
逐字稿錯字多時加 `--whisper-model medium`。

每支影片產出：`<ID>_coded.json`、`<ID>_evidence.json`、`<ID>_review.json`、`<ID>_validation.json`、
報告（docx／xlsx／csv），以及 `scratch/<ID>/contact_sheet.jpg`（影格總覽）。

### 3. Agent 覆核（這一步由你執行，不可省略）

對每支影片：
1. 讀 `<ID>_review.json`，看有哪些項目要判定、各自的允許值（`allowed`）。
2. **打開 `contact_sheet.jpg` 實際看影格**；需要細節時再看 `scratch/<ID>/frames/` 的單張影格。
3. 讀 `<ID>_evidence.json` 的完整逐字稿（`audio.segments`）。標有 `transcript_judgment` 的項目
   （提問、知識講解、鼓勵等逐字稿類變項）**由你依語境判定**，`candidates` 只是關鍵詞命中句；
   判為 1 時在 `decision.quotes` 引用逐字稿原句，apply 會核對原句確實存在。
4. 依 [`references/coding_rules.md`](references/coding_rules.md) 的操作型定義，為每個項目填
   `decision.code`、`decision.reason`、`decision.evidence`（影格編號或逐字稿時間）。
   **看不出來就保留 `code: null`**，不要猜。詳細規則見 [`references/agent_review.md`](references/agent_review.md)。
5. 套用並重新產出報告：
   ```bash
   <PY> <SKILL_DIR>/scripts/review.py apply --outdir "<輸出資料夾>"
   ```
   不合法的值（不在編碼表選項內、缺理由、判 1 卻沒有引用或引用句不在逐字稿中）不會寫入，
   會列出錯誤並以結束碼 1 結束：修正 review.json 後重跑。
   `review.py status --outdir ...` 可看各影片進度。

### 4. 回報使用者

回報時必須包含：
* 每支影片的一致性抽驗結果（`<ID>_validation.json`），以及仍為「待人工判定」的項目。
* 你（Agent）初判了哪些變項（報告中藍底），並提醒研究者抽查。
* 本工具的定位：規則式＋Agent 初判，**不是**已驗證的編碼；一致性通過率不是正確率。

### 5. （選用）與人工編碼比對

研究者有人工編碼時，用 `evaluate.py` 算逐變項一致率與 Cohen's kappa，這是唯一能說明「編得對不對」的數據：
```bash
<PY> <SKILL_DIR>/scripts/evaluate.py template --system "<輸出資料夾>/IPA_Batch_Summary.csv" --out gold.csv
<PY> <SKILL_DIR>/scripts/evaluate.py compare  --system "<輸出資料夾>/IPA_Batch_Summary.csv" --gold gold.csv --out eval_report.csv
```

## 檢查機制

`validator.py` 在 pipeline 與 review apply 後都會執行 8 項檢核：臉部可見與偵測一致（V01）、提問與逐字稿一致（V02，
Agent 判定後略過）、語音類型（V03）、具身邏輯（V04）、角色與功能（V05）、詮釋資料完整（V06）、
**所有編碼值符合編碼表選項（V07）**、鼓勵為 1 時禮貌／鼓勵語句也為 1（V08）。
V07 會擋下任何不在編碼表裡的值，其餘只能抓內部矛盾。

## 失敗處理

| 狀況 | 處理 |
| :--- | :--- |
| `--check` 有 ❌ | 依訊息安裝套件或修正編碼表路徑，再跑一次 |
| 下載失敗／只有音訊 | 網址可能需登入或已下架；回報使用者該支影片，批次會繼續其他影片 |
| `review.py apply` 結束碼 1 | 依錯誤訊息修正對應項目的 `decision`，重跑 apply |
| V07 FAIL | 有人手動改了不合法的值；依訊息改回允許值或 `待人工判定` |
| V08 FAIL | 鼓勵／情感支持判 1 但禮貌／鼓勵語句不是 1；回 review.json 把後者改為 1（引用同一句） |

## 修改本 Skill 後

```bash
cd <SKILL_DIR> && <PY> -m unittest discover -s tests
```
測試全部離線執行（不下載影片、不載入 Whisper）。
