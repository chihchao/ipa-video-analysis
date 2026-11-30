#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ipa_coder.py - Rule-based multimodal inference engine mapping evidence to IPA coding dimensions.

本引擎以「關鍵詞比對＋影格人臉／膚色統計」做初步編碼。凡是規則無法直接觀察、
只能推定或系統根本無法判定的變項，都會在該列標記 `review: True` 與 `review_note`，
並彙整到「判定困難／備忘」，提醒研究者人工覆核。
"""

from schema_parser import check_code

ANIMATION_TITLE_KEYWORDS = ["動畫", "卡通", "3D", "2D", "動態角色"]
PENDING = "待人工判定"  # 系統無法判定、必須由研究者填寫的編碼值（不屬於任何編碼類別）
PROVISIONAL_NOTES = ("provisional", "後判定")

# 依逐字稿語境判定的變項：關鍵詞只產生初判值與候選句，有語音時一律交由 Agent 讀完整逐字稿判定。
TRANSCRIPT_VARIABLES = ("知識講解", "提問", "思考示範", "注意引導", "鼓勵／情感支持",
                        "對話式語言", "直接稱呼學習者", "禮貌／鼓勵語句")
# 這些變項是 ID 或開放文字，不檢查選項
FREE_TEXT_RULES = ("Video ID", "新出現特徵", "判定困難／備忘")
TRANSCRIPT_REVIEW_NOTE = "關鍵詞初判；請 Agent 讀完整逐字稿，依操作型定義判定（候選句見 review.json）。"
ROLE_REVIEW_NOTE = "依關鍵詞功能線索推定；請依 Agent 判定後的功能變項與整體語境覆核。"

# 本引擎有自動判定規則的變項名稱（編碼表中其他名稱會被標為「無自動判定規則」）
KNOWN_VARIABLES = {
    "Video ID", "來源", "發布年份", "影片長度", "教學者呈現形式", "人類外觀程度", "臉部可見", "表情",
    "身體呈現", "動作／手勢", "視線／面向", "語音類型", "語調", "情緒表現", "主要角色", "知識講解", "提問",
    "思考示範", "注意引導", "鼓勵／情感支持", "對話式語言", "直接稱呼學習者", "禮貌／鼓勵語句",
    "性別呈現", "年齡組別", "服裝", "擬人化程度", "主要角色定位", "新出現特徵", "判定困難／備忘",
}


def _ex(cues, key):
    """Returns the first example sentence for a cue, or an empty string."""
    exs = cues.get(key) or []
    return exs[0].get("text", "") if exs else ""


def code_video(assigned_id, video_info, audio_info, visual_info, schema):
    """
    Evaluates evidence against schema and generates structured coding rows per block.
    Each row: {"variable", "code", "reason", "review", "review_note"}.
    """
    cues = audio_info.get("cues", {})
    duration = int(round(video_info.get("duration") or 0))
    platform = video_info.get("platform", "網路平台")
    source_cat = video_info.get("source_category", "其他")
    pub_year = video_info.get("publish_year", "不明")
    title = video_info.get("title", "")

    # Visual indicators
    detection_ok = visual_info.get("face_detection_available", True)
    face_visible = visual_info.get("face_visible")
    face_ratio = visual_info.get("face_ratio", 0)
    max_skin = visual_info.get("max_skin_ratio", 0)
    presenter_form = visual_info.get("presenter_form", "其他")
    heuristic_visual = set(visual_info.get("heuristic_fields", []))

    # Animation cue: only generic words in the title; always flagged for review.
    title_anim_kw = [k for k in ANIMATION_TITLE_KEYWORDS if k in title]
    is_animation = bool(title_anim_kw)
    human_appearance = visual_info.get("human_appearance", "低")
    if is_animation and face_visible == 1:
        # 標題明示 3D／2D 才直接編碼；只寫「動畫／卡通」時無法區分 2D 與 3D，留待人工判定。
        if "3D" in title.upper():
            presenter_form = "3D角色"
        elif "2D" in title.upper():
            presenter_form = "2D動畫"
        else:
            presenter_form = PENDING
        # 依操作型定義：卡通化五官或頭身比之擬人角色 → 中
        human_appearance = "中"

    # Auditory indicators
    has_audio = len(audio_info.get("segments", [])) > 0
    voice_type = "真人" if has_audio else "無語音"
    tone = cues.get("tone", "中性")
    emotion = cues.get("emotion", "無")

    # Pedagogical indicators (keyword matches only)
    has_question = 1 if cues.get("has_question") else 0
    has_exp = 1 if cues.get("has_knowledge_explanation") else 0
    has_thought = 1 if cues.get("has_thought_demo") else 0
    has_attention = 1 if cues.get("has_attention_guidance") else 0
    has_encourage = 1 if cues.get("has_encouragement") else 0

    # Social cues
    has_conv = 1 if cues.get("has_conversational_style") else 0
    has_direct_addr = 1 if cues.get("has_direct_address") else 0
    has_polite = 1 if (cues.get("has_politeness") or cues.get("has_encouragement")) else 0

    # Main role
    if has_thought:
        main_role = "peer-motivator-like"
    elif has_question and has_exp and has_direct_addr:
        main_role = "mentor-like"
    elif has_exp:
        main_role = "expert-like"
    else:
        main_role = "mixed"

    face_code = PENDING if face_visible is None else str(face_visible)
    face_known = face_visible is not None

    encoded_blocks = []
    review_items = []
    var_index = {}

    for block_def in schema:
        blk_name = block_def["block"]
        row_items = []

        for var_def in block_def["variables"]:
            var_name = var_def["name"]
            # 內建規則名稱：同名、備註欄「規則：X」或對照檔（schema_parser.assign_rules）；None 表示沒有規則
            rule = var_def["rule"] if "rule" in var_def else (var_name if var_name in KNOWN_VARIABLES else None)
            notes = var_def.get("notes", "")
            code_val = ""
            reason = ""
            review_note = ""

            if rule == "Video ID":
                code_val = assigned_id
                reason = f"依編碼架構指派流水號 {assigned_id}；{platform} 內部 ID 為 {video_info.get('platform_id')}。"

            elif rule == "來源":
                code_val = source_cat
                reason = f"發布者／頻道為「{video_info.get('uploader')}」，依平台規則歸類為{source_cat}。"

            elif rule == "發布年份":
                code_val = pub_year
                reason = f"頁面或串流詮釋資料標示之年份為 {pub_year}。"
                if pub_year in ("", "不明", None):
                    review_note = "詮釋資料未提供發布年份。"

            elif rule == "影片長度":
                code_val = str(duration)
                reason = f"播放器讀取媒體總長度為 {duration} 秒（編碼值單位：秒）。"

            elif rule == "教學者呈現形式":
                code_val = presenter_form
                if presenter_form == "真人":
                    reason = ("影格中偵測到人臉，推定為真人出鏡。" if face_visible == 1
                              else "影格無人臉但膚色比例偏高，推定為真人手部操作示範。")
                elif presenter_form == PENDING:
                    reason = (f"影格偵測到臉部，且標題含「{'、'.join(title_anim_kw)}」，推定為動畫角色，"
                              "但無法自動區分 2D 動畫與 3D 角色。")
                elif "動畫" in presenter_form or "角色" in presenter_form:
                    reason = f"影格偵測到臉部，且標題含「{'、'.join(title_anim_kw)}」，推定為{presenter_form}。"
                else:
                    reason = "影格未偵測到人臉或明顯膚色區域，推定以圖表、投影片或動畫圖層為主。"
                review_note = "依人臉與膚色統計推定，無法區分真人、虛擬真人與動畫角色。"

            elif rule == "人類外觀程度":
                code_val = human_appearance
                reason = {"高": "影格中經常出現人臉。",
                          "中": "影格中有臉部，且標題顯示為動畫／卡通角色，推定為簡化或卡通化造型。"
                          }.get(code_val, "僅局部手部或無人形角色。")
                if "human_appearance" in heuristic_visual:
                    review_note = "依畫面型態推定。"

            elif rule == "臉部可見":
                code_val = face_code
                if face_known:
                    reason = (f"共抽樣 {visual_info.get('total_frames', 0)} 張影格，含人臉影格比例 "
                              f"{face_ratio*100:.1f}%（偵測器：{visual_info.get('face_detection_method')}）。")
                else:
                    reason = f"人臉偵測未執行（{visual_info.get('face_detection_method')}）。"
                    review_note = "人臉偵測不可用，需人工判定。"

            elif rule == "表情":
                code_val = visual_info.get("facial_expression", "無")
                reason = ("畫面出現人臉，預設為「明顯」。" if code_val == "明顯"
                          else "未偵測到清晰人臉，無可觀察之面部表情。")
                if code_val != "無" or not face_known:
                    review_note = "系統未分析表情變化，僅依是否有人臉套用預設值。"

            elif rule == "身體呈現":
                code_val = visual_info.get("body_presentation", "其他")
                reason = ("影格中有人臉，但人臉框無法區分頭像、上半身與全身。" if code_val == PENDING
                          else f"依人臉與膚色統計推定為「{code_val}」。")
                if code_val != "其他 不適用" or not face_known:
                    review_note = "系統未偵測身體範圍，無法區分頭像、上半身與全身。"

            elif rule == "動作／手勢":
                code_val = visual_info.get("gestures", "無")
                reason = ("畫面有人物或手部，預設為教學指示性手勢。" if code_val == "教學指示性"
                          else "畫面未見代理人人物或手部。")
                if code_val != "無" or not face_known:
                    review_note = "系統未分析動作，僅依畫面型態套用預設值。"

            elif rule == "視線／面向":
                code_val = visual_info.get("gaze_orientation", "不明")
                reason = f"依畫面型態推定為「{code_val}」。"
                if code_val != "不明" or not face_known:
                    review_note = "系統未分析視線方向。"

            elif rule == "語音類型":
                code_val = voice_type
                reason = (f"音訊轉錄出 {len(audio_info.get('segments', []))} 句語音。" if has_audio
                          else "音訊未轉錄出任何語句。")
                if has_audio:
                    review_note = "系統無法區分真人錄音與合成語音（TTS），預設為真人。"

            elif rule == "語調":
                code_val = tone
                reason = ("逐字稿含問句或多處對話式語句，推定為表達性。" if tone == "表達性"
                          else "逐字稿以陳述句為主，推定為中性。")
                review_note = "由逐字稿文字推定，未分析實際聲學語調。"

            elif rule == "情緒表現":
                code_val = emotion
                reason = {"明顯": f"逐字稿出現鼓勵語（例：「{_ex(cues, 'encouragement_examples')}」）。",
                          "弱": "有語音但未出現鼓勵／情緒詞。"}.get(emotion, "無語音。")
                if has_audio:
                    review_note = "由關鍵詞推定，未分析聲音情緒。"

            elif rule == "主要角色":
                code_val = main_role
                reason = (f"依功能線索推定：思考示範={has_thought}、提問={has_question}、"
                          f"知識講解={has_exp}、直接稱呼={has_direct_addr}。")
                if has_audio:
                    review_note = ROLE_REVIEW_NOTE

            elif rule == "知識講解":
                code_val = str(has_exp)
                if has_exp:
                    reason = f"逐字稿含定義／說明句型（例：「{_ex(cues, 'explanation_examples')}」）。"
                else:
                    reason = "逐字稿未命中定義／說明句型。"

            elif rule == "提問":
                code_val = str(has_question)
                reason = (f"逐字稿含 {cues.get('question_count', 0)} 處問句（例：「{_ex(cues, 'question_examples')}」）。"
                          if has_question else "逐字稿未偵測到問句或疑問詞。")

            elif rule == "思考示範":
                code_val = str(has_thought)
                reason = (f"逐字稿含自我推理句型（例：「{_ex(cues, 'thought_examples')}」）。" if has_thought
                          else "逐字稿未命中思考示範句型。")

            elif rule == "注意引導":
                code_val = str(has_attention)
                reason = (f"逐字稿含注意引導語（例：「{_ex(cues, 'attention_examples')}」）。" if has_attention
                          else "逐字稿未命中注意引導語。")
                review_note = "僅檢查口語，未分析畫面上的箭頭、框線等視覺標註；請一併查看影格總覽。"

            elif rule == "鼓勵／情感支持":
                code_val = str(has_encourage)
                reason = (f"逐字稿含鼓勵語（例：「{_ex(cues, 'encouragement_examples')}」）。" if has_encourage
                          else "逐字稿未命中鼓勵語。")

            elif rule == "對話式語言":
                code_val = str(has_conv)
                reason = (f"逐字稿含對話式語法（例：「{_ex(cues, 'conversational_examples')}」）。" if has_conv
                          else "逐字稿未命中「我們」、「你看」等對話式語法。")

            elif rule == "直接稱呼學習者":
                code_val = str(has_direct_addr)
                reason = (f"逐字稿含直接稱呼（例：「{_ex(cues, 'direct_address_examples')}」）。" if has_direct_addr
                          else "逐字稿未命中「同學們」、「小朋友」等稱呼。")

            elif rule == "禮貌／鼓勵語句":
                code_val = str(has_polite)
                if cues.get("has_politeness"):
                    reason = f"逐字稿含禮貌語（例：「{_ex(cues, 'politeness_examples')}」）。"
                elif cues.get("has_encouragement"):
                    reason = f"逐字稿含鼓勵語（例：「{_ex(cues, 'encouragement_examples')}」）。"
                else:
                    reason = "逐字稿未命中禮貌語（「請」、「謝謝」、「歡迎」等）或鼓勵語。"

            elif rule in ("性別呈現", "年齡組別", "服裝"):
                if face_visible == 1 or face_visible is None:
                    code_val = PENDING
                    reason = ("影格中有人物，但系統未分析外觀屬性。" if face_visible == 1
                              else "人臉偵測不可用。")
                    review_note = f"「{var_name}」需人工觀看影片判定。"
                else:
                    code_val = "不明" if rule != "服裝" else "其他 不適用"
                    reason = "影格未偵測到人臉，無外觀特徵可供判定。"

            elif rule == "擬人化程度":
                code_val = human_appearance
                reason = f"沿用「人類外觀程度」之推定值（{code_val}）。"

            elif rule == "主要角色定位":
                code_val = {"expert-like": "expert", "mentor-like": "mentor",
                            "peer-motivator-like": "peer-motivator"}.get(main_role, "mixed")
                reason = f"沿用「主要角色」之推定值（{main_role}）。"
                if has_audio:
                    review_note = ROLE_REVIEW_NOTE

            elif rule == "新出現特徵":
                if face_visible == 0 and max_skin > 0.2:
                    code_val = "（系統初步描述）局部真人手部實物操作"
                elif is_animation:
                    code_val = "（系統初步描述）動畫角色情境敘事"
                elif face_visible == 1:
                    code_val = "（系統初步描述）真人出鏡講授"
                else:
                    code_val = "（系統初步描述）圖文動態解析"
                reason = "依畫面型態產生的初步描述，非實際觀察到的新特徵。"
                review_note = "開放紀錄需由研究者觀看影片後填寫。"

            elif rule == "判定困難／備忘":
                # Filled after all other rows are coded (see below).
                code_val = "__PENDING__"

            else:
                code_val = PENDING
                reason = "編碼表中的這個變項沒有對應的內建規則。"
                review_note = ("無自動判定規則；請依編碼表的定義與選項判定。若它其實是既有變項改名，"
                               "可用 --aliases 對照檔或在備註欄寫「規則：<內建變項名稱>」沿用規則。")

            if rule in TRANSCRIPT_VARIABLES and has_audio:
                review_note = TRANSCRIPT_REVIEW_NOTE + (f" {review_note}" if review_note else "")

            # 編碼表選項改過時，規則算出的值可能不在新選項內：改為待人工判定並列入覆核
            if rule not in FREE_TEXT_RULES and code_val != PENDING:
                ok, _msg = check_code(code_val, var_def.get("options", ""))
                if not ok:
                    reason = f"規則推定值為「{code_val}」（{reason}）"
                    review_note = (f"規則值「{code_val}」不在本編碼表的選項內（{var_def.get('options', '')}），"
                                   "請依新選項判定。")
                    code_val = PENDING

            if not review_note and any(n in notes for n in PROVISIONAL_NOTES):
                review_note = f"編碼架構標記為 {notes}，建議人工覆核。"

            row = {
                "variable": var_name,
                "rule": rule,
                "options": var_def.get("options", ""),
                "code": code_val,
                "reason": reason,
                "review": bool(review_note),
                "source": "pending" if code_val == PENDING else "rule",
                "review_note": review_note
            }
            if review_note:
                review_items.append(var_name)
            var_index[var_name] = row
            row_items.append(row)

        encoded_blocks.append({"block": blk_name, "rows": row_items})

    memo = next((r for r in var_index.values() if r["rule"] == "判定困難／備忘"), None)
    if memo:
        if review_items:
            memo["code"] = f"需人工覆核 {len(review_items)} 項：" + "、".join(review_items)
            memo["reason"] = "以下變項由規則推定或系統無法判定，詳見各列覆核說明。"
        else:
            memo["code"] = "無"
            memo["reason"] = "所有變項皆有直接偵測證據。"

    return {
        "video_id": assigned_id,
        "title": title,
        "platform": platform,
        "duration": duration,
        "publish_year": pub_year,
        "source": source_cat,
        "review_items": review_items,
        "encoded_blocks": encoded_blocks
    }
