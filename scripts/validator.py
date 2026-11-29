#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
validator.py - Automated post-coding verification and quality check engine (抽驗機制).
"""

import json

def validate_coding(coded_data, audio_info, visual_info):
    """
    Validates coded variables against ground-truth multimodal facts.
    Returns a validation report with pass/fail checks, confidence score, and review alerts.
    """
    vid = coded_data["video_id"]
    title = coded_data["title"]

    # Flatten coded variables into dict
    vars_map = {}
    reasons_map = {}
    for blk in coded_data["encoded_blocks"]:
        for row in blk["rows"]:
            vars_map[row["variable"]] = str(row["code"]).strip()
            reasons_map[row["variable"]] = row["reason"]

    checks = []

    # Check 1: Face Visibility vs Face Detection
    max_faces = visual_info.get("max_faces", 0)
    face_ratio = visual_info.get("face_ratio", 0.0)
    coded_face = vars_map.get("臉部可見", "0")

    if face_ratio > 0.15:
        expected_face = "1"
    else:
        expected_face = "0"

    face_check_pass = (coded_face == expected_face)
    checks.append({
        "rule_id": "V_RULE_01",
        "dimension": "視覺擬人化 - 臉部可見",
        "passed": face_check_pass,
        "detail": f"編碼值: {coded_face}，檢測值: 臉部影格比例 {face_ratio*100:.1f}% (最高人臉數: {max_faces})",
        "status": "PASS" if face_check_pass else "FAIL"
    })

    # Check 2: Questioning Cue vs Transcript Text
    cues = audio_info.get("cues", {})
    has_q = cues.get("has_question", False)
    coded_q = vars_map.get("提問", "0")
    expected_q = "1" if has_q else "0"

    q_check_pass = (coded_q == expected_q)
    checks.append({
        "rule_id": "V_RULE_02",
        "dimension": "角色功能 - 提問",
        "passed": q_check_pass,
        "detail": f"編碼值: {coded_q}，逐字稿問句偵測數: {cues.get('question_count', 0)} 處",
        "status": "PASS" if q_check_pass else "FAIL"
    })

    # Check 3: Audio Presence vs Voice Type
    seg_count = len(audio_info.get("segments", []))
    coded_voice = vars_map.get("語音類型", "無語音")
    if seg_count > 0:
        voice_check_pass = (coded_voice in ["真人", "自然合成", "明顯合成"])
    else:
        voice_check_pass = (coded_voice == "無語音")

    checks.append({
        "rule_id": "V_RULE_03",
        "dimension": "聽覺擬人化 - 語音類型",
        "passed": voice_check_pass,
        "detail": f"編碼值: {coded_voice}，音訊轉錄句數: {seg_count} 句",
        "status": "PASS" if voice_check_pass else "FAIL"
    })

    # Check 4: Body Presentation vs Human Appearance Consistency
    body_val = vars_map.get("身體呈現", "")
    appear_val = vars_map.get("人類外觀程度", "")

    if "手部" in body_val:
        emb_pass = (appear_val == "低" and coded_face == "0")
        emb_detail = f"局部手部操作示範，外觀程度應為低且無臉部 (實測: 外觀={appear_val}, 臉部={coded_face})"
    elif appear_val == "高":
        emb_pass = ("上半身" in body_val or "全身" in body_val or "頭像" in body_val)
        emb_detail = f"高度人類外觀，身體呈現應為頭像/上半身/全身 (實測: {body_val})"
    else:
        emb_pass = True
        emb_detail = f"外觀程度={appear_val}，身體呈現={body_val}，邏輯相符"

    checks.append({
        "rule_id": "V_RULE_04",
        "dimension": "視覺具身性邏輯連貫性",
        "passed": emb_pass,
        "detail": emb_detail,
        "status": "PASS" if emb_pass else "FAIL"
    })

    # Check 5: Main Role vs Knowledge Explanation
    role_val = vars_map.get("主要角色", "")
    exp_val = vars_map.get("知識講解", "0")
    if "expert" in role_val:
        role_pass = (exp_val == "1")
        role_detail = f"專家型角色應具備知識講解 (實測: 角色={role_val}, 知識講解={exp_val})"
    else:
        role_pass = True
        role_detail = f"角色={role_val}，功能配置合理"

    checks.append({
        "rule_id": "V_RULE_05",
        "dimension": "主要角色與功能配置連貫性",
        "passed": role_pass,
        "detail": role_detail,
        "status": "PASS" if role_pass else "FAIL"
    })

    # Calculate overall confidence score
    passed_count = sum(1 for c in checks if c["passed"])
    total_checks = len(checks)
    confidence_score = round((passed_count / total_checks) * 100, 1)

    overall_status = "PASS" if confidence_score == 100 else ("WARN" if confidence_score >= 80 else "FAIL")

    return {
        "video_id": vid,
        "title": title,
        "overall_status": overall_status,
        "confidence_score": confidence_score,
        "passed_checks": f"{passed_count} / {total_checks}",
        "checks": checks
    }


def print_validation_report(report):
    print("=" * 60)
    print(f"【抽驗核對報告】Video ID: {report['video_id']} - {report['title']}")
    print(f"抽驗結果狀態: [{report['overall_status']}]　可信度評分: {report['confidence_score']}%　通過項數: {report['passed_checks']}")
    print("-" * 60)
    for c in report["checks"]:
        icon = "✅" if c["passed"] else "❌"
        print(f" {icon} [{c['rule_id']}] {c['dimension']}: {c['status']}")
        print(f"    佐證細節: {c['detail']}")
    print("=" * 60)
