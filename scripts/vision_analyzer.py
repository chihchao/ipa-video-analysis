#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
vision_analyzer.py - Analyze keyframe images for face detection, body presence, and visual style.

人臉偵測優先使用 macOS Apple Vision（需 `swift`），其次使用 OpenCV Haar cascade（若已安裝 opencv-python）。
兩者皆不可用時，`face_detection_available` 為 False，臉部相關變項會標記為需人工覆核。
"""

import os
import sys
import json
import hashlib
import shutil
import tempfile
import subprocess
from PIL import Image
import numpy as np

# 判定門檻（編碼器與抽驗器共用，避免兩邊標準不一致）
FACE_RATIO_THRESHOLD = 0.15   # 含人臉影格比例「大於」此值 → 臉部可見 = 1
HAND_SKIN_THRESHOLD = 0.18    # 人臉影格比例未達門檻、且單張影格膚色比例「大於」此值 → 判為局部手部操作

SWIFT_FACE_DETECT = r"""
import Foundation
import Vision
import CoreGraphics
import ImageIO

let frameDir = CommandLine.arguments[1]
let files = ((try? FileManager.default.contentsOfDirectory(atPath: frameDir)) ?? [])
    .filter { $0.hasSuffix(".jpg") || $0.hasSuffix(".png") }.sorted()
