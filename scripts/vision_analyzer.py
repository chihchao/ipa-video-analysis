#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
vision_analyzer.py - Analyze keyframe images for face detection, body presence, and visual style.
"""

import os
import subprocess
import json
from PIL import Image
import numpy as np

def run_apple_vision_face_detect(frames_dir):
    """Uses macOS native Vision framework to detect faces in all frames."""
    swift_code = f"""
import Foundation
import Vision
import CoreGraphics
import ImageIO

let frameDir = "{frames_dir}"
let fileManager = FileManager.default
let files = (try? fileManager.contentsOfDirectory(atPath: frameDir))?.filter {{ $0.hasSuffix(".jpg") || $0.hasSuffix(".png") }}.sorted() ?? []

var results: [String: Int] = [:]

for file in files {{
    let path = "\\(frameDir)/\\(file)"
    let url = URL(fileURLWithPath: path)
    guard let source = CGImageSourceCreateWithURL(url as CFURL, nil),
          let cgImage = CGImageSourceCreateImageAtIndex(source, 0, nil) else {{ continue }}
    
    let faceReq = VNDetectFaceRectanglesRequest()
    let handler = VNImageRequestHandler(cgImage: cgImage, options: [:])
    try? handler.perform([faceReq])
    let count = faceReq.results?.count ?? 0
    results[file] = count
}}

if let data = try? JSONSerialization.data(withJSONObject: results, options: []),
   let jsonStr = String(data: data, encoding: .utf8) {{
    print(jsonStr)
}}
"""
    tmp_swift = "/tmp/detect_faces.swift"
    with open(tmp_swift, "w") as f:
        f.write(swift_code)

    cmd = ["swift", "-module-cache-path", "/tmp/swift-cache", tmp_swift]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode == 0 and p.stdout.strip():
        try:
            return json.loads(p.stdout.strip().splitlines()[-1])
        except Exception:
            pass
    return {}


def analyze_skin_tone_and_composition(image_path):
    """Analyzes skin tone proportion to detect human hands or body parts."""
    im = Image.open(image_path).convert("RGB")
    im = im.resize((160, 90))  # downsample for speed
    arr = np.array(im, dtype=np.float32)

    r, g, b = arr[:,:,0], arr[:,:,1], arr[:,:,2]

    # Rule of thumb for human skin tone in RGB:
    # R > 95, G > 40, B > 20, max(R,G,B) - min(R,G,B) > 15, |R - G| > 15, R > G, R > B
    skin_mask = (r > 95) & (g > 40) & (b > 20) & \
                ((np.maximum(np.maximum(r, g), b) - np.minimum(np.minimum(r, g), b)) > 15) & \
                (np.abs(r - g) > 15) & (r > g) & (r > b)

    skin_ratio = float(np.sum(skin_mask) / (arr.shape[0] * arr.shape[1]))
    mean_rgb = [float(np.mean(r)), float(np.mean(g)), float(np.mean(b))]

    return {
        "skin_ratio": skin_ratio,
        "mean_rgb": mean_rgb
    }


def analyze_visual_features(frames_dir):
    """
    Main visual feature analyzer across all sampled frames.
    """
    frames = sorted([f for f in os.listdir(frames_dir) if f.endswith(".jpg") or f.endswith(".png")])
    if not frames:
        return {
            "total_frames": 0,
            "face_detected": False,
            "max_faces": 0,
            "presenter_form": "其他",
            "human_appearance": "低",
            "face_visible": 0,
            "facial_expression": "無",
            "body_presentation": "其他 不適用",
            "gestures": "無",
            "gaze_orientation": "不明"
        }

    # 1. Face detection
    face_map = run_apple_vision_face_detect(frames_dir)
    total_faces = sum(face_map.values())
    max_faces = max(face_map.values()) if face_map else 0
    frames_with_face = sum(1 for v in face_map.values() if v > 0)
    face_ratio = frames_with_face / max(1, len(frames))

    # 2. Skin and composition analysis
    skin_ratios = []
    for f in frames:
        fpath = os.path.join(frames_dir, f)
        res = analyze_skin_tone_and_composition(fpath)
        skin_ratios.append(res["skin_ratio"])

    avg_skin_ratio = float(np.mean(skin_ratios)) if skin_ratios else 0.0
    max_skin_ratio = float(np.max(skin_ratios)) if skin_ratios else 0.0

    print(f"[VisionAnalyzer] Frames: {len(frames)}, FaceFrames: {frames_with_face} ({face_ratio*100:.1f}%), AvgSkin: {avg_skin_ratio*100:.1f}%, MaxSkin: {max_skin_ratio*100:.1f}%")

    # 3. Derive IPA visual dimensions
    if face_ratio > 0.2:
        # Faces frequently visible: Live Human or 3D Character
        face_visible = 1
        human_appearance = "高"
        expression = "明顯"
        body_pres = "上半身／全身"
        gestures = "教學指示性"
        gaze = "鏡頭／教材混合"
        presenter_form = "真人"  # Could be 3D character, refined by title/source
    elif max_skin_ratio > 0.25 and face_visible_count == 0 if 'face_visible_count' in locals() else (max_faces == 0 and max_skin_ratio > 0.18):
        # Disembodied hands (局部手部實物操作)
        face_visible = 0
        human_appearance = "低"
        expression = "無"
        body_pres = "其他 手部與部分手臂"
        gestures = "教學指示性"
        gaze = "教材"
        presenter_form = "真人"
    else:
        # Slides, infographics, or animation diagrams
        face_visible = 0
        human_appearance = "低"
        expression = "無"
        body_pres = "其他 不適用"
        gestures = "無"
        gaze = "不明"
        presenter_form = "其他 無明確角色"

    return {
        "total_frames": len(frames),
        "frames_with_face": frames_with_face,
        "face_ratio": round(face_ratio, 3),
        "max_faces": max_faces,
        "avg_skin_ratio": round(avg_skin_ratio, 3),
        "max_skin_ratio": round(max_skin_ratio, 3),
        "presenter_form": presenter_form,
        "human_appearance": human_appearance,
        "face_visible": face_visible,
        "facial_expression": expression,
        "body_presentation": body_pres,
        "gestures": gestures,
        "gaze_orientation": gaze,
        "face_map": face_map
    }


if __name__ == "__main__":
    import sys
    test_dir = sys.argv[1] if len(sys.argv) > 1 else "/Users/chao/.gemini/antigravity/brain/06de81eb-7097-4529-99de-4f0f428bf846/scratch/frames"
    res = analyze_visual_features(test_dir)
    print(json.dumps(res, ensure_ascii=False, indent=2))
