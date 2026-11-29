#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
review.py - Agent／人工覆核迴圈。

流程：
  1. pipeline.py 為每支影片產出 <ID>_review.json：列出需覆核的變項、允許值、目前編碼與證據位置。
  2. Agent（或研究者）查看 contact_sheet.jpg、<ID>_evidence.json，為每個項目填寫
     decision.code / decision.reason / decision.evidence。不確定就保留 null。
  3. 執行 `python review.py apply --outdir <輸出資料夾>`：
     檢查每個 decision 是否為編碼表允許值 → 寫回 <ID>_coded.json → 重新匯出報告與抽驗 →
     重建批次總表。不合法的值不會寫入，會列出錯誤並以結束碼 1 結束，修正後重跑即可。

Usage:
  python review.py status --outdir <dir>
  python review.py apply  --outdir <dir> [--id V001 V002]
"""

import os
import sys
import glob
import json
import argparse

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from schema_parser import parse_options, check_code, PENDING_CODE

MEMO_VAR = "判定困難／備忘"
AGENT_TAG = "[Agent 判定]"


def _rows(coded):
    for blk in coded["encoded_blocks"]:
        for row in blk["rows"]:
            yield blk["block"], row


def _paths(out_dir, vid):
    return {k: os.path.join(out_dir, f"{vid}{suffix}") for k, suffix in {
        "coded": "_coded.json", "evidence": "_evidence.json", "review": "_review.json",
        "validation": "_validation.json", "docx": ".docx", "xlsx": ".xlsx", "csv": ".csv"}.items()}


def refresh_review_state(coded):
    """Recomputes review_items, agent_items and the 判定困難／備忘 row after codes change."""
    review_items, agent_items = [], []
    memo = None
    for _, row in _rows(coded):
        if row["variable"] == MEMO_VAR:
            memo = row
            continue
        if row.get("source") == "agent":
            agent_items.append(row["variable"])
        elif row.get("review") or str(row.get("code")).strip() == PENDING_CODE:
            review_items.append(row["variable"])
    coded["review_items"] = review_items
    coded["agent_items"] = agent_items
    if memo is not None:
        parts = []
        if review_items:
            parts.append(f"需人工覆核 {len(review_items)} 項：" + "、".join(review_items))
        if agent_items:
            parts.append(f"Agent 已初判 {len(agent_items)} 項：" + "、".join(agent_items))
        memo["code"] = "；".join(parts) if parts else "無"
        memo["reason"] = ("規則推定、系統無法判定或 Agent 初判之變項，詳見各列說明；Agent 初判仍建議人工抽查。"
                          if parts else "所有變項皆有直接偵測證據。")
        memo["source"] = "rule"
    return coded


def build_review(coded, evidence_path, contact_sheet, out_path):
    """Writes the review worksheet for one video and returns its path."""
    items = []
    for blk_name, row in _rows(coded):
        if row["variable"] == MEMO_VAR:
            continue
        if not (row.get("review") or str(row.get("code")).strip() == PENDING_CODE):
            continue
        rule = parse_options(row.get("options", ""))
        items.append({
            "block": blk_name,
            "variable": row["variable"],
            "allowed": rule["choices"] if rule["type"] == "categorical" else rule["type"],
            "options_text": row.get("options", ""),
            "current_code": row["code"],
            "current_reason": row["reason"],
            "why_review": row.get("review_note", ""),
            "decision": {"code": None, "reason": "", "evidence": ""}
        })
    doc = {
        "video_id": coded["video_id"],
        "title": coded["title"],
        "instructions": (
            "查看 contact_sheet（影格總覽，左上角為編號與約略時間）與 evidence（完整逐字稿、命中句、"
            "每格人臉數與膚色比例），依 references/coding_rules.md 的操作型定義，"
            "為每個項目填 decision.code（必須是 allowed 中的值，或『其他 說明』）、decision.reason"
            "（判定理由）、decision.evidence（影格編號或逐字稿時間）。無法判定就保留 code 為 null。"
            "填完執行：python review.py apply --outdir <輸出資料夾>"),
        "contact_sheet": contact_sheet,
        "evidence": evidence_path,
        "items": items
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)
    return out_path


def apply_review(out_dir, vid, formats=("docx", "xlsx", "csv")):
    """Applies filled decisions for one video. Returns (applied_count, errors)."""
    from exporter import export_word, export_excel, export_csv
    from validator import validate_coding, print_validation_report

    p = _paths(out_dir, vid)
    for k in ("coded", "evidence", "review"):
        if not os.path.exists(p[k]):
            return 0, [f"{vid}: 找不到 {os.path.basename(p[k])}，請先執行 pipeline.py"]
    with open(p["coded"], encoding="utf-8") as f:
        coded = json.load(f)
    with open(p["evidence"], encoding="utf-8") as f:
        evidence = json.load(f)
    with open(p["review"], encoding="utf-8") as f:
        review = json.load(f)

    rows = {row["variable"]: row for _, row in _rows(coded)}
    applied, errors = 0, []
    for item in review.get("items", []):
        dec = item.get("decision") or {}
        code = dec.get("code")
        if code is None or str(code).strip() == "":
            continue
        code = str(code).strip()
        var = item["variable"]
        row = rows.get(var)
        if row is None:
            errors.append(f"{vid} {var}: 編碼表中沒有這個變項")
            continue
        ok, msg = check_code(code, row.get("options", ""))
        if not ok or code == PENDING_CODE:
            errors.append(f"{vid} {var}: {msg or '決定值不能是待人工判定，請改填 null'}")
            continue
        if not str(dec.get("reason") or "").strip():
            errors.append(f"{vid} {var}: 缺少 decision.reason（判定理由）")
            continue
        ev = str(dec.get("evidence") or "").strip()
        row["code"] = code
        row["reason"] = f"{AGENT_TAG} {dec['reason'].strip()}" + (f"（證據：{ev}）" if ev else "")
        row["source"] = "agent"
        row["review"] = False
        row["review_note"] = ""
        applied += 1

    refresh_review_state(coded)
    with open(p["coded"], "w", encoding="utf-8") as f:
        json.dump(coded, f, ensure_ascii=False, indent=2)

    audio_info = evidence.get("audio", {})
    visual_info = evidence.get("visual", {})
    if "docx" in formats:
        export_word(coded, audio_info, p["docx"])
    if "xlsx" in formats:
        export_excel([coded], p["xlsx"])
    if "csv" in formats:
        export_csv([coded], p["csv"])
    report = validate_coding(coded, audio_info, visual_info)
    print_validation_report(report)
    with open(p["validation"], "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    return applied, errors


def rebuild_batch_summary(out_dir):
    """Rebuilds IPA_Batch_Summary.xlsx/.csv from every <ID>_coded.json in out_dir."""
    from exporter import export_excel, export_csv
    coded_list = []
    for path in sorted(glob.glob(os.path.join(out_dir, "*_coded.json"))):
        with open(path, encoding="utf-8") as f:
            coded_list.append(json.load(f))
    if len(coded_list) > 1:
        export_excel(coded_list, os.path.join(out_dir, "IPA_Batch_Summary.xlsx"))
        export_csv(coded_list, os.path.join(out_dir, "IPA_Batch_Summary.csv"))
    return len(coded_list)


def review_status(out_dir):
    """Returns per-video counts of open review items, filled decisions and pending codes."""
    status = []
    for path in sorted(glob.glob(os.path.join(out_dir, "*_review.json"))):
        with open(path, encoding="utf-8") as f:
            review = json.load(f)
        vid = review["video_id"]
        filled = sum(1 for it in review["items"] if (it.get("decision") or {}).get("code") not in (None, ""))
        coded_path = os.path.join(out_dir, f"{vid}_coded.json")
        agent = pending = 0
        if os.path.exists(coded_path):
            with open(coded_path, encoding="utf-8") as f:
                coded = json.load(f)
            agent = len(coded.get("agent_items", []))
            pending = sum(1 for _, r in _rows(coded) if str(r["code"]).strip() == PENDING_CODE)
        status.append({"video_id": vid, "items": len(review["items"]), "filled": filled,
                       "agent_applied": agent, "pending_codes": pending})
    return status


def main():
    ap = argparse.ArgumentParser(description="Apply agent/human review decisions to IPA coding outputs")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s1 = sub.add_parser("status", help="Show review progress per video")
    s1.add_argument("--outdir", required=True)
    s2 = sub.add_parser("apply", help="Validate and apply filled decisions, then re-export")
    s2.add_argument("--outdir", required=True)
    s2.add_argument("--id", nargs="*", help="Video IDs to apply (default: all with a review file)")
    args = ap.parse_args()

    if args.cmd == "status":
        for st in review_status(args.outdir):
            print(f"{st['video_id']}: 覆核項目 {st['items']}，已填 {st['filled']}，"
                  f"已套用 Agent 判定 {st['agent_applied']}，仍為待人工判定 {st['pending_codes']}")
        return

    ids = args.id or [os.path.basename(p)[:-len("_review.json")]
                      for p in sorted(glob.glob(os.path.join(args.outdir, "*_review.json")))]
    all_errors = []
    for vid in ids:
        applied, errors = apply_review(args.outdir, vid)
        print(f"[Review] {vid}: 套用 {applied} 項" + (f"，{len(errors)} 項錯誤" if errors else ""))
        all_errors.extend(errors)
    n = rebuild_batch_summary(args.outdir)
    if n > 1:
        print(f"[Review] 已重建批次總表（{n} 支影片）")
    if all_errors:
        print("\n以下決定未套用，請修正 <ID>_review.json 後重跑：")
        for e in all_errors:
            print("  ✗ " + e)
        sys.exit(1)


if __name__ == "__main__":
    main()
