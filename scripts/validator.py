#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
validator.py - Automated post-coding consistency check (抽驗機制).

注意：本模組檢查的是「編碼值」與「系統自身偵測結果」以及變項之間的邏輯是否一致，
用來抓出程式錯誤或手動改寫後的矛盾。它使用的偵測數據與編碼器相同，
因此「通過」不代表編碼正確，不能當作評分者間信度或準確率報告。
"""

from vision_analyzer import FACE_RATIO_THRESHOLD
from schema_parser import check_code, PENDING_CODE

DISCLAIMER = "本抽驗僅檢查編碼與系統偵測結果是否一致，不代表編碼正確率；請搭配人工覆核清單。"


def _check(rule_id, dimension, passed, detail):
    status = "SKIP" if passed is None else ("PASS" if passed else "FAIL")
    return {"rule_id": rule_id, "dimension": dimension, "passed": passed, "detail": detail, "status": status}


def validate_coding(coded_data, audio_info, visual_info):
    """
    Validates coded variables against the pipeline's detected facts.
    Returns a report with per-rule results, consistency rate and the manual-review list.
    """
    vars_map = {}
    src_map = {}
    all_rows = []
    for blk in coded_data["encoded_blocks"]:
        for row in blk["rows"]:
            # 以內建規則名稱索引，編碼表改名（對照檔／備註欄）後檢核仍找得到變項
            key = row["rule"] if "rule" in row else row["variable"]
            if key:
                vars_map[key] = str(row["code"]).strip()
                src_map[key] = row.get("source", "rule")
            all_rows.append(row)

    checks = []

    # V_RULE_01: Face visibility vs face detection (same threshold as the analyzer)
    coded_face = vars_map.get("臉部可見")
    face_ratio = visual_info.get("face_ratio", 0.0)
    if coded_face is None:
        checks.append(_check("V_RULE_01", "視覺擬人化 - 臉部可見", None, "編碼架構無此變項"))
    elif not visual_info.get("face_detection_available", True):
        checks.append(_check("V_RULE_01", "視覺擬人化 - 臉部可見", None,
                             f"人臉偵測不可用（{visual_info.get('face_detection_method')}），需人工判定"))
    else:
        expected = "1" if face_ratio > FACE_RATIO_THRESHOLD else "0"
        checks.append(_check("V_RULE_01", "視覺擬人化 - 臉部可見", coded_face == expected,
                             f"編碼值: {coded_face}，預期: {expected}（含人臉影格比例 {face_ratio*100:.1f}%，"
                             f"門檻 {FACE_RATIO_THRESHOLD*100:.0f}%，最高人臉數 {visual_info.get('max_faces', 0)}）"))

    # V_RULE_02: Questioning cue vs transcript
    cues = audio_info.get("cues", {})
    coded_q = vars_map.get("提問")
    if coded_q is None:
        checks.append(_check("V_RULE_02", "角色功能 - 提問", None, "編碼架構無此變項"))
    elif src_map.get("提問") == "agent":
        checks.append(_check("V_RULE_02", "角色功能 - 提問", None,
                             f"已由 Agent 依完整逐字稿判定為 {coded_q}（引用句已核對），不再以關鍵詞比對"))
    else:
        expected_q = "1" if cues.get("has_question") else "0"
        checks.append(_check("V_RULE_02", "角色功能 - 提問", coded_q == expected_q,
                             f"編碼值: {coded_q}，逐字稿問句偵測數: {cues.get('question_count', 0)} 處"))

    # V_RULE_03: Audio presence vs voice type
    seg_count = len(audio_info.get("segments", []))
    coded_voice = vars_map.get("語音類型")
    if coded_voice is None:
        checks.append(_check("V_RULE_03", "聽覺擬人化 - 語音類型", None, "編碼架構無此變項"))
    else:
        ok = (coded_voice != "無語音") if seg_count > 0 else (coded_voice == "無語音")
        checks.append(_check("V_RULE_03", "聽覺擬人化 - 語音類型", ok,
                             f"編碼值: {coded_voice}，音訊轉錄句數: {seg_count} 句"))

    # V_RULE_04: Embodiment logic
    body_val = vars_map.get("身體呈現", "")
    appear_val = vars_map.get("人類外觀程度", "")
    face_val = vars_map.get("臉部可見", "")
    if "手部" in body_val:
        ok = (appear_val == "低" and face_val == "0")
        detail = f"局部手部操作，外觀程度應為低且無臉部（實測: 外觀={appear_val}, 臉部={face_val}）"
    elif appear_val == "高":
        ok = body_val == PENDING_CODE or any(k in body_val for k in ("上半身", "全身", "頭像"))
        detail = f"高度人類外觀，身體呈現應為頭像／上半身／全身（實測: {body_val}）"
    else:
        ok = True
        detail = f"外觀程度={appear_val}，身體呈現={body_val}，邏輯相符"
    checks.append(_check("V_RULE_04", "視覺具身性邏輯連貫性", ok, detail))

    # V_RULE_05: Main role vs knowledge explanation
    role_val = vars_map.get("主要角色", "")
    exp_val = vars_map.get("知識講解", "0")
    if "expert" in role_val:
        ok = (exp_val == "1")
        detail = f"專家型角色應具備知識講解（實測: 角色={role_val}, 知識講解={exp_val}）"
    else:
        ok = True
        detail = f"角色={role_val}，無須檢查知識講解"
    checks.append(_check("V_RULE_05", "主要角色與功能配置連貫性", ok, detail))

    # V_RULE_06: Metadata completeness
    problems = []
    if not (coded_data.get("duration") or 0) > 0:
        problems.append("影片長度不大於 0")
    if not str(coded_data.get("title") or "").strip():
        problems.append("標題空白")
    if not str(coded_data.get("video_id") or "").strip():
        problems.append("Video ID 空白")
    checks.append(_check("V_RULE_06", "詮釋資料完整性", not problems,
                         "；".join(problems) if problems else
                         f"長度 {coded_data.get('duration')} 秒，標題與 ID 皆已填寫"))

    # V_RULE_07: Every code must be an allowed value of the coding schema
    invalid = []
    for row in all_rows:
        ok, msg = check_code(row["code"], row.get("options", ""))
        if not ok:
            invalid.append(f"{row['variable']}：{msg}")
    checks.append(_check("V_RULE_07", "編碼值符合編碼表選項", not invalid,
                         "；".join(invalid) if invalid else f"{len(all_rows)} 個變項皆為允許值或「待人工判定」"))

    # V_RULE_08: Encouragement implies 禮貌／鼓勵語句
    enc_val, pol_val = vars_map.get("鼓勵／情感支持"), vars_map.get("禮貌／鼓勵語句")
    if enc_val is None or pol_val is None:
        checks.append(_check("V_RULE_08", "鼓勵與禮貌／鼓勵語句連貫性", None, "編碼架構缺少其中一個變項"))
    elif PENDING_CODE in (enc_val, pol_val):
        checks.append(_check("V_RULE_08", "鼓勵與禮貌／鼓勵語句連貫性", None, "其中一項待人工判定"))
    else:
        checks.append(_check("V_RULE_08", "鼓勵與禮貌／鼓勵語句連貫性", not (enc_val == "1" and pol_val != "1"),
                             f"鼓勵／情感支持={enc_val}，禮貌／鼓勵語句={pol_val}"
                             "（有鼓勵語時，禮貌／鼓勵語句也必須為 1）"))

    evaluated = [c for c in checks if c["passed"] is not None]
    passed_count = sum(1 for c in evaluated if c["passed"])
    total = len(evaluated)
    rate = round(passed_count / total * 100, 1) if total else 0.0
    if total == 0:
        overall = "SKIP"
    elif passed_count == total:
        overall = "PASS"
    elif rate >= 80:
        overall = "WARN"
    else:
        overall = "FAIL"

    review_items = coded_data.get("review_items", [])
    pending_items = [r["variable"] for r in all_rows if str(r["code"]).strip() == PENDING_CODE]
    return {
        "pending_items": pending_items,
        "video_id": coded_data["video_id"],
        "title": coded_data["title"],
        "overall_status": overall,
        "consistency_rate": rate,
        "passed_checks": f"{passed_count} / {total}",
        "skipped_checks": len(checks) - total,
        "checks": checks,
        "review_items": review_items,
        "disclaimer": DISCLAIMER
    }


def print_validation_report(report):
    icons = {"PASS": "✅", "FAIL": "❌", "SKIP": "⏭️"}
    print("=" * 60)
    print(f"【一致性抽驗報告】Video ID: {report['video_id']} - {report['title']}")
    print(f"抽驗結果: [{report['overall_status']}]　一致性通過率: {report['consistency_rate']}%　"
          f"通過項數: {report['passed_checks']}　略過: {report['skipped_checks']}")
    print(f"說明: {report['disclaimer']}")
    print("-" * 60)
    for c in report["checks"]:
        print(f" {icons[c['status']]} [{c['rule_id']}] {c['dimension']}: {c['status']}")
        print(f"    細節: {c['detail']}")
    print("-" * 60)
    pend = report.get("pending_items", [])
    if pend:
        print(f"✍️  待人工判定 {len(pend)} 項（匯入統計前必須補填）: " + "、".join(pend))
    items = report.get("review_items", [])
    if items:
        print(f"⚠️  需人工覆核 {len(items)} 項: " + "、".join(items))
    else:
        print("需人工覆核: 無")
    print("=" * 60)
