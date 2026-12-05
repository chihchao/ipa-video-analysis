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
REQUIREMENTS = os.path.join(os.path.dirname(SCRIPT_DIR), "requirements.txt")

# faster-whisper 模型約略大小（第一次轉錄時自動從 Hugging Face 下載）
WHISPER_SIZES = {"tiny": "75 MB", "base": "145 MB", "small": "480 MB", "medium": "1.5 GB",
                 "large-v2": "3 GB", "large-v3": "3 GB"}

REQUIRED_MODULES = {
    "faster_whisper": "faster-whisper",
    "docx": "python-docx",
    "openpyxl": "openpyxl",
    "PIL": "Pillow",
    "numpy": "numpy",
    "imageio_ffmpeg": "imageio-ffmpeg",
}


def install_command():
    """The pip command that installs requirements.txt into the Python running this script."""
    return f'"{sys.executable}" -m pip install -r "{REQUIREMENTS}"'


def missing_modules():
    """
    Required packages the current Python cannot use. yt-dlp counts as present when either the
    yt_dlp package is importable or a yt-dlp executable is on PATH (e.g. installed with brew).
    """
    missing = [pkg for mod, pkg in REQUIRED_MODULES.items() if importlib.util.find_spec(mod) is None]
    if importlib.util.find_spec("yt_dlp") is None and not shutil.which("yt-dlp"):
        missing.append("yt-dlp")
    return missing


def whisper_model_cached(model):
    """True when the faster-whisper model is already in the Hugging Face cache."""
    hub = os.environ.get("HF_HUB_CACHE") or os.path.join(
        os.environ.get("HF_HOME") or os.path.join(os.path.expanduser("~"), ".cache", "huggingface"), "hub")
    return os.path.isdir(os.path.join(hub, f"models--Systran--faster-whisper-{model}"))


def _has(mod):
    return importlib.util.find_spec(mod) is not None


def _similar(name, known):
    """Built-in rule names that look like a renamed version of name."""
    import difflib
    core = name.replace("／", "").replace("/", "")
    hits = [k for k in known if k.replace("／", "") in core or core in k.replace("／", "")]
    hits += [k for k in difflib.get_close_matches(name, list(known), n=2, cutoff=0.6) if k not in hits]
    return hits[:2]


def run_checks(schema_path=None, aliases_path=None, whisper_model="small"):
    """Returns a list of (level, item, message)."""
    results = []
    py = sys.version_info
    results.append(("OK" if py >= (3, 10) else "FAIL", "Python", f"{py.major}.{py.minor}（{sys.executable}）" +
                    ("" if py >= (3, 10) else "；需要 3.10 以上")))

    missing = missing_modules()
    for pkg in list(REQUIRED_MODULES.values()) + ["yt-dlp"]:
        if pkg in missing:
            results.append(("FAIL", pkg, "未安裝"))
        elif pkg != "yt-dlp":
            results.append(("OK", pkg, "已安裝"))
    if missing:
        results.append(("FAIL", "安裝指令", "缺少套件，可一次安裝：" + install_command()))

    results.append(("OK", "OpenCC", "已安裝（簡→臺灣正體）") if _has("opencc") else
                   ("WARN", "OpenCC", "未安裝，將用內建小字典：pip install opencc-python-reimplemented"))

    if "yt-dlp" not in missing:
        from probe_stream import ytdlp_cmd
        results.append(("OK", "yt-dlp", " ".join(ytdlp_cmd())))

    if "faster-whisper" not in missing:
        if whisper_model_cached(whisper_model):
            results.append(("OK", "Whisper 模型", f"{whisper_model} 已下載"))
        else:
            results.append(("WARN", "Whisper 模型", f"{whisper_model} 尚未下載；第一次轉錄時會自動下載"
                            f"（約 {WHISPER_SIZES.get(whisper_model, '數百 MB 以上')}），需要網路"))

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
        from schema_parser import load_schema, load_aliases, check_code
        from ipa_coder import KNOWN_VARIABLES, FREE_TEXT_RULES
        schema = load_schema(schema_path, load_aliases(aliases_path))
        variables = [v for b in schema for v in b["variables"]]
        label = schema_path or "內建預設架構"
        results.append(("OK", "編碼表", f"{label}：{len(schema)} 區塊、{len(variables)} 變項"))
        mapped = [f"{v['name']} → {v['rule']}" for v in variables if v["rule"] and v["rule"] != v["name"]]
        if mapped:
            results.append(("OK", "變項對照", "沿用內建規則：" + "、".join(mapped)))
        used = {v["rule"] for v in variables if v["rule"]}
        unknown = [v["name"] for v in variables if not v["rule"]]
        if unknown:
            hints = []
            for n in unknown:
                sim = [k for k in _similar(n, KNOWN_VARIABLES - used)]
                hints.append(f"{n}（可能是：{'／'.join(sim)}）" if sim else n)
            results.append(("WARN", "編碼表變項", "以下變項沒有自動判定規則，編碼為「待人工判定」交由覆核："
                            + "、".join(hints) + "。若是既有變項改名，用 --aliases 對照檔或在備註欄寫「規則：<內建變項名稱>」"))
        # 規則常用值不在新選項內 → 這些變項多半會變成待人工判定
        typical = {"人類外觀程度": ["低", "中", "高"], "臉部可見": ["0", "1"], "表情": ["無", "明顯"],
                   "語音類型": ["真人", "無語音"], "語調": ["中性", "表達性"], "情緒表現": ["無", "弱", "明顯"],
                   "主要角色": ["expert-like", "mentor-like", "peer-motivator-like", "mixed"],
                   "主要角色定位": ["expert", "mentor", "peer-motivator", "mixed"], "擬人化程度": ["低", "中", "高"],
                   "教學者呈現形式": ["真人", "2D動畫", "3D角色", "其他"], "來源": ["教科書", "教育平台", "公開影片"]}
        changed = []
        for v in variables:
            vals = typical.get(v["rule"]) or (["0", "1"] if v["rule"] in (
                "知識講解", "提問", "思考示範", "注意引導", "鼓勵／情感支持", "對話式語言", "直接稱呼學習者",
                "禮貌／鼓勵語句") else [])
            bad = [x for x in vals if v["rule"] not in FREE_TEXT_RULES and not check_code(x, v["options"])[0]]
            if bad:
                changed.append(f"{v['name']}（規則可能輸出 {'、'.join(bad)}）")
        if changed:
            results.append(("WARN", "編碼表選項", "以下變項的選項與內建規則不同，規則值不在選項內時會改為「待人工判定」交由覆核："
                            + "、".join(changed)))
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
    ok = print_checks(run_checks(sys.argv[1] if len(sys.argv) > 1 else None,
                                 sys.argv[2] if len(sys.argv) > 2 else None))
    sys.exit(0 if ok else 1)
