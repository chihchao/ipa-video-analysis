#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
transcriber.py - Speech-to-text with Whisper, timestamp alignment, and pedagogical cue detection.
"""

import wave
import json
import re
import numpy as np


# Simple Simplified to Traditional mapping dictionary for common educational terms
S2T_DICT = {
    "杠杆": "槓桿", "支点": "支點", "施力点": "施力點", "抗力点": "抗力點", "施力臂": "施力臂",
    "抗力臂": "抗力臂", "积木": "積木", "拆解器": "拆解器", "失利点": "施力點", "失利币": "施力臂",
    "抗利点": "抗力點", "抗利币": "抗力臂", "翘翘板": "翹翹板", "拔钉器": "拔釘器", "轮轴": "輪軸",
    "观察": "觀察", "发现": "發現", "动画": "動畫", "同学们": "同學們", "这": "這", "么": "麼",
    "为什么": "為什麼", "哪些": "哪些", "怎么": "怎麼", "让我们": "讓我們", "来看": "來看",
    "找一找": "找一找", "仔细": "仔細", "思考": "思考", "我们": "我們", "你们": "你們"
}

_OPENCC = None
_OPENCC_TRIED = False


def _get_opencc():
    """Loads OpenCC (簡→臺灣正體，含常用詞彙轉換) if installed; otherwise returns None."""
    global _OPENCC, _OPENCC_TRIED
    if not _OPENCC_TRIED:
        _OPENCC_TRIED = True
        try:
            from opencc import OpenCC
            try:
                _OPENCC = OpenCC("s2twp")
            except Exception:
                _OPENCC = OpenCC("s2twp.json")
        except Exception:
            print("[Transcriber] 未安裝 OpenCC，改用內建小字典轉正體；建議 pip install opencc-python-reimplemented")
    return _OPENCC


def to_traditional_chinese(text):
    # 先修正 Whisper 常見的同音誤辨（如「失利點」→「施力點」），再整句轉為臺灣正體。
    for s, t in S2T_DICT.items():
        text = text.replace(s, t)
    cc = _get_opencc()
    if cc is not None:
        text = cc.convert(text)
    return text


def transcribe_audio(wav_path, model_size="small", compute_type="int8"):
    from faster_whisper import WhisperModel

    # Read WAV via standard wave module to float32 numpy array
    with wave.open(wav_path, "rb") as wf:
        n_frames = wf.getnframes()
        sample_rate = wf.getframerate()
        data = wf.readframes(n_frames)
        audio = np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0

    duration = len(audio) / sample_rate

    print(f"[Transcriber] Loading Whisper model ({model_size}, {compute_type}) ...")
    model = WhisperModel(model_size, device="cpu", compute_type=compute_type)

    print(f"[Transcriber] Transcribing {duration:.1f}s audio ...")
    segments, info = model.transcribe(audio, language="zh")

    transcript_segments = []
    full_text_list = []

    for seg in segments:
        clean_text = to_traditional_chinese(seg.text.strip())
        transcript_segments.append({
            "start": round(seg.start, 2),
            "end": round(seg.end, 2),
            "text": clean_text
        })
        full_text_list.append(clean_text)

    full_transcript = " ".join(full_text_list)

    # Analyze pedagogical cues
    cue_analysis = analyze_pedagogical_cues(transcript_segments, full_transcript)

    return {
        "duration": duration,
        "language": info.language,
        "language_probability": info.language_probability,
        "full_text": full_transcript,
        "segments": transcript_segments,
        "cues": cue_analysis
    }


# 逐字稿類變項的關鍵詞樣式。命中句只是「候選證據」：pipeline 用它們產生初判值，
# 最後由 Agent 讀完整逐字稿依操作型定義判定（見 references/agent_review.md）。
CUE_PATTERNS = {
    "提問": [r'[？?]', r'為什麼', r'为何', r'哪些', r'如何', r'怎麼', r'是不是', r'有沒有', r'找一找',
             r'想一想', r'試試看', r'能想到嗎', r'可以利用哪些'],
    "注意引導": [r'仔細觀察', r'看清楚', r'注意看', r'請看', r'可以看到', r'會發現', r'找一找', r'看這裡', r'看好'],
    "知識講解": [r'稱為', r'定義為', r'分別是', r'是.*點', r'這就是', r'原則是', r'等於', r'等同於', r'叫做', r'就是說'],
    "思考示範": [r'我是這樣想的', r'如果我先', r'好像不對', r'讓我試試', r'為什麼會失敗', r'原來如此', r'原來是'],
    "鼓勵／情感支持": [r'太棒', r'好棒', r'很棒', r'真棒', r'做得好', r'加油', r'別灰心', r'厲害', r'恭喜',
                    r'沒關係', r'答對', r'拍拍手', r'不錯', r'你做到了', r'給自己'],
    "對話式語言": [r'我們', r'你看', r'大家', r'你一定', r'一起來', r'你們'],
    "直接稱呼學習者": [r'同學', r'小朋友', r'各位', r'大家好'],
    # 「請問」是提問句型，不算禮貌語
    "禮貌語": [r'請(?!問)', r'謝謝', r'歡迎', r'下次見', r'祝大家'],
}

# 變項 → 候選句使用的樣式（禮貌／鼓勵語句同時看禮貌語與鼓勵語）
VARIABLE_PATTERNS = {
    "提問": ["提問"], "注意引導": ["注意引導"], "知識講解": ["知識講解"], "思考示範": ["思考示範"],
    "鼓勵／情感支持": ["鼓勵／情感支持"], "對話式語言": ["對話式語言"], "直接稱呼學習者": ["直接稱呼學習者"],
    "禮貌／鼓勵語句": ["禮貌語", "鼓勵／情感支持"],
}


def _match(segments, keys):
    pats = [p for k in keys for p in CUE_PATTERNS[k]]
    return [seg for seg in segments if any(re.search(p, seg["text"]) for p in pats)]


def find_candidates(segments, variable):
    """Returns every transcript segment that hits the keyword patterns of a transcript variable."""
    keys = VARIABLE_PATTERNS.get(variable)
    return _match(segments, keys) if keys else []


def analyze_pedagogical_cues(segments, full_text):
    """Detects pedagogical and social interaction cues from transcripts (keyword hits only)."""
    question_matches = _match(segments, ["提問"])
    att_matches = _match(segments, ["注意引導"])
    exp_matches = _match(segments, ["知識講解"])
    thought_matches = _match(segments, ["思考示範"])
    enc_matches = _match(segments, ["鼓勵／情感支持"])
    conv_matches = _match(segments, ["對話式語言"])
    addr_matches = _match(segments, ["直接稱呼學習者"])
    pol_matches = _match(segments, ["禮貌語"])

    return {
        "has_question": len(question_matches) > 0,
        "question_count": len(question_matches),
        "question_examples": question_matches[:3],
        "has_attention_guidance": len(att_matches) > 0,
        "attention_examples": att_matches[:3],
        "has_knowledge_explanation": len(exp_matches) > 0,
        "explanation_examples": exp_matches[:3],
        "has_thought_demo": len(thought_matches) > 0,
        "thought_examples": thought_matches[:3],
        "has_encouragement": len(enc_matches) > 0,
        "encouragement_examples": enc_matches[:3],
        "has_conversational_style": len(conv_matches) > 0,
        "conversational_examples": conv_matches[:3],
        "has_direct_address": len(addr_matches) > 0,
        "direct_address_examples": addr_matches[:3],
        "has_politeness": len(pol_matches) > 0,
        "politeness_examples": pol_matches[:3],
        "voice_type": "真人" if len(segments) > 0 else "無語音",
        "tone": "表達性" if len(question_matches) > 0 or len(conv_matches) > 2 else "中性",
        "emotion": "明顯" if len(enc_matches) > 0 else ("弱" if len(segments) > 0 else "無")
    }


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("Usage: python transcriber.py <audio_16k.wav>")
        sys.exit(1)
    test_wav = sys.argv[1]
    res = transcribe_audio(test_wav)
    print("Transcript summary:")
    print("Text length:", len(res["full_text"]))
    print("Cues detected:", res["cues"])
