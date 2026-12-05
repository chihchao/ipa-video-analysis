#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
media_extractor.py - Download media streams and extract 16kHz WAV, keyframe images and a contact sheet.

結果會快取在 output_dir：已下載且含視訊軌道的影片、已抽好的音訊與影格會直接沿用（force=True 可重做）。
"""

import os
import re
import json
import shutil
import subprocess


def get_ffmpeg_path():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        path = shutil.which("ffmpeg")
        if path:
            return path
        raise RuntimeError("找不到 FFmpeg：請 pip install imageio-ffmpeg 或安裝系統 ffmpeg。")


def has_video_stream(ffmpeg, path):
    """Returns True if the media file contains a video stream (ffmpeg -i prints stream info to stderr)."""
    if not os.path.exists(path):
        return False
    p = subprocess.run([ffmpeg, "-hide_banner", "-i", path], capture_output=True, text=True)
    return re.search(r"Stream #\S+.*: Video:", p.stderr) is not None


def make_contact_sheet(frames, times, out_path, cols=4, thumb_w=400):
    """Tiles sampled frames into one labelled image so an agent or human can review them at a glance."""
    from PIL import Image, ImageDraw
    if not frames:
        return None
    with Image.open(frames[0]) as first:
        thumb_h = int(thumb_w * first.height / max(1, first.width))
    rows = (len(frames) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * thumb_w, rows * thumb_h), "white")
    draw = ImageDraw.Draw(sheet)
    for i, (f, t) in enumerate(zip(frames, times)):
        with Image.open(f) as src:
            im = src.convert("RGB").resize((thumb_w, thumb_h))
        x, y = (i % cols) * thumb_w, (i // cols) * thumb_h
        sheet.paste(im, (x, y))
        label = f"#{i+1:02d} ~{int(t)//60:02d}:{int(t)%60:02d}"
        draw.rectangle([x, y, x + 118, y + 22], fill="black")
        draw.text((x + 5, y + 5), label, fill="white")
    sheet.save(out_path, quality=85)
    return out_path


def extract_media(video_info, output_dir, num_frames=16, frame_interval=None, force=False):
    """
    Downloads media and produces (cached unless force=True):
    - {output_dir}/raw_video.mp4
    - {output_dir}/audio_16k.wav
    - {output_dir}/frames/frame_001.jpg, ...  (+ frames.json with approximate timestamps)
    - {output_dir}/contact_sheet.jpg
    """
    os.makedirs(output_dir, exist_ok=True)
    frames_dir = os.path.join(output_dir, "frames")
    ffmpeg = get_ffmpeg_path()
    raw_video_path = os.path.join(output_dir, "raw_video.mp4")
    wav_path = os.path.join(output_dir, "audio_16k.wav")
    frames_meta_path = os.path.join(output_dir, "frames.json")
    sheet_path = os.path.join(output_dir, "contact_sheet.jpg")

    if force:
        for p in (raw_video_path, wav_path, frames_meta_path, sheet_path):
            if os.path.exists(p):
                os.remove(p)
        shutil.rmtree(frames_dir, ignore_errors=True)
    os.makedirs(frames_dir, exist_ok=True)

    stream_url = video_info.get("stream_url") or video_info.get("url")

    # 0. Download (cached)
    if has_video_stream(ffmpeg, raw_video_path):
        print(f"[MediaExtractor] 沿用已下載的影片：{raw_video_path}")
    else:
        extra_args = []
        if "youtube.com" in stream_url or "youtu.be" in stream_url:
            extra_args = ["--extractor-args", "youtube:player_client=android"]
        # HLS/DASH sources (e.g. Vimeo) often split video and audio, so prefer separate
        # streams merged by ffmpeg; never fall back to audio-only, which leaves no frames.
        print(f"[MediaExtractor] Downloading media from {stream_url[:120]} ...")
        if os.path.exists(raw_video_path):
            os.remove(raw_video_path)
        from probe_stream import ytdlp_cmd
        cmd = ytdlp_cmd() + extra_args + [
            "-f", "bv*[height<=720]+ba/b[height<=720]/bv*+ba/b",
            "--merge-output-format", "mp4",
            "--ffmpeg-location", ffmpeg,
            "--no-playlist",
            stream_url,
            "-o", raw_video_path
        ]
        p = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        if p.returncode != 0:
            raise RuntimeError(f"yt-dlp 下載失敗：{p.stderr.strip()[-500:]}")
        if not has_video_stream(ffmpeg, raw_video_path):
            raise RuntimeError("下載的檔案只有音訊、沒有視訊軌道，無法抽樣影格。")

    # 1. Audio (cached)
    if not os.path.exists(wav_path):
        print(f"[MediaExtractor] Converting audio to 16kHz WAV ...")
        subprocess.run([ffmpeg, "-y", "-i", raw_video_path, "-vn", "-ar", "16000", "-ac", "1", "-f", "wav", wav_path],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # 2. Keyframes (cached)
    duration = float(video_info.get("duration") or 0)
    if frame_interval:
        interval = frame_interval
    elif duration > 0:
        interval = max(2, int(duration / max(1, num_frames)))
    else:
        interval = 15

    frames = sorted(os.path.join(frames_dir, f) for f in os.listdir(frames_dir) if f.endswith(".jpg"))
    if not frames or not os.path.exists(frames_meta_path):
        for f in frames:
            os.remove(f)
        print(f"[MediaExtractor] Sampling keyframes every {interval}s (duration: {duration:.1f}s) ...")
        subprocess.run([ffmpeg, "-y", "-i", raw_video_path, "-vf", f"fps=1/{interval}", "-q:v", "2",
                        os.path.join(frames_dir, "frame_%03d.jpg")],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        frames = sorted(os.path.join(frames_dir, f) for f in os.listdir(frames_dir) if f.endswith(".jpg"))
        # ffmpeg's fps filter emits roughly one frame per interval starting near 0s.
        meta = [{"file": os.path.basename(f), "approx_time_sec": round(i * interval, 1)} for i, f in enumerate(frames)]
        with open(frames_meta_path, "w", encoding="utf-8") as fh:
            json.dump({"interval_sec": interval, "frames": meta}, fh, ensure_ascii=False, indent=2)
    with open(frames_meta_path, encoding="utf-8") as fh:
        frames_meta = json.load(fh)["frames"]

    # 3. Contact sheet for review
    times = [m["approx_time_sec"] for m in frames_meta]
    if frames and not os.path.exists(sheet_path):
        make_contact_sheet(frames, times, sheet_path)

    print(f"[MediaExtractor] {len(frames)} frames in {frames_dir}")
    return {
        "wav_path": wav_path,
        "video_path": raw_video_path,
        "frames_dir": frames_dir,
        "frames_count": len(frames),
        "frames": frames,
        "frames_meta": frames_meta,
        "contact_sheet": sheet_path if frames else None
    }


if __name__ == "__main__":
    import sys
    from probe_stream import probe_video_url
    if len(sys.argv) < 3:
        print("Usage: python media_extractor.py <video_url> <output_dir>")
        sys.exit(1)
    out = extract_media(probe_video_url(sys.argv[1]), sys.argv[2], num_frames=8)
    print(json.dumps({k: v for k, v in out.items() if k != "frames"}, ensure_ascii=False, indent=2))
