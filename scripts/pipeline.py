#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
pipeline.py - Master execution entrypoint for automated multimodal IPA video coding.

Usage examples:
  # 0. Check environment and coding schema first:
  python pipeline.py --check --schema "編碼架構.docx"

  # 1. Single video from URL:
  python pipeline.py --input "https://player.vimeo.com/video/1038132481" --id V038 --schema "編碼架構.docx"

  # 1'. Batch videos from CSV (resume skips videos already coded in --outdir):
  python pipeline.py --input-csv videos.csv --schema "編碼架構.docx" --format all --resume

  # 2. Agent／人工覆核後套用：python review.py apply --outdir <outdir>

Outputs per video in --outdir:
  <ID>.docx / .xlsx / .csv      報告
  <ID>_coded.json               結構化編碼結果（review.py 會更新）
  <ID>_evidence.json            證據：詮釋資料、完整逐字稿與命中句、每格人臉數／膚色比例、影格時間
  <ID>_review.json              覆核工作表：需判定的變項、允許值、待填 decision
  <ID>_validation.json          一致性抽驗結果
  scratch/<ID>/contact_sheet.jpg  影格總覽（快取的影片、音訊、影格、逐字稿也在此）
"""

import os
import sys
import argparse
import csv
import json
import shutil
import traceback

# Ensure scripts dir is in sys.path
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from schema_parser import load_schema, load_aliases


def _dump(obj, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def load_or_transcribe(wav_path, cache_path, whisper_model, force=False):
    """Transcribes audio, reusing a cached transcript for the same Whisper model."""
    from transcriber import transcribe_audio, analyze_pedagogical_cues
    if not force and os.path.exists(cache_path):
        with open(cache_path, encoding="utf-8") as f:
            cached = json.load(f)
        if cached.get("model") == whisper_model:
            print(f"[Transcriber] 沿用快取逐字稿：{cache_path}")
            audio_info = cached["audio_info"]
            # 關鍵詞規則可能已更新：依快取的逐字稿重新計算線索
            audio_info["cues"] = analyze_pedagogical_cues(audio_info.get("segments", []),
                                                          audio_info.get("full_text", ""))
            return audio_info
    audio_info = transcribe_audio(wav_path, model_size=whisper_model)
    _dump({"model": whisper_model, "audio_info": audio_info}, cache_path)
    return audio_info


def process_single_video(url, assigned_id, schema, out_dir, formats, do_validate=True, scratch_dir=None,
                         title_hint=None, whisper_model="small", force=False):
    from probe_stream import probe_video_url
    from media_extractor import extract_media
    from vision_analyzer import analyze_visual_features
    from ipa_coder import code_video
    from exporter import export_word, export_excel, export_csv
    from validator import validate_coding, print_validation_report
    from review import build_review, refresh_review_state

    print(f"\n{'='*70}")
    print(f"▶ [IPA Pipeline] 開始處理影片: {url} (ID: {assigned_id})")
    print(f"{'='*70}")

    if not scratch_dir:
        scratch_dir = os.path.join(out_dir, "scratch", assigned_id)
    if force:
        shutil.rmtree(scratch_dir, ignore_errors=True)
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

    # Step 2: Download Media & Extract Audio/Frames (cached)
    print("\n[Step 2/5] 下載媒體並抽樣視訊／音訊軌道...")
    media_res = extract_media(video_info, scratch_dir, num_frames=16, force=force)

    # Step 3: Speech-to-Text (cached per model)
    print("\n[Step 3/5] 進行神經網路語音轉錄與時間軸對齊...")
    audio_info = load_or_transcribe(media_res["wav_path"], os.path.join(scratch_dir, "transcript.json"),
                                    whisper_model, force=force)
    print(f"  • 轉錄句數: {len(audio_info.get('segments', []))} 句")
    print(f"  • 教學提問: {'有' if audio_info['cues']['has_question'] else '無'}")
    print(f"  • 注意引導: {'有' if audio_info['cues']['has_attention_guidance'] else '無'}")

    # Step 4: Vision Feature Analysis
    print("\n[Step 4/5] 進行關鍵影格視覺與人臉特徵檢驗...")
    visual_info = analyze_visual_features(media_res["frames_dir"])
    print(f"  • 抽樣影格數: {visual_info.get('total_frames')}")
    print(f"  • 人臉偵測器: {visual_info.get('face_detection_method')}")
    print(f"  • 人臉可見比例: {visual_info.get('face_ratio', 0)*100:.1f}%")

    # Step 5: Rule-based coding
    print("\n[Step 5/5] 執行 IPA 特徵維度規則式編碼...")
    coded_data = code_video(assigned_id, video_info, audio_info, visual_info, schema)
    refresh_review_state(coded_data)

    # Evidence, structured coding and review worksheet
    paths = {k: os.path.join(out_dir, f"{assigned_id}{s}") for k, s in {
        "coded": "_coded.json", "evidence": "_evidence.json", "review": "_review.json",
        "validation": "_validation.json", "docx": ".docx", "xlsx": ".xlsx", "csv": ".csv"}.items()}
    evidence = {
        "video_id": assigned_id,
        "url": url,
        "whisper_model": whisper_model,
        "video": {k: v for k, v in video_info.items() if k != "stream_url"},
        "audio": audio_info,
        "visual": visual_info,
        "frames": media_res["frames_meta"],
        "frames_dir": media_res["frames_dir"],
        "contact_sheet": media_res["contact_sheet"],
    }
    _dump(evidence, paths["evidence"])
    _dump(coded_data, paths["coded"])
    build_review(coded_data, paths["evidence"], media_res["contact_sheet"], paths["review"])

    out_files = {"coded": paths["coded"], "evidence": paths["evidence"], "review": paths["review"]}
    fmt_set = {f.lower().strip() for f in formats}
    if "all" in fmt_set:
        fmt_set = {"docx", "xlsx", "csv"}
    if "docx" in fmt_set:
        out_files["docx"] = export_word(coded_data, audio_info, paths["docx"])
    if "xlsx" in fmt_set:
        out_files["xlsx"] = export_excel([coded_data], paths["xlsx"])
    if "csv" in fmt_set:
        out_files["csv"] = export_csv([coded_data], paths["csv"])

    # Step 6: Post-coding consistency check (抽驗)
    val_report = None
    if do_validate:
        print("\n[Step 6/6] 執行自動化一致性抽驗核對 (Validation Check)...")
        val_report = validate_coding(coded_data, audio_info, visual_info)
        print_validation_report(val_report)
        _dump(val_report, paths["validation"])
        out_files["validation"] = paths["validation"]

    print(f"\n[Next] 覆核工作表：{paths['review']}（{len(coded_data['review_items'])} 項）")
    print(f"       影格總覽：{media_res['contact_sheet']}")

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
    parser.add_argument("--schema", "-s", help="Path to coding schema (.docx, .md); default: built-in schema")
    parser.add_argument("--outdir", "-o", default="IPA特徵架構分析報告", help="Output directory")
    parser.add_argument("--aliases", help="JSON file mapping codebook variable names to built-in rules, "
                                          'e.g. {"教學提問": "提問"}')
    parser.add_argument("--format", "-f", default="docx,xlsx,csv", help="Output formats: docx, xlsx, csv, all")
    parser.add_argument("--whisper-model", default="small",
                        help="faster-whisper model: tiny, base, small (default), medium, large-v3 "
                             "(larger = more accurate transcript, slower)")
    parser.add_argument("--validate", action=argparse.BooleanOptionalAction, default=True,
                        help="Run the post-coding consistency check (default on; use --no-validate to skip)")
    parser.add_argument("--check", action="store_true",
                        help="Only check the environment and coding schema, then exit")
    parser.add_argument("--resume", action="store_true",
                        help="Batch: skip videos that already have <ID>_coded.json in --outdir")
    parser.add_argument("--force", action="store_true",
                        help="Ignore cached download, frames and transcript and redo everything")

    args = parser.parse_args()

    if args.check:
        from preflight import run_checks, print_checks
        sys.exit(0 if print_checks(run_checks(args.schema, args.aliases, args.whisper_model)) else 1)

    from preflight import missing_modules, install_command
    missing = missing_modules()
    if missing:
        print("Error: 缺少套件：" + "、".join(missing))
        print("請先安裝（或執行 --check 查看完整檢查）：")
        print("  " + install_command())
        sys.exit(1)

    try:
        schema = load_schema(args.schema, load_aliases(args.aliases))
    except (FileNotFoundError, ValueError) as e:
        print(f"Error: {e}")
        sys.exit(1)
    formats = [f.strip() for f in args.format.split(",")]

    if args.input_csv:
        if not os.path.exists(args.input_csv):
            print(f"Error: CSV file '{args.input_csv}' not found.")
            sys.exit(1)

        with open(args.input_csv, "r", encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))

        print(f"Found {len(rows)} videos in CSV.")
        failures, done, skipped = [], 0, 0
        for idx, row in enumerate(rows):
            url = (row.get("url") or row.get("URL") or row.get("網址") or "").strip()
            vid = (row.get("id") or row.get("ID") or row.get("編號") or "").strip() or f"V{idx+1:03d}"
            title_hint = (row.get("title") or row.get("Title") or row.get("標題") or "").strip()
            if not url:
                print(f"[Batch] 第 {idx+1} 列沒有網址，略過。")
                continue
            if args.resume and os.path.exists(os.path.join(args.outdir, f"{vid}_coded.json")):
                print(f"[Batch] {vid} 已有編碼結果，略過（--resume）。")
                skipped += 1
                continue
            try:
                process_single_video(url, vid, schema, args.outdir, formats,
                                     do_validate=args.validate, title_hint=title_hint,
                                     whisper_model=args.whisper_model, force=args.force)
                done += 1
            except Exception as e:
                traceback.print_exc()
                print(f"[Batch] ✗ {vid} 處理失敗，繼續下一支：{e}")
                failures.append((vid, url, str(e)))

        from review import rebuild_batch_summary
        n = rebuild_batch_summary(args.outdir)
        if n > 1:
            print(f"\n[Batch] 批次總表：{os.path.join(args.outdir, 'IPA_Batch_Summary.xlsx')}（{n} 支影片）")

        print(f"\n[Batch] 完成 {done} 支，略過 {skipped} 支，失敗 {len(failures)} 支。")
        for vid, url, err in failures:
            print(f"  ✗ {vid}  {url}  ({err})")
        if failures:
            sys.exit(2)

    elif args.input:
        process_single_video(args.input, args.id, schema, args.outdir, formats, do_validate=args.validate,
                             whisper_model=args.whisper_model, force=args.force)
    else:
        print("Please provide either --input <URL> or --input-csv <path.csv>, or --check")
        sys.exit(1)


if __name__ == "__main__":
    main()
