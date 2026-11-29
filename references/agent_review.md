# Agent 覆核規則

`<ID>_review.json` 列出規則引擎無法可靠判定的變項。Agent 的任務是**依證據**填寫初判，
不是把每格都填滿。研究者之後會看到哪些是 Agent 判定（報告藍底、CSV `Agent_Coded` 欄）。

## 檔案結構

```json
{
  "video_id": "V003",
  "contact_sheet": ".../scratch/V003/contact_sheet.jpg",
  "evidence": ".../V003_evidence.json",
  "items": [
    {
      "variable": "教學者呈現形式",
      "allowed": ["真人", "虛擬真人", "2D動畫", "3D角色", "其他"],
      "current_code": "待人工判定",
      "why_review": "依人臉與膚色統計推定，無法區分真人、虛擬真人與動畫角色。",
      "decision": {"code": null, "reason": "", "evidence": ""}
    }
  ]
}
```

`allowed` 為清單時，`decision.code` 必須是其中之一；若清單含「其他」，可寫「其他 說明文字」。
`allowed` 為 `binary`（0／1）、`numeric`、`year`、`open`（任何類別）、`text`（任何文字）時依型別填寫。

## 證據來源

| 證據 | 位置 | 用途 |
| :--- | :--- | :--- |
| 影格總覽 | `contact_sheet` | 呈現形式、外觀、身體範圍、手勢、視線、性別、年齡、服裝 |
| 單張影格 | `evidence.frames_dir` + `evidence.frames[].file` | 總覽看不清楚時放大檢查 |
| 每格人臉數／膚色比例 | `evidence.visual.face_map`、`skin_map` | 確認系統偵測是否合理 |
| 完整逐字稿 | `evidence.audio.segments`（含起訖秒數） | 語調、情緒、角色、注意引導 |
| 命中句 | `evidence.audio.cues.*_examples` | 檢查關鍵詞命中是否真的符合定義 |

## 判定原則

1. **只依看得到、讀得到的證據**。影格只有 16 張左右，片段沒看到的不要推論。
2. **看不出來就留 `null`**：例如人物太小看不出年齡、只聽逐字稿無法判斷真人或 TTS 時。
3. **reason 寫判斷依據，evidence 寫位置**：例如 reason「角色為 3D 渲染的卡通人物，具立體光影」，
   evidence「#02、#05、#15」。
4. 可以修正規則引擎的初判（例如規則判「真人」但影格明顯是動畫），理由寫清楚即可。
5. 依 `references/coding_rules.md` 的操作型定義判斷；定義沒涵蓋的情況，在 reason 註明並優先留 `null`。
6. 不要修改 `*_coded.json`；一律透過 review.json + `review.py apply`，才會經過格式檢查並留下紀錄。

## 常見判斷參考

| 變項 | 看什麼 |
| :--- | :--- |
| 教學者呈現形式 | 真人實拍 vs. 平面卡通（2D）vs. 立體渲染角色（3D）vs. 無角色（其他） |
| 人類外觀程度 | 真人或擬真＝高；卡通化五官／頭身比＝中；僅手部或無人形＝低 |
| 身體呈現 | 多數有人物的影格中，可見範圍是頭像、上半身或全身 |
| 視線／面向 | 主要看鏡頭、看教材，或兩者交替（混合） |
| 語音類型 | 逐字稿無法分辨真人與 TTS；除非有明確線索，否則留 `null` 交研究者聽 |
| 注意引導 | 口語提示＋畫面上的箭頭、框線、特寫（影格可見） |
