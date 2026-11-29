#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
media_extractor.py - Download media streams and extract 16kHz WAV and keyframe images.
"""

import os
import subprocess
import json
import re

def get_ffmpeg_path():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        # Fallback to system ffmpeg
        p = subprocess.run(["which", "ffmpeg"], capture_output=True, text=True)
        if p.returncode == 0:
            return p.stdout.strip()
        raise RuntimeError("FFmpeg executable not found! Please install imageio-ffmpeg or ffmpeg.")


def has_video_stream(ffmpeg, path):
    """Returns True if the media file contains a video stream (ffmpeg -i prints stream info to stderr)."""
    p = subprocess.run([ffmpeg, "-hide_banner", "-i", path], capture_output=True, text=True)
    return re.search(r"Stream #\S+.*: Video:", p.stderr) is not None


def extract_media(video_info, output_dir, num_frames=16, frame_interval=None):
    """
    Downloads media and produces:
    - {output_dir}/audio_16k.wav
    - {output_dir}/video.mp4
    - {output_dir}/frames/frame_001.jpg, ...
    """
    os.makedirs(output_dir, exist_ok=True)
    frames_dir = os.path.join(output_dir, "frames")
    os.makedirs(frames_dir, exist_ok=True)

    ffmpeg = get_ffmpeg_path()
    raw_video_path = os.path.join(output_dir, "raw_video.mp4")
    wav_path = os.path.join(output_dir, "audio_16k.wav")

    stream_url = video_info.get("stream_url") or video_info.get("url")

    # Extra arguments for platforms
    extra_args = []
    if "youtube.com" in stream_url or "youtu.be" in stream_url:
        extra_args = ["--extractor-args", "youtube:player_client=android"]

    # Download video + audio using yt-dlp (<=720p to speed up keyframe sampling).
    # HLS/DASH sources (e.g. Vimeo) often split video and audio, so prefer separate
    # streams merged by ffmpeg; never fall back to audio-only, which leaves no frames.
    print(f"[MediaExtractor] Downloading media from {stream_url} ...")
    if os.path.exists(raw_video_path):
        os.remove(raw_video_path)
    cmd = ["yt-dlp"] + extra_args + [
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

    # 1. Extract audio to 16kHz mono WAV
    print(f"[MediaExtractor] Converting audio to 16kHz WAV: {wav_path} ...")
    cmd_audio = [
        ffmpeg, "-y", "-i", raw_video_path,
        "-vn", "-ar", "16000", "-ac", "1", "-f", "wav", wav_path
    ]
    subprocess.run(cmd_audio, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # 2. Extract keyframes
    duration = video_info.get("duration", 0)
    print(f"[MediaExtractor] Sampling keyframes (duration: {duration:.1f}s) ...")

    # Determine frame interval
    if frame_interval:
        vf_filter = f"fps=1/{frame_interval}"
    else:
        if duration > 0:
            interval = max(2, int(duration / max(1, num_frames)))
            vf_filter = f"fps=1/{interval}"
        else:
            vf_filter = "fps=1/15"

    frame_pattern = os.path.join(frames_dir, "frame_%03d.jpg")
    cmd_frames = [
        ffmpeg, "-y", "-i", raw_video_path,
        "-vf", vf_filter,
        "-q:v", "2",
        frame_pattern
    ]
    subprocess.run(cmd_frames, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    frames = sorted([os.path.join(frames_dir, f) for f in os.listdir(frames_dir) if f.endswith(".jpg")])
    print(f"[MediaExtractor] Extracted {len(frames)} frames into {frames_dir}")

    return {
        "wav_path": wav_path,
        "video_path": raw_video_path,
        "frames_dir": frames_dir,
        "frames_count": len(frames),
        "frames": frames
    }


if __name__ == "__main__":
    import sys
    from probe_stream import probe_video_url
    url = sys.argv[1] if len(sys.argv) > 1 else "https://player.vimeo.com/video/1038132481"
    info = probe_video_url(url)
    out = extract_media(info, os.path.join(os.getcwd(), "ipa_test"), num_frames=8)
    print("Extraction completed:", out)
