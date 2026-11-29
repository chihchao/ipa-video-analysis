#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
pipeline.py - Master execution entrypoint for automated multimodal IPA video coding.

Usage examples:
  # Single video from URL:
  python pipeline.py --input "https://player.vimeo.com/video/1038132481" --id "V038" --format docx,xlsx,csv --validate

  # Batch videos from CSV:
  python pipeline.py --input-csv "videos.csv" --schema "教學代理人(IPA)特徵維度與編碼架構1.docx" --format all --validate
"""

import os
import sys
import argparse
import csv
import json
import traceback

# Ensure scripts dir is in sys.path
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from probe_stream import probe_video_url
from media_extractor import extract_media
from transcriber import transcribe_audio
from vision_analyzer import analyze_visual_features
from schema_parser import load_schema
from ipa_coder import code_video
from exporter import export_word, export_excel, export_csv
from validator import validate_coding, print_validation_report


def process_single_video(url, assigned_id, schema, out_dir, formats, do_validate=True, scratch_dir=None,
                         title_hint=None, whisper_model="small"):
    print(f"\n{'='*70}")
    print(f"▶ [IPA Pipeline] 開始處理影片: {url} (ID: {assigned_id})")
    print(f"{'='*70}")

    if not scratch_dir:
        scratch_dir = os.path.join(out_dir, "scratch", assigned_id)
    os.makedirs(scratch_dir, exist_ok=True)
    os.makedirs(out_dir, exist_ok=True)

    # Step 1: Probe Stream Metadata
    print("\n[Step 1/5] 探測網路串流與元數據...")
    video_info = probe_video_url(url)
    if title_hint and not str(video_info.get("title") or "").strip():
        video_info["title"] = title_hint
    print(f"  • 標題: {video_info.get('title')}")
    print(f"  • 平台: {video_info.get('platform')}")
    print(f"  • 時長: {float(video_info.get('duration') or 0):.1f} 秒")
    print(f"  • 來源: {video_info.get('source_category')} ({video_info.get('uploader')})")

    # Step 2: Download Media & Extract Audio/Frames
    print("\n[Step 2/5] 下載媒體並抽樣視訊／音訊軌道...")
    media_res = extract_media(video_info, scratch_dir, num_frames=16)

    # Step 3: Speech-to-Text & Transcribe
    print("\n[Step 3/5] 進行神經網路語音轉錄與時間軸對齊...")
    audio_info = transcribe_audio(media_res["wav_path"], model_size=whisper_model)
    print(f"  • 轉錄句數: {len(audio_info.get('segments', []))} 句")
    print(f"  • 教學提問: {'有' if audio_info['cues']['has_question'] else '無'}")
    print(f"  • 注意引導: {'有' if audio_info['cues']['has_attention_guidance'] else '無'}")

    # Step 4: Vision Feature Analysis
    print("\n[Step 4/5] 進行關鍵影格視覺與人臉特徵檢驗...")
    visual_info = analyze_visual_features(media_res["frames_dir"])
    print(f"  • 抽樣影格數: {visual_info.get('total_frames')}")
    print(f"  • 人臉偵測器: {visual_info.get('face_detection_method')}")
    print(f"  • 人臉可見比例: {visual_info.get('face_ratio', 0)*100:.1f}%")
    print(f"  • 教學者形式: {visual_info.get('presenter_form')}")
    print(f"  • 身體呈現: {visual_info.get('body_presentation')}")

    # Step 5: IPA Dimension Coding
    print("\n[Step 5/5] 執行 IPA 特徵維度推論編碼...")
    coded_data = code_video(assigned_id, video_info, audio_info, visual_info, schema)

    # Export Reports
    out_files = {}
    fmt_set = set([f.lower().strip() for f in formats])
    if "all" in fmt_set:
        fmt_set = {"docx", "xlsx", "csv"}

    if "docx" in fmt_set:
        docx_path = os.path.join(out_dir, f"{assigned_id}.docx")
        export_word(coded_data, audio_info, docx_path)
        out_files["docx"] = docx_path

    if "xlsx" in fmt_set:
        xlsx_path = os.path.join(out_dir, f"{assigned_id}.xlsx")
        export_excel([coded_data], xlsx_path)
        out_files["xlsx"] = xlsx_path

    if "csv" in fmt_set:
        csv_path = os.path.join(out_dir, f"{assigned_id}.csv")
        export_csv([coded_data], csv_path)
        out_files["csv"] = csv_path

    # Step 6: Post-coding Verification (抽驗)
    val_report = None
    if do_validate:
        print("\n[Step 6/6] 執行自動化一致性抽驗核對 (Validation Check)...")
        val_report = validate_coding(coded_data, audio_info, visual_info)
        print_validation_report(val_report)
        val_path = os.path.join(out_dir, f"{assigned_id}_validation.json")
        with open(val_path, "w", encoding="utf-8") as f:
            json.dump(val_report, f, ensure_ascii=False, indent=2)
        out_files["validation"] = val_path

    return {
        "coded_data": coded_data,
        "audio_info": audio_info,
        "visual_info": visual_info,
        "out_files": out_files,
        "validation_report": val_report
    }


def main():
    parser = argparse.ArgumentParser(description="IPA Video Multimodal Coding Pipeline")
    parser.add_argument("--input", "-i", help="Single video URL (YouTube, Vimeo, Cloud Edu, etc.)")
    parser.add_argument("--input-csv", help="Path to input CSV file containing video URLs and IDs")
    parser.add_argument("--id", default="V001", help="Assigned Video ID (e.g. V038)")
    parser.add_argument("--schema", "-s", help="Path to coding schema (.docx, .md)")
    parser.add_argument("--outdir", "-o", default="IPA特徵架構分析報告", help="Output directory")
    parser.add_argument("--format", "-f", default="docx,xlsx,csv", help="Output formats: docx, xlsx, csv, all")
    parser.add_argument("--whisper-model", default="small",
                        help="faster-whisper model: tiny, base, small (default), medium, large-v3 "
                             "(larger = more accurate transcript, slower)")
    parser.add_argument("--validate", action=argparse.BooleanOptionalAction, default=True,
                        help="Run the post-coding consistency check (default on; use --no-validate to skip)")

    args = parser.parse_args()

    schema = load_schema(args.schema)
    formats = [f.strip() for f in args.format.split(",")]

    all_coded_results = []

    if args.input_csv:
        if not os.path.exists(args.input_csv):
            print(f"Error: CSV file '{args.input_csv}' not found.")
            sys.exit(1)

        with open(args.input_csv, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        print(f"Found {len(rows)} videos in CSV.")
        failures = []
        for idx, row in enumerate(rows):
            url = (row.get("url") or row.get("URL") or row.get("網址") or "").strip()
            vid = (row.get("id") or row.get("ID") or row.get("編號") or "").strip() or f"V{idx+1:03d}"
            title_hint = (row.get("title") or row.get("Title") or row.get("標題") or "").strip()
            if not url:
                print(f"[Batch] 第 {idx+1} 列沒有網址，略過。")
                continue
            try:
                res = process_single_video(url, vid, schema, args.outdir, formats,
                                           do_validate=args.validate, title_hint=title_hint,
                                           whisper_model=args.whisper_model)
                all_coded_results.append(res["coded_data"])
            except Exception as e:
                traceback.print_exc()
                print(f"[Batch] ✗ {vid} 處理失敗，繼續下一支：{e}")
                failures.append((vid, url, str(e)))

        # Also output aggregated batch xlsx & csv
        if len(all_coded_results) > 1:
            batch_xlsx = os.path.join(args.outdir, "IPA_Batch_Summary.xlsx")
            export_excel(all_coded_results, batch_xlsx)
            batch_csv = os.path.join(args.outdir, "IPA_Batch_Summary.csv")
            export_csv(all_coded_results, batch_csv)
            print(f"\n[Batch] Aggregated summary saved: {batch_xlsx}, {batch_csv}")

        print(f"\n[Batch] 完成 {len(all_coded_results)} 支，失敗 {len(failures)} 支。")
        for vid, url, err in failures:
            print(f"  ✗ {vid}  {url}  ({err})")
        if failures:
            sys.exit(2)

    elif args.input:
        process_single_video(args.input, args.id, schema, args.outdir, formats, do_validate=args.validate,
                             whisper_model=args.whisper_model)
    else:
        print("Please provide either --input <URL> or --input-csv <path.csv>")
        sys.exit(1)


if __name__ == "__main__":
    main()