var results: [String: Int] = [:]
for file in files {
    let url = URL(fileURLWithPath: frameDir).appendingPathComponent(file)
    guard let source = CGImageSourceCreateWithURL(url as CFURL, nil),
          let cgImage = CGImageSourceCreateImageAtIndex(source, 0, nil) else { continue }
    let faceReq = VNDetectFaceRectanglesRequest()
    let handler = VNImageRequestHandler(cgImage: cgImage, options: [:])
    try? handler.perform([faceReq])
    results[file] = faceReq.results?.count ?? 0
}
if let data = try? JSONSerialization.data(withJSONObject: results, options: []),
   let jsonStr = String(data: data, encoding: .utf8) {
    print(jsonStr)
}
"""


def _compiled_face_detector():
    """Compiles the Swift detector once into a per-user cache and returns the binary path (or None)."""
    if not shutil.which("swiftc"):
        return None
    digest = hashlib.sha1(SWIFT_FACE_DETECT.encode("utf-8")).hexdigest()[:12]
    cache_dir = os.path.join(os.path.expanduser("~"), "Library", "Caches", "ipa-video-analysis")
    binary = os.path.join(cache_dir, f"detect_faces_{digest}")
    if os.path.exists(binary):
        return binary
    os.makedirs(cache_dir, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ipa_vision_") as tmp:
        src = os.path.join(tmp, "detect_faces.swift")
        with open(src, "w", encoding="utf-8") as f:
            f.write(SWIFT_FACE_DETECT)
        p = subprocess.run(["swiftc", "-O", "-module-cache-path", os.path.join(tmp, "mc"), src, "-o", binary + ".tmp"],
                           capture_output=True, text=True)
    if p.returncode != 0:
        return None
    os.replace(binary + ".tmp", binary)
    return binary


def run_apple_vision_face_detect(frames_dir):
    """Uses macOS native Vision framework to detect faces. Returns dict or None if unavailable."""
    if sys.platform != "darwin" or not shutil.which("swift"):
        return None
    binary = _compiled_face_detector()
    if binary:
        p = subprocess.run([binary, frames_dir], capture_output=True, text=True)
    else:
        with tempfile.TemporaryDirectory(prefix="ipa_vision_") as tmp:
            swift_path = os.path.join(tmp, "detect_faces.swift")
            with open(swift_path, "w", encoding="utf-8") as f:
                f.write(SWIFT_FACE_DETECT)
            cmd = ["swift", "-module-cache-path", os.path.join(tmp, "swift-cache"), swift_path, frames_dir]
            p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode == 0 and p.stdout.strip():
        try:
            return json.loads(p.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            pass
    print(f"[VisionAnalyzer] Apple Vision 人臉偵測失敗：{p.stderr.strip()[:300]}")
    return None


def run_opencv_face_detect(frames_dir, frames):
    """Fallback face detection with OpenCV Haar cascade. Returns dict or None if unavailable."""
    try:
        import cv2
    except ImportError:
        return None
    cascade = cv2.CascadeClassifier(os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml"))
    results = {}
    for f in frames:
        img = cv2.imread(os.path.join(frames_dir, f))
        if img is None:
            continue
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        faces = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(40, 40))
        results[f] = len(faces)
    return results


def detect_faces(frames_dir, frames):
    """Returns (face_map, method). face_map is None when no detector is available."""
    face_map = run_apple_vision_face_detect(frames_dir)
    if face_map is not None:
        return face_map, "Apple Vision"
    face_map = run_opencv_face_detect(frames_dir, frames)
    if face_map is not None:
        return face_map, "OpenCV Haar cascade"
    return None, "無可用的人臉偵測器"


def analyze_skin_tone_and_composition(image_path):
    """Analyzes skin tone proportion to detect human hands or body parts."""
    im = Image.open(image_path).convert("RGB")
    im = im.resize((160, 90))  # downsample for speed
    arr = np.array(im, dtype=np.float32)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]

    # Rule of thumb for human skin tone in RGB:
    # R > 95, G > 40, B > 20, max(R,G,B) - min(R,G,B) > 15, |R - G| > 15, R > G, R > B
    skin_mask = (r > 95) & (g > 40) & (b > 20) & \
                ((np.maximum(np.maximum(r, g), b) - np.minimum(np.minimum(r, g), b)) > 15) & \
                (np.abs(r - g) > 15) & (r > g) & (r > b)

    skin_ratio = float(np.sum(skin_mask) / (arr.shape[0] * arr.shape[1]))
    mean_rgb = [float(np.mean(r)), float(np.mean(g)), float(np.mean(b))]
    return {"skin_ratio": skin_ratio, "mean_rgb": mean_rgb}


def analyze_visual_features(frames_dir):
    """
    Main visual feature analyzer across all sampled frames.

    `heuristic_fields` 列出「由簡單規則推定、並非逐格觀察」的欄位，編碼器會據此標記人工覆核。
    """
    frames = sorted([f for f in os.listdir(frames_dir) if f.endswith(".jpg") or f.endswith(".png")]) \
        if os.path.isdir(frames_dir) else []
    if not frames:
        return {
            "total_frames": 0,
            "frames_with_face": 0,
            "face_ratio": 0.0,
            "max_faces": 0,
            "avg_skin_ratio": 0.0,
            "max_skin_ratio": 0.0,
            "face_detection_available": False,
            "face_detection_method": "無影格",
            "presenter_form": "其他",
            "human_appearance": "低",
            "face_visible": None,
            "facial_expression": "無",
            "body_presentation": "其他 不適用",
            "gestures": "無",
            "gaze_orientation": "不明",
            "heuristic_fields": ["presenter_form", "human_appearance", "facial_expression",
                                 "body_presentation", "gestures", "gaze_orientation"],
            "face_map": {}
        }

    # 1. Face detection
    face_map, method = detect_faces(frames_dir, frames)
    detection_ok = face_map is not None
    face_map = face_map or {}
    max_faces = max(face_map.values()) if face_map else 0
    frames_with_face = sum(1 for v in face_map.values() if v > 0)
    face_ratio = frames_with_face / max(1, len(frames))

    # 2. Skin and composition analysis
    skin_ratios = [analyze_skin_tone_and_composition(os.path.join(frames_dir, f))["skin_ratio"] for f in frames]
    skin_map = {f: round(r, 3) for f, r in zip(frames, skin_ratios)}
    avg_skin_ratio = float(np.mean(skin_ratios)) if skin_ratios else 0.0
    max_skin_ratio = float(np.max(skin_ratios)) if skin_ratios else 0.0

    print(f"[VisionAnalyzer] Detector: {method}, Frames: {len(frames)}, FaceFrames: {frames_with_face} "
          f"({face_ratio*100:.1f}%), AvgSkin: {avg_skin_ratio*100:.1f}%, MaxSkin: {max_skin_ratio*100:.1f}%")

    # 3. Derive IPA visual dimensions
    # 表情、手勢、視線無法由人臉框與膚色比例直接觀察，以下皆為依畫面型態套用的預設值。
    heuristic_fields = ["facial_expression", "gestures", "gaze_orientation", "body_presentation", "human_appearance"]

    if detection_ok and face_ratio > FACE_RATIO_THRESHOLD:
        face_visible = 1
        human_appearance = "高"
        expression = "明顯"
        body_pres = "待人工判定"   # 人臉框無法區分頭像、上半身與全身
        gestures = "教學指示性"
        gaze = "混合"
        presenter_form = "真人"  # 也可能是 3D 角色，由編碼器依線索再修正
    elif detection_ok and max_skin_ratio > HAND_SKIN_THRESHOLD:
        # 人臉很少出現（未達門檻）但有明顯膚色區域 → 局部手部實物操作（Disembodied hands）
        face_visible = 0
        human_appearance = "低"
        expression = "無"
        body_pres = "其他 手部與部分手臂"
        gestures = "教學指示性"
        gaze = "教材"
        presenter_form = "真人"
    else:
        # Slides, infographics, animation diagrams — or face detection unavailable
        face_visible = 0 if detection_ok else None
        human_appearance = "低"
        expression = "無"
        body_pres = "其他 不適用"
        gestures = "無"
        gaze = "不明"
        presenter_form = "其他 無明確角色"
    heuristic_fields.append("presenter_form")

    return {
        "total_frames": len(frames),
        "frames_with_face": frames_with_face,
        "face_ratio": round(face_ratio, 3),
        "max_faces": max_faces,
        "avg_skin_ratio": round(avg_skin_ratio, 3),
        "max_skin_ratio": round(max_skin_ratio, 3),
        "face_detection_available": detection_ok,
        "face_detection_method": method,
        "presenter_form": presenter_form,
        "human_appearance": human_appearance,
        "face_visible": face_visible,
        "facial_expression": expression,
        "body_presentation": body_pres,
        "gestures": gestures,
        "gaze_orientation": gaze,
        "heuristic_fields": heuristic_fields,
        "face_map": face_map,
        "skin_map": skin_map
    }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python vision_analyzer.py <frames_dir>")
        sys.exit(1)
    res = analyze_visual_features(sys.argv[1])
    print(json.dumps(res, ensure_ascii=False, indent=2))
