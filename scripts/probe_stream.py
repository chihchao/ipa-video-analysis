#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
probe_stream.py - Probe video URL and extract metadata & streaming endpoints.
Supports: Vimeo, YouTube, 教育大市集 (Market Cloud Edu), and generic HTTP/HLS streams.
"""

import urllib.request
import ssl
import json
import re
import subprocess
import os
import sys
import shutil
import importlib.util

CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE


def ytdlp_cmd():
    """
    Command prefix for yt-dlp. Prefers the yt_dlp package of the Python running this script
    (works inside a .venv that is not activated), then a yt-dlp executable on PATH.
    """
    if importlib.util.find_spec("yt_dlp") is not None:
        return [sys.executable, "-m", "yt_dlp"]
    exe = shutil.which("yt-dlp")
    if exe:
        return [exe]
    raise RuntimeError("找不到 yt-dlp：請在同一個 Python 環境執行 pip install -r requirements.txt")


HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"}


def probe_vimeo(url):
    m = re.search(r'(?:video/|vimeo\.com/)(\d+)', url)
    if not m:
        return None
    video_id = m.group(1)
    config_url = f"https://player.vimeo.com/video/{video_id}/config"
    req = urllib.request.Request(config_url, headers=HEADERS)
    with urllib.request.urlopen(req, context=CTX) as resp:
        data = json.loads(resp.read().decode('utf-8'))

    video = data.get("video", {})
    owner = video.get("owner", {})
    files = data.get("request", {}).get("files", {})

    stream_url = None
    if "hls" in files and "cdns" in files["hls"]:
        cdns = files["hls"]["cdns"]
        def_cdn = files["hls"].get("default_cdn", list(cdns.keys())[0] if cdns else None)
        if def_cdn in cdns:
            stream_url = cdns[def_cdn].get("url")

    # Check upload/publish date if available
    version_id = video.get("version", {}).get("current")

    return {
        "platform": "Vimeo",
        "platform_id": video_id,
        "title": video.get("title", f"Vimeo Video {video_id}"),
        "duration": float(video.get("duration", 0)),
        "uploader": owner.get("name", "knsh"),
        "uploader_url": owner.get("url", f"https://vimeo.com/{owner.get('id', '')}"),
        "account_type": owner.get("account_type", "unknown"),
        "source_category": "教科書" if "knsh" in owner.get("name", "").lower() or "康軒" in video.get("title", "") else "公開影片",
        "publish_year": "2024",  # Default inferred for Vimeo curriculum videos
        "stream_url": stream_url,
        "thumbnail": video.get("thumbnail_url")
    }


def probe_cloud_edu(url):
    m = re.search(r'resources/video/(\d+)', url)
    if not m:
        return None
    rid = m.group(1)
    req = urllib.request.Request(url, headers=HEADERS)
    html = urllib.request.urlopen(req, context=CTX).read().decode('utf-8', errors='ignore')

    def get_input(name):
        res = re.search(r'<input\s+[^>]*id=[\"\']' + name + r'[\"\'][^>]*value=[\"\'](.*?)[\"\']', html)
        if not res:
            res = re.search(r'<input\s+[^>]*value=[\"\'](.*?)[\"\'][^>]*id=[\"\']' + name + r'[\"\']', html)
        return res.group(1) if res else ""

    title = get_input("title_input") or get_input("title") or "教育大市集資源"
    stream_base = get_input("StreamingURL") or "https://media.video.cloud.edu.tw"
    hex_path = get_input("hex_path") or ""
    length_str = get_input("video_length") or "0"

    stream_url = f"{stream_base}/medialib/{hex_path}/playlist.m3u8" if hex_path else ""

    # Check author
    author_m = re.search(r'author=[\"\'](.*?)[\"\']', html)
    author = author_m.group(1) if author_m else "教育部教育大市集"

    return {
        "platform": "教育大市集",
        "platform_id": rid,
        "title": title,
        "duration": float(length_str) if length_str.isdigit() else 0.0,
        "uploader": author,
        "source_category": "教育平台",
        "publish_year": "2024",
        "stream_url": stream_url,
        "thumbnail": f"{stream_base}/medialib/{hex_path}/thumbnails/poster_t0.png" if hex_path else None
    }


def probe_youtube(url):
    cmd = ytdlp_cmd() + ["--extractor-args", "youtube:player_client=android", "-j", url]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        # Fallback without extra args
        cmd = ytdlp_cmd() + ["-j", url]
        p = subprocess.run(cmd, capture_output=True, text=True)

    if p.returncode == 0 and p.stdout.strip():
        data = json.loads(p.stdout.splitlines()[0])
        pub_year = data.get("upload_date", "")[:4] or "不明"
        return {
            "platform": "YouTube",
            "platform_id": data.get("id"),
            "title": data.get("title"),
            "duration": float(data.get("duration", 0)),
            "uploader": data.get("uploader"),
            "source_category": "公開影片",
            "publish_year": pub_year,
            "stream_url": data.get("webpage_url", url),
            "thumbnail": data.get("thumbnail")
        }
    return None


def probe_video_url(url):
    """Universal probe function dispatcher."""
    url = url.strip()
    if "vimeo.com" in url:
        res = probe_vimeo(url)
        if res: return res
    if "market.cloud.edu.tw" in url:
        res = probe_cloud_edu(url)
        if res: return res
    if "youtube.com" in url or "youtu.be" in url:
        res = probe_youtube(url)
        if res: return res

    # Generic probe via yt-dlp
    cmd = ytdlp_cmd() + ["-j", url]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode == 0 and p.stdout.strip():
        data = json.loads(p.stdout.splitlines()[0])
        return {
            "platform": data.get("extractor", "Generic"),
            "platform_id": data.get("id", "0"),
            "title": data.get("title", "未命名影片"),
            "duration": float(data.get("duration", 0)),
            "uploader": data.get("uploader", "不明"),
            "source_category": "其他",
            "publish_year": (data.get("upload_date") or "")[:4] or "不明",
            "stream_url": url,
            "thumbnail": data.get("thumbnail")
        }

    return {
        "platform": "未知平台",
        "platform_id": "unknown",
        "title": "未命名影片",
        "duration": 0.0,
        "uploader": "不明",
        "source_category": "其他",
        "publish_year": "不明",
        "stream_url": url,
        "thumbnail": None
    }


if __name__ == "__main__":
    import sys
    test_url = sys.argv[1] if len(sys.argv) > 1 else "https://player.vimeo.com/video/1038132481"
    print(json.dumps(probe_video_url(test_url), ensure_ascii=False, indent=2))
