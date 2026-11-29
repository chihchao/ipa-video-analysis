#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
preflight.py - 執行前環境與編碼表檢查（pipeline.py --check 會呼叫）。

逐項列出 OK／WARN／FAIL 與修正方式；有 FAIL 時結束碼為 1。
"""

import os
import sys
import shutil
import importlib.util

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

REQUIRED_MODULES = {
    "faster_whisper": "faster-whisper",
    "docx": "python-docx",
    "openpyxl": "openpyxl",
    "PIL": "Pillow",
    "numpy": "numpy",
    "imageio_ffmpeg": "imageio-ffmpeg",
}


def _has(mod):
    return importlib.util.find_spec(mod) is not None


def run_checks(schema_path=None):
    """Returns a list of (level, item, message)."""
    results = []
    py = sys.version_info
    results.append(("OK" if py >= (3, 10) else "FAIL", "Python", f"{py.major}.{py.minor}" +
                    ("" if py >= (3, 10) else "（需要 3.10 以上）")))

    for mod, pkg in REQUIRED_MODULES.items():
        results.append(("OK", pkg, "已安裝") if _has(mod) else
                       ("FAIL", pkg, f"未安裝：pip install {pkg}"))

    results.append(("OK", "OpenCC", "已安裝（簡→臺灣正體）") if _has("opencc") else
                   ("WARN", "OpenCC", "未安裝，將用內建小字典：pip install opencc-python-reimplemented"))

    results.append(("OK", "yt-dlp", shutil.which("yt-dlp")) if shutil.which("yt-dlp") else
                   ("FAIL", "yt-dlp", "找不到 yt-dlp：brew install yt-dlp 或 pip install yt-dlp"))

    try:
        from media_extractor import get_ffmpeg_path
        results.append(("OK", "FFmpeg", get_ffmpeg_path()))
    except Exception as e:
        results.append(("FAIL", "FFmpeg", str(e)))

    if sys.platform == "darwin" and shutil.which("swift"):
        results.append(("OK", "人臉偵測", "Apple Vision（swift）"))
    elif _has("cv2"):
        results.append(("OK", "人臉偵測", "OpenCV Haar cascade"))
    else:
        results.append(("WARN", "人臉偵測", "無可用偵測器，臉部相關變項將標為待人工判定；"
                        "macOS 請安裝 Xcode Command Line Tools，其他系統 pip install opencv-python"))

    try:
        from schema_parser import load_schema
        from ipa_coder import KNOWN_VARIABLES
        schema = load_schema(schema_path)
        names = [v["name"] for b in schema for v in b["variables"]]
        unknown = [n for n in names if n not in KNOWN_VARIABLES]
        label = schema_path or "內建預設架構"
        results.append(("OK", "編碼表", f"{label}：{len(schema)} 區塊、{len(names)} 變項"))
        if unknown:
            results.append(("WARN", "編碼表變項", "以下變項沒有自動判定規則，將全部交由覆核："
                            + "、".join(unknown)))
    except Exception as e:
        results.append(("FAIL", "編碼表", str(e)))
    return results


def print_checks(results):
    icons = {"OK": "✅", "WARN": "⚠️ ", "FAIL": "❌"}
    print("=" * 60)
    print("【環境檢查】")
    for level, item, msg in results:
        print(f" {icons[level]} {item}: {msg}")
    fails = sum(1 for r in results if r[0] == "FAIL")
    warns = sum(1 for r in results if r[0] == "WARN")
    print("-" * 60)
    print(f"結果：{fails} 項失敗、{warns} 項警告" + ("，可以執行。" if not fails else "，請先修正失敗項目。"))
    print("=" * 60)
    return fails == 0


if __name__ == "__main__":
    ok = print_checks(run_checks(sys.argv[1] if len(sys.argv) > 1 else None))
    sys.exit(0 if ok else 1)
