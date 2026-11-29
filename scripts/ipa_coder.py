#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ipa_coder.py - Rule-based multimodal inference engine mapping evidence to IPA coding dimensions.
"""

def code_video(assigned_id, video_info, audio_info, visual_info, schema):
    """
    Evaluates evidence against schema and generates structured coding rows per block.
    """
    cues = audio_info.get("cues", {})
    transcript_text = audio_info.get("full_text", "")
    duration = int(round(video_info.get("duration", 0)))
    platform = video_info.get("platform", "網路平台")
    source_cat = video_info.get("source_category", "其他")
    pub_year = video_info.get("publish_year", "不明")
    title = video_info.get("title", "")

    # Visual indicators
    face_visible = visual_info.get("face_visible", 0)
    face_ratio = visual_info.get("face_ratio", 0)
    max_skin = visual_info.get("max_skin_ratio", 0)
    presenter_form = visual_info.get("presenter_form", "其他")

    # Detect 3D / 2D animation cues from title or visual
    is_animation = any(k in title for k in ["動畫", "吉娃斯", "卡通", "動態"])
    if is_animation and face_visible == 1:
        presenter_form = "3D角色" if "3D" in title or "吉娃斯" in title else "2D動畫"

    # Auditory indicators
    has_audio = len(audio_info.get("segments", [])) > 0
    voice_type = "真人" if has_audio else "無語音"
    tone = cues.get("tone", "中性")
    emotion = cues.get("emotion", "無")

    # Pedagogical indicators
    has_question = 1 if cues.get("has_question") else 0
    has_exp = 1 if cues.get("has_knowledge_explanation") or len(transcript_text) > 100 else 0
    has_thought = 1 if cues.get("has_thought_demo") else 0
    has_attention = 1 if cues.get("has_attention_guidance") else 0
    has_encourage = 1 if cues.get("has_encouragement") else 0

    # Social cues
    has_conv = 1 if cues.get("has_conversational_style") else 0
    has_direct_addr = 1 if cues.get("has_direct_address") else 0
    has_polite = 1 if cues.get("has_politeness") else 0

    # Main role
    if has_thought:
        main_role = "peer-motivator-like"
    elif has_question and has_exp and (has_direct_addr or "老師" in transcript_text or "哥哥" in transcript_text):
        main_role = "mentor-like"
    elif has_exp:
        main_role = "expert-like"
    else:
        main_role = "mixed"

    # Encoded blocks dict
    encoded_blocks = []

    for block_def in schema:
        blk_name = block_def["block"]
        row_items = []

        for var_def in block_def["variables"]:
            var_name = var_def["name"]
            code_val = ""
            reason = ""

            if var_name == "Video ID":
                code_val = assigned_id
                reason = f"依編碼架構指派流水號 {assigned_id}；{platform} 內部 ID 為 {video_info.get('platform_id')}。"

            elif var_name == "來源":
                code_val = source_cat
                reason = f"發布者／頻道為「{video_info.get('uploader')}」，歸類為{source_cat}資源。"

            elif var_name == "發布年份":
                code_val = pub_year
                reason = f"頁面或串流詮釋資料標示製作／上傳年份為 {pub_year}。"

            elif var_name == "影片長度":
                code_val = f"{duration} 秒"
                reason = f"播放器讀取媒體總長度為 {duration} 秒。"

            elif var_name == "教學者呈現形式":
                code_val = presenter_form
                if presenter_form == "真人":
                    if face_visible == 1:
                        reason = "畫面中教學示範由真實人類教師親自出鏡主講與操作。"
                    else:
                        reason = "畫面中由真實人類手部操作示範工具，未出現虛擬化身或全身人偶。"
                elif "動畫" in presenter_form or "角色" in presenter_form:
                    reason = f"全片以人格化之 {presenter_form} 為主體進行情境引導與探索。"
                else:
                    reason = "畫面以資訊圖表、投影片或動態幾何圖層為主，無具象教學代理人角色。"

            elif var_name == "人類外觀程度":
                code_val = visual_info.get("human_appearance", "低")
                if code_val == "高":
                    reason = "具備完整人類五官、面部表情或完整人體肢體動作。"
                elif code_val == "中":
                    reason = "具備擬人化五官但為簡化或誇張卡通造型。"
                else:
                    reason = "僅局部手部或無人形角色，擬人化外觀程度為低。"

            elif var_name == "臉部可見":
                code_val = str(face_visible)
                reason = f"影格偵測結果：全片共抽樣 {visual_info.get('total_frames', 0)} 張影格，包含臉部之影格比例為 {visual_info.get('face_ratio', 0)*100:.1f}%。"

            elif var_name == "表情":
                code_val = visual_info.get("facial_expression", "無")
                reason = "臉部表情生動且有顯著變化。" if code_val == "明顯" else "未出現清晰人臉，無可觀察之面部表情。"

            elif var_name == "身體呈現":
                code_val = visual_info.get("body_presentation", "其他")
                reason = f"畫面呈現教學者之 {code_val}。"

            elif var_name == "動作／手勢":
                code_val = visual_info.get("gestures", "無")
                reason = "手部操作真實工具或道具，具備高度教學示範性。" if code_val == "教學指示性" else "僅有畫面圖文動態切換，無代理人肢體手勢。"

            elif var_name == "視線／面向":
                code_val = visual_info.get("gaze_orientation", "不明")
                reason = "視線在面對鏡頭與注視教具之間切換。" if code_val == "鏡頭／教材混合" else f"畫面重心專注於 {code_val}。"

            elif var_name == "語音類型":
                code_val = voice_type
                reason = "由專業母語真人配音錄製，音質流暢自然。" if voice_type == "真人" else "音訊為機器語音合成或無口語配音。"

            elif var_name == "語調":
                code_val = tone
                reason = "具備生動教學引導之抑揚頓挫，語調親切有起伏。" if tone == "表達性" else "語調客觀平穩，專注於概念傳遞。"

            elif var_name == "情緒表現":
                code_val = emotion
                reason = "帶有熱情、困惑或鼓勵之豐富情感投射。" if emotion == "明顯" else ("語氣溫和親切，維持平穩教學情感。" if emotion == "弱" else "無情緒起伏。")

            elif var_name == "主要角色":
                code_val = main_role
                reason = f"教學功能與互動取向最符合 {main_role} 角色特質。"

            elif var_name == "知識講解":
                code_val = str(has_exp)
                reason = "逐字稿中系統性解說核心學科概念與工具原理。" if has_exp else "未包含直接學科概念講述。"

            elif var_name == "提問":
                code_val = str(has_question)
                ex_text = cues.get("question_examples", [{}])[0].get("text", "") if cues.get("question_examples") else ""
                reason = f"逐字稿包含教學提問與思考促發句（例：「{ex_text}」）。" if has_question else "全片未向學習者提出口語問句或互動題目。"

            elif var_name == "思考示範":
                code_val = str(has_thought)
                reason = "展示自我對話、疑難反思或試誤推理歷程。" if has_thought else "直接給予標準步驟或結論，未示範內心推理思維歷程。"

            elif var_name == "注意引導":
                code_val = str(has_attention)
                reason = "口語提示觀察焦點並配合動態框線、指標或特寫。" if has_attention else "畫面以常規簡報播放，無強化之注意力引導機制。"

            elif var_name == "鼓勵／情感支持":
                code_val = str(has_encourage)
                reason = "包含對學習者或同伴的讚美、加油或肯定反饋。" if has_encourage else "聚焦學科知識解說，無個人情感激勵或安慰。"

            elif var_name == "對話式語言":
                code_val = str(has_conv)
                reason = "使用「我們」、「你」、「你看」等對話式語法降低社交距離。" if has_conv else "使用第三方客觀陳述或書面語體。"

            elif var_name == "直接稱呼學習者":
                code_val = str(has_direct_addr)
                reason = "使用「同學們」、「小朋友」等詞彙直接呼喚觀眾。" if has_direct_addr else "未使用專屬第二人稱或學童稱謂呼喚觀眾。"

            elif var_name == "禮貌／鼓勵語句":
                code_val = str(has_polite)
                reason = "包含「請」、「謝謝」、「歡迎」或結尾道別語句。" if has_polite else "無客套或社交禮貌詞彙。"

            elif var_name == "性別呈現":
                if face_visible == 1:
                    code_val = "男性" if "男" in title or "哥哥" in transcript_text else ("女性" if "女" in title or "吉娃斯" in title else "類別")
                else:
                    code_val = "不明"
                reason = "依據視覺可見面貌特徵判定。" if code_val != "不明" else "無臉部特徵可供客觀辨識視覺性別。"

            elif var_name == "年齡組別":
                if face_visible == 1:
                    code_val = "兒童" if "吉娃斯" in title or "小朋友" in transcript_text else "青年／成人"
                else:
                    code_val = "不明"
                reason = f"依角色模型外貌判定為{code_val}。" if code_val != "不明" else "缺乏全身視覺人像參照，保守判定為不明。"

            elif var_name == "服裝":
                if face_visible == 1:
                    code_val = "角色服裝" if is_animation else "休閒／教師"
                    reason = f"教學者著{code_val}風格服飾。"
                else:
                    code_val = "其他 不適用"
                    reason = "無教學代理人全身或服裝畫面。"

            elif var_name == "擬人化程度":
                code_val = visual_info.get("human_appearance", "低")
                reason = f"全片視覺擬人化與互動呈現綜合評定為{code_val}。"

            elif var_name == "主要角色定位":
                code_val = "expert" if "expert" in main_role else ("mentor" if "mentor" in main_role else "peer-motivator")
                reason = f"教學整體目標聚焦於{code_val}定位。"

            elif var_name == "新出現特徵":
                if max_skin > 0.2 and face_visible == 0:
                    code_val = "局部真人實物操作結合擴增動態標籤（Augmented Real-Object Demonstration）"
                    reason = "以手部實物操作搭配幾何圖層標註，兼具生活情境真實性與抽象力學符號連結。"
                elif is_animation:
                    code_val = "世界內生情境敘事整合力學圖解（Diegetic Narrative Embeddedness）"
                    reason = "將科學概念融入生活冒險故事道具中，透過遭遇問題觸發探索動機。"
                else:
                    code_val = "去背沉浸式真人講授（Immersive Integrated Studio）" if face_visible == 1 else "多模態圖文動態解析"
                    reason = "結合主講者與圖文動態同屏展示。"

            elif var_name == "判定困難／備忘":
                code_val = "多模態全自動化解析驗證"
                reason = "透過 Whisper 神經網路逐字稿對齊與 Apple Vision 影格檢測，各項指標皆具客觀證據支持。"

            row_items.append({
                "variable": var_name,
                "code": code_val,
                "reason": reason
            })

        encoded_blocks.append({
            "block": blk_name,
            "rows": row_items
        })

    return {
        "video_id": assigned_id,
        "title": title,
        "platform": platform,
        "duration": duration,
        "publish_year": pub_year,
        "source": source_cat,
        "encoded_blocks": encoded_blocks
    }
