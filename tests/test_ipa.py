#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Offline tests for the IPA video analysis skill (no network, no Whisper model).

Run from the skill folder:
  python -m unittest discover -s tests -v
"""

import os
import sys
import csv
import json
import shutil
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from PIL import Image  # noqa: E402

from schema_parser import load_schema, load_aliases, parse_options, check_code, PENDING_CODE  # noqa: E402
from preflight import run_checks  # noqa: E402
from vision_analyzer import analyze_visual_features  # noqa: E402
from transcriber import analyze_pedagogical_cues, find_candidates  # noqa: E402
from ipa_coder import code_video, KNOWN_VARIABLES, TRANSCRIPT_VARIABLES  # noqa: E402
from validator import validate_coding  # noqa: E402
from exporter import export_word, export_excel, export_csv  # noqa: E402
from media_extractor import make_contact_sheet  # noqa: E402
import review  # noqa: E402
import evaluate  # noqa: E402

SEGMENTS = [
    {"start": 0, "end": 2, "text": "同學們，我們來看看槓桿為什麼可以省力？"},
    {"start": 2, "end": 5, "text": "支點到施力點的距離稱為施力臂。請仔細觀察。"},
]
VIDEO = {"title": "測試影片", "duration": 120.0, "platform": "Vimeo", "source_category": "教科書",
         "publish_year": "2024", "uploader": "x", "platform_id": "1"}


def audio_info(segments=SEGMENTS):
    text = " ".join(s["text"] for s in segments)
    return {"segments": segments, "full_text": text, "cues": analyze_pedagogical_cues(segments, text)}


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(obj, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)


def read_rows(path):
    with open(path, encoding="utf-8-sig") as f:
        return list(csv.reader(f))


def rows_of(coded):
    return {r["variable"]: r for b in coded["encoded_blocks"] for r in b["rows"]}


class Frames:
    """Creates solid-colour frames for the vision analyzer."""

    def __init__(self):
        self.tmp = tempfile.mkdtemp()

    def make(self, name, color, n=4):
        d = os.path.join(self.tmp, name)
        os.makedirs(d)
        for i in range(n):
            Image.new("RGB", (320, 180), color).save(os.path.join(d, f"frame_{i+1:03d}.jpg"))
        return d

    def cleanup(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


class TestSchema(unittest.TestCase):
    def test_default_and_markdown_schema_match_engine(self):
        for src in (None, os.path.join(ROOT, "templates", "schema_framework1.md")):
            names = [v["name"] for b in load_schema(src) for v in b["variables"]]
            self.assertEqual(len(names), 30)
            self.assertTrue(set(names) <= KNOWN_VARIABLES, set(names) - KNOWN_VARIABLES)

    def test_missing_schema_is_an_error(self):
        with self.assertRaises(FileNotFoundError):
            load_schema("/no/such/schema.docx")

    def test_parse_options(self):
        self.assertEqual(parse_options("0/1")["type"], "binary")
        self.assertEqual(parse_options("秒")["type"], "numeric")
        self.assertEqual(parse_options("年份／不明")["type"], "year")
        self.assertEqual(parse_options("類別＋不明")["type"], "open")
        self.assertEqual(parse_options("低／中／高")["choices"], ["低", "中", "高"])

    def test_check_code(self):
        self.assertTrue(check_code("中", "低／中／高")[0])
        self.assertFalse(check_code("很高", "低／中／高")[0])
        self.assertTrue(check_code("其他 手部與部分手臂", "頭像／上半身／全身／其他")[0])
        self.assertFalse(check_code("2", "0/1")[0])
        self.assertTrue(check_code("76", "秒")[0])
        self.assertFalse(check_code("76 秒", "秒")[0])
        self.assertTrue(check_code(PENDING_CODE, "低／中／高")[0])


class TestVisionAndCoding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.frames = Frames()
        cls.slides = analyze_visual_features(cls.frames.make("slides", (250, 250, 250)))
        cls.hands = analyze_visual_features(cls.frames.make("hands", (210, 150, 120)))
        cls.none = analyze_visual_features(os.path.join(cls.frames.tmp, "missing"))
        cls.face = dict(cls.slides, face_visible=1, face_ratio=0.18, presenter_form="真人",
                        human_appearance="高", body_presentation=PENDING_CODE, facial_expression="明顯",
                        gestures="教學指示性", gaze_orientation="混合", face_detection_available=True)

    @classmethod
    def tearDownClass(cls):
        cls.frames.cleanup()

    def test_visual_branches(self):
        self.assertEqual(self.slides["body_presentation"], "其他 不適用")
        self.assertEqual(self.hands["body_presentation"], "其他 手部與部分手臂")
        self.assertIsNone(self.none["face_visible"])
        self.assertIn("skin_map", self.hands)

    def test_all_codes_valid_and_checks_pass(self):
        for schema_src in (None, os.path.join(ROOT, "templates", "schema_framework1.md")):
            for name, vis in (("face", self.face), ("hands", self.hands), ("none", self.none),
                              ("slides", self.slides)):
                coded = code_video("V001", VIDEO, audio_info(), vis, load_schema(schema_src))
                rep = validate_coding(coded, audio_info(), vis)
                status = {c["rule_id"]: c["status"] for c in rep["checks"]}
                self.assertEqual(rep["overall_status"], "PASS", (name, rep["checks"]))
                self.assertEqual(status["V_RULE_07"], "PASS", name)
                if name == "none":
                    self.assertEqual(status["V_RULE_01"], "SKIP")

    def test_pending_and_flags(self):
        r = rows_of(code_video("V001", VIDEO, audio_info(), self.face, load_schema()))
        for var in ("性別呈現", "年齡組別", "服裝", "身體呈現"):
            self.assertEqual(r[var]["code"], PENDING_CODE, var)
            self.assertEqual(r[var]["source"], "pending")
        self.assertEqual(r["影片長度"]["code"], "120")
        self.assertTrue(r["語音類型"]["review"])
        r = rows_of(code_video("V001", VIDEO, audio_info(), self.hands, load_schema()))
        self.assertEqual(r["服裝"]["code"], "其他 不適用")

    def test_animation_titles(self):
        def code(title):
            return rows_of(code_video("V9", dict(VIDEO, title=title), audio_info(), self.face, load_schema()))
        c = code("兒童科普動畫")
        self.assertEqual(c["教學者呈現形式"]["code"], PENDING_CODE)
        self.assertEqual(c["人類外觀程度"]["code"], "中")
        self.assertEqual(code("3D 動畫")["教學者呈現形式"]["code"], "3D角色")
        self.assertEqual(code("2D卡通")["教學者呈現形式"]["code"], "2D動畫")

    def test_mixed_role_and_metadata_rule(self):
        coded = code_video("V2", VIDEO, {"segments": [], "full_text": "", "cues": {}}, self.slides, load_schema())
        r = rows_of(coded)
        self.assertEqual((r["主要角色"]["code"], r["主要角色定位"]["code"]), ("mixed", "mixed"))
        rep = validate_coding(dict(coded, title=""), {"segments": []}, self.slides)
        self.assertEqual({c["rule_id"]: c["status"] for c in rep["checks"]}["V_RULE_06"], "FAIL")

    def test_transcript_variables_go_to_agent(self):
        r = rows_of(code_video("V1", VIDEO, audio_info(), self.slides, load_schema()))
        for var in TRANSCRIPT_VARIABLES + ("主要角色", "主要角色定位"):
            self.assertTrue(r[var]["review"], var)
            self.assertEqual(r[var]["source"], "rule", var)
        silent = {"segments": [], "full_text": "", "cues": {}}
        r = rows_of(code_video("V1", VIDEO, silent, self.slides, load_schema()))
        self.assertEqual((r["提問"]["code"], r["提問"]["review"]), ("0", False))

    def test_encouragement_and_politeness_keywords(self):
        segs = [{"start": 169, "end": 171, "text": "好 所以選B的同學答對了"},
                {"start": 171, "end": 173, "text": "請幫自己拍拍手"},
                {"start": 205, "end": 207, "text": "請問哪裡沒有在動啊"}]
        self.assertEqual([c["start"] for c in find_candidates(segs, "鼓勵／情感支持")], [169, 171])
        self.assertEqual([c["start"] for c in find_candidates(segs, "禮貌／鼓勵語句")], [169, 171])
        r = rows_of(code_video("V1", VIDEO, audio_info(segs), self.slides, load_schema()))
        self.assertEqual((r["鼓勵／情感支持"]["code"], r["禮貌／鼓勵語句"]["code"]), ("1", "1"))
        only_ask = audio_info([segs[2]])
        self.assertFalse(only_ask["cues"]["has_politeness"])

    def test_rule_08_encouragement_implies_politeness(self):
        coded = code_video("V1", VIDEO, audio_info(), self.slides, load_schema())
        r = rows_of(coded)
        r["鼓勵／情感支持"]["code"], r["禮貌／鼓勵語句"]["code"] = "1", "0"
        rep = validate_coding(coded, audio_info(), self.slides)
        self.assertEqual({c["rule_id"]: c["status"] for c in rep["checks"]}["V_RULE_08"], "FAIL")

    def test_invalid_code_fails_rule_07(self):
        coded = code_video("V1", VIDEO, audio_info(), self.slides, load_schema())
        rows_of(coded)["人類外觀程度"]["code"] = "很高"
        rep = validate_coding(coded, audio_info(), self.slides)
        self.assertEqual({c["rule_id"]: c["status"] for c in rep["checks"]}["V_RULE_07"], "FAIL")


class TestChangedCodebook(unittest.TestCase):
    """A codebook with a renamed variable, changed options, a new variable and a removed block."""

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp()
        with open(os.path.join(ROOT, "templates", "schema_framework1.md"), encoding="utf-8") as f:
            s = f.read()
        s = s.replace("| 提問 | 0/1 |", "| 教學提問 | 0/1 |")
        s = s.replace("| 人類外觀程度 | 低／中／高 |", "| 人類外觀程度 | 1／2／3／4／5 |")
        s = s.replace("| 臉部可見 | 0/1 | observable |", "| 臉部可見 | 0/1 | observable |\n| 字幕呈現 | 有／無 | 新增 |")
        start, end = s.index("## 七、外觀線索"), s.index("## 八")
        s = s[:start] + s[end:]
        cls.schema_path = os.path.join(cls.dir, "changed.md")
        with open(cls.schema_path, "w", encoding="utf-8") as f:
            f.write(s)
        cls.alias_path = os.path.join(cls.dir, "aliases.json")
        save_json({"教學提問": "提問"}, cls.alias_path)
        cls.vis = {"face_detection_available": True, "face_visible": 1, "face_ratio": 0.6, "human_appearance": "高",
                   "presenter_form": "真人", "body_presentation": PENDING_CODE, "gaze_orientation": "混合",
                   "facial_expression": "明顯", "gestures": "教學指示性", "total_frames": 16}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    def code(self, aliases=None):
        coded = code_video("V1", VIDEO, audio_info(), self.vis, load_schema(self.schema_path, aliases))
        return coded, rows_of(coded)

    def test_structure_follows_codebook(self):
        _, r = self.code()
        self.assertIn("字幕呈現", r)
        self.assertNotIn("性別呈現", r)

    def test_unknown_and_invalid_rule_values_become_pending_and_pass_rule_07(self):
        coded, r = self.code()
        for var in ("教學提問", "字幕呈現", "人類外觀程度"):
            self.assertEqual(r[var]["code"], PENDING_CODE, var)
            self.assertTrue(r[var]["review"], var)
        self.assertIn("不在本編碼表的選項內", r["人類外觀程度"]["review_note"])
        self.assertIsNone(r["字幕呈現"]["rule"])
        rep = validate_coding(coded, audio_info(), self.vis)
        self.assertEqual(rep["overall_status"], "PASS", rep["checks"])

    def test_alias_file_and_notes_marker_reuse_rules(self):
        coded, r = self.code(load_aliases(self.alias_path))
        self.assertEqual((r["教學提問"]["rule"], r["教學提問"]["code"]), ("提問", "1"))
        status = {c["rule_id"]: c["status"] for c in validate_coding(coded, audio_info(), self.vis)["checks"]}
        self.assertEqual(status["V_RULE_02"], "PASS")
        noted = os.path.join(self.dir, "noted.md")
        with open(self.schema_path, encoding="utf-8") as f, open(noted, "w", encoding="utf-8") as g:
            g.write(f.read().replace("| 教學提問 | 0/1 |", "| 教學提問 | 0/1 | 規則：提問 |"))
        rules = {v["name"]: v["rule"] for b in load_schema(noted) for v in b["variables"]}
        self.assertEqual(rules["教學提問"], "提問")
        with self.assertRaises(ValueError):
            load_schema(self.schema_path, {"教學提問": "提問題"})

    def test_renamed_transcript_variable_gets_candidates(self):
        coded, _ = self.code(load_aliases(self.alias_path))
        ev = os.path.join(self.dir, "ev.json")
        save_json({"audio": audio_info(), "visual": self.vis}, ev)
        out = os.path.join(self.dir, "review.json")
        review.build_review(coded, ev, None, out)
        items = {it["variable"]: it for it in load_json(out)["items"]}
        self.assertTrue(items["教學提問"]["transcript_judgment"])
        self.assertEqual(items["人類外觀程度"]["allowed"], ["1", "2", "3", "4", "5"])

    def test_preflight_reports_changes(self):
        msgs = {item: msg for _, item, msg in run_checks(self.schema_path)}
        self.assertIn("教學提問（可能是：提問）", msgs["編碼表變項"])
        self.assertIn("人類外觀程度", msgs["編碼表選項"])
        msgs = {item: msg for _, item, msg in run_checks(self.schema_path, self.alias_path)}
        self.assertIn("教學提問 → 提問", msgs["變項對照"])


class TestReviewLoop(unittest.TestCase):
    def setUp(self):
        self.frames = Frames()
        self.out = tempfile.mkdtemp()
        vis = analyze_visual_features(self.frames.make("f", (250, 250, 250)))
        self.vis = dict(vis, face_visible=1, face_ratio=0.5, human_appearance="高",
                        body_presentation=PENDING_CODE, gaze_orientation="混合", presenter_form="真人")
        for vid in ("V001", "V002"):
            coded = code_video(vid, VIDEO, audio_info(), self.vis, load_schema())
            review.refresh_review_state(coded)
            ev = os.path.join(self.out, f"{vid}_evidence.json")
            save_json({"audio": audio_info(), "visual": self.vis}, ev)
            save_json(coded, os.path.join(self.out, f"{vid}_coded.json"))
            review.build_review(coded, ev, None, os.path.join(self.out, f"{vid}_review.json"))

    def tearDown(self):
        self.frames.cleanup()
        shutil.rmtree(self.out, ignore_errors=True)

    def _decide(self, vid, decisions):
        path = os.path.join(self.out, f"{vid}_review.json")
        doc = load_json(path)
        for it in doc["items"]:
            if it["variable"] in decisions:
                code, reason = decisions[it["variable"]]
                it["decision"] = {"code": code, "reason": reason, "evidence": "#03"}
        save_json(doc, path)

    def test_review_file_lists_pending_items_with_allowed_values(self):
        doc = load_json(os.path.join(self.out, "V001_review.json"))
        items = {it["variable"]: it for it in doc["items"]}
        self.assertIn("身體呈現", items)
        self.assertEqual(items["身體呈現"]["allowed"], ["頭像", "上半身", "全身", "其他"])

    def test_apply_valid_and_reject_invalid(self):
        self._decide("V001", {"身體呈現": ("上半身", "畫面多為腰部以上"),
                              "性別呈現": ("男", "外觀為男性"),
                              "服裝": ("西裝", "穿西裝"),           # not an allowed value
                              "年齡組別": ("成人", "")})            # missing reason
        applied, errors = review.apply_review(self.out, "V001")
        self.assertEqual(applied, 2)
        self.assertEqual(len(errors), 2)
        coded = load_json(os.path.join(self.out, "V001_coded.json"))
        r = rows_of(coded)
        self.assertEqual(r["身體呈現"]["code"], "上半身")
        self.assertEqual(r["身體呈現"]["source"], "agent")
        self.assertTrue(r["身體呈現"]["reason"].startswith(review.AGENT_TAG))
        self.assertEqual(r["服裝"]["code"], PENDING_CODE)
        self.assertIn("身體呈現", coded["agent_items"])
        self.assertNotIn("身體呈現", coded["review_items"])
        self.assertIn("Agent 已初判", r["判定困難／備忘"]["code"])
        val = load_json(os.path.join(self.out, "V001_validation.json"))
        self.assertEqual(val["overall_status"], "PASS")
        self.assertTrue(os.path.exists(os.path.join(self.out, "V001.docx")))

    def test_transcript_items_have_candidates_and_quotes_are_verified(self):
        path = os.path.join(self.out, "V001_review.json")
        doc = load_json(path)
        items = {it["variable"]: it for it in doc["items"]}
        self.assertTrue(items["提問"]["transcript_judgment"])
        self.assertEqual(items["提問"]["candidates"][0]["start"], 0)
        self.assertIn("quotes", items["提問"]["decision"])
        decisions = {
            # spacing/punctuation differences are tolerated
            "提問": {"code": "1", "reason": "向學生提出為什麼的問題",
                   "quotes": [{"text": "我們來看看槓桿 為什麼可以省力"}]},
            "鼓勵／情感支持": {"code": "1", "reason": "有稱讚", "quotes": ["太棒了你做到了"]},  # not in transcript
            "思考示範": {"code": "1", "reason": "有推理", "quotes": []},                   # 1 without quotes
            "知識講解": {"code": "1", "reason": "定義施力臂", "quotes": ["支點到施力點的距離稱為施力臂"]},
        }
        for it in doc["items"]:
            if it["variable"] in decisions:
                it["decision"] = dict(it["decision"], **decisions[it["variable"]])
        save_json(doc, path)
        applied, errors = review.apply_review(self.out, "V001")
        self.assertEqual(applied, 2)
        self.assertEqual(len(errors), 2, errors)
        self.assertTrue(any("不在逐字稿中" in e for e in errors))
        r = rows_of(load_json(os.path.join(self.out, "V001_coded.json")))
        self.assertIn("引用：00:00「我們來看看槓桿 為什麼可以省力」", r["提問"]["reason"])
        self.assertEqual(r["鼓勵／情感支持"]["source"], "rule")
        val = load_json(os.path.join(self.out, "V001_validation.json"))
        self.assertEqual({c["rule_id"]: c["status"] for c in val["checks"]}["V_RULE_02"], "SKIP")

    def test_batch_summary_and_status(self):
        self._decide("V002", {"身體呈現": ("全身", "可見全身")})
        review.apply_review(self.out, "V002")
        self.assertEqual(review.rebuild_batch_summary(self.out), 2)
        hdr, *rows = read_rows(os.path.join(self.out, "IPA_Batch_Summary.csv"))
        self.assertEqual(hdr[-2:], ["Needs_Review", "Agent_Coded"])
        self.assertEqual(rows[1][-1], "身體呈現")
        st = {s["video_id"]: s for s in review.review_status(self.out)}
        self.assertEqual(st["V002"]["agent_applied"], 1)


class TestPreflight(unittest.TestCase):
    def test_ytdlp_on_path_counts_as_installed(self):
        import preflight
        from unittest import mock
        real_find = preflight.importlib.util.find_spec
        no_module = lambda name, *a: None if name == "yt_dlp" else real_find(name, *a)  # noqa: E731
        with mock.patch.object(preflight.importlib.util, "find_spec", side_effect=no_module):
            with mock.patch.object(preflight.shutil, "which", return_value="/opt/homebrew/bin/yt-dlp"):
                self.assertNotIn("yt-dlp", preflight.missing_modules())
            with mock.patch.object(preflight.shutil, "which", return_value=None):
                self.assertIn("yt-dlp", preflight.missing_modules())


class TestExportAndEvaluate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_exports_and_contact_sheet(self):
        frames = Frames()
        d = frames.make("c", (100, 150, 200), n=5)
        vis = analyze_visual_features(d)
        c1 = code_video("V001", VIDEO, audio_info(), vis, load_schema())
        c2 = code_video("V002", VIDEO, audio_info(), vis, load_schema())
        export_word(c1, audio_info(), os.path.join(self.tmp, "a.docx"))
        export_excel([c1, c2], os.path.join(self.tmp, "a.xlsx"))
        export_csv([c1, c2], os.path.join(self.tmp, "a.csv"))
        hdr, r1, _ = read_rows(os.path.join(self.tmp, "a.csv"))
        self.assertEqual(len(hdr), len(r1))
        fs = sorted(os.path.join(d, f) for f in os.listdir(d))
        sheet = make_contact_sheet(fs, [0, 4, 8, 12, 16], os.path.join(self.tmp, "sheet.jpg"))
        with Image.open(sheet) as im:
            self.assertEqual(im.size, (1600, 450))
        frames.cleanup()

    def test_kappa(self):
        self.assertAlmostEqual(evaluate.cohen_kappa([("a", "a"), ("b", "b")]), 1.0)
        self.assertAlmostEqual(evaluate.cohen_kappa([("a", "b"), ("b", "a")]), -1.0)
        self.assertIsNone(evaluate.cohen_kappa([("a", "a"), ("a", "a")]))

    def test_compare_with_gold(self):
        sys_csv = os.path.join(self.tmp, "sys.csv")
        gold_csv = os.path.join(self.tmp, "gold.csv")
        cols = ["Video_ID", "Title", "視覺擬人化_臉部可見", "外觀線索_性別呈現", "Needs_Review"]
        with open(sys_csv, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(cols)
            w.writerows([["V1", "a", "1", PENDING_CODE, ""], ["V2", "b", "0", "不明", ""],
                         ["V3", "c", "1", "男", ""]])
        evaluate.write_template(sys_csv, gold_csv)
        rows = read_rows(gold_csv)
        self.assertEqual(rows[0], ["Video_ID", "Title", "視覺擬人化_臉部可見", "外觀線索_性別呈現"])
        with open(gold_csv, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(rows[0])
            w.writerows([["V1", "a", "1", "女"], ["V2", "b", "1", "不明"], ["V3", "c", "1", ""]])
        res = {r["variable"]: r for r in evaluate.compare(sys_csv, gold_csv)[0]}
        self.assertEqual(res["視覺擬人化_臉部可見"]["n_compared"], 3)
        self.assertAlmostEqual(res["視覺擬人化_臉部可見"]["agreement"], 0.667)
        self.assertEqual(res["外觀線索_性別呈現"]["n_pending"], 1)
        self.assertEqual(res["外觀線索_性別呈現"]["n_compared"], 1)


if __name__ == "__main__":
    unittest.main()
