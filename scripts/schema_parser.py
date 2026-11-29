#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
schema_parser.py - Load and parse IPA coding schema from .docx, .md, or built-in defaults.
"""

import os
import json

DEFAULT_SCHEMA = [
    {
        "block": "基本資料",
        "variables": [
            {"name": "Video ID", "options": "固定流水號 (V001...)", "notes": "固定"},
            {"name": "來源", "options": "教科書／教育平台／公開影片／其他", "notes": "可調"},
            {"name": "發布年份", "options": "年份／不明", "notes": "固定"},
            {"name": "影片長度", "options": "秒數", "notes": "固定"}
        ]
    },
    {
        "block": "IPA基本型態",
        "variables": [
            {"name": "教學者呈現形式", "options": "真人／虛擬真人／2D動畫／3D角色／其他", "notes": "先寬鬆"}
        ]
    },
    {
        "block": "視覺擬人化",
        "variables": [
            {"name": "人類外觀程度", "options": "低／中／高", "notes": "provisional"},
            {"name": "臉部可見", "options": "0/1", "notes": "observable"},
            {"name": "表情", "options": "無／有限／明顯", "notes": "provisional"},
            {"name": "身體呈現", "options": "頭像／上半身／全身／其他", "notes": "可調"},
            {"name": "動作／手勢", "options": "無／一般／教學指示性", "notes": "很重要"},
            {"name": "視線／面向", "options": "鏡頭／教材／混合／不明", "notes": "可調"}
        ]
    },
    {
        "block": "聽覺擬人化",
        "variables": [
            {"name": "語音類型", "options": "真人／自然合成／明顯合成／無語音", "notes": "provisional"},
            {"name": "語調", "options": "中性／表達性／其他", "notes": "可調"},
            {"name": "情緒表現", "options": "無／弱／明顯", "notes": "可調"}
        ]
    },
    {
        "block": "角色—功能",
        "variables": [
            {"name": "主要角色", "options": "expert-like／mentor-like／peer-motivator-like／mixed", "notes": "provisional"},
            {"name": "知識講解", "options": "0/1", "notes": "observable"},
            {"name": "提問", "options": "0/1", "notes": "observable"},
            {"name": "思考示範", "options": "0/1", "notes": "observable"},
            {"name": "注意引導", "options": "0/1", "notes": "observable"},
            {"name": "鼓勵／情感支持", "options": "0/1", "notes": "observable"}
        ]
    },
    {
        "block": "社會線索",
        "variables": [
            {"name": "對話式語言", "options": "0/1", "notes": "文獻導向"},
            {"name": "直接稱呼學習者", "options": "0/1", "notes": "可調"},
            {"name": "禮貌／鼓勵語句", "options": "0/1", "notes": "可調"}
        ]
    },
    {
        "block": "外觀線索",
        "variables": [
            {"name": "性別呈現", "options": "類別＋不明", "notes": "描述性"},
            {"name": "年齡組別", "options": "兒童／青年／成人／年長／不明", "notes": "描述性"},
            {"name": "服裝", "options": "教師／專業／休閒／角色服裝／其他", "notes": "可調"}
        ]
    },
    {
        "block": "整體判定",
        "variables": [
            {"name": "擬人化程度", "options": "低／中／高", "notes": "後判定"},
            {"name": "主要角色定位", "options": "expert／mentor／peer-motivator／mixed", "notes": "後判定"}
        ]
    },
    {
        "block": "開放紀錄",
        "variables": [
            {"name": "新出現特徵", "options": "文字描述", "notes": "一定保留"},
            {"name": "判定困難／備忘", "options": "文字描述", "notes": "一定保留"}
        ]
    }
]


PENDING_CODE = "待人工判定"


def parse_options(options):
    """
    Interprets a schema's 編碼方式 text into a rule for valid codes:
      binary      0/1
      numeric     秒、秒數
      year        年份／不明
      id          V001…、固定流水號
      text        文字、文字描述（任何文字）
      open        類別＋不明（任何非空類別）
      categorical 以「／」分隔的選項；若含「其他」，亦接受「其他 說明」
    """
    o = (options or "").strip()
    if o.replace(" ", "") in ("0/1", "0／1"):
        return {"type": "binary", "choices": ["0", "1"]}
    if o in ("秒", "秒數") or o.startswith("秒"):
        return {"type": "numeric", "choices": []}
    if o.startswith("年份"):
        return {"type": "year", "choices": ["不明"]}
    if o.startswith("V0") or "流水號" in o:
        return {"type": "id", "choices": []}
    if o.startswith("文字"):
        return {"type": "text", "choices": []}
    if "類別" in o:
        return {"type": "open", "choices": ["不明"]}
    choices = [c.strip() for c in o.replace("/", "／").split("／") if c.strip()]
    if not choices:
        return {"type": "text", "choices": []}
    return {"type": "categorical", "choices": choices}


def check_code(code, options):
    """Returns (ok, message). PENDING_CODE is accepted here; callers count it separately."""
    code = str(code).strip()
    if code == PENDING_CODE:
        return True, "待人工判定"
    rule = parse_options(options)
    t = rule["type"]
    if t == "binary":
        ok = code in ("0", "1")
    elif t == "numeric":
        try:
            ok = float(code) >= 0
        except ValueError:
            ok = False
    elif t == "year":
        ok = code == "不明" or (code.isdigit() and len(code) == 4)
    elif t in ("id", "open"):
        ok = bool(code)
    elif t == "text":
        ok = True
    else:
        ok = code in rule["choices"] or ("其他" in rule["choices"] and code.startswith("其他"))
    if ok:
        return True, ""
    allowed = "／".join(rule["choices"]) if rule["choices"] else t
    return False, f"「{code}」不在允許值內（{allowed}）"


def load_schema(schema_path=None):
    """Loads coding schema from file or returns default. A given path that does not exist is an error."""
    if not schema_path:
        return DEFAULT_SCHEMA
    if not os.path.exists(schema_path):
        raise FileNotFoundError(f"找不到編碼表：{schema_path}")

    ext = os.path.splitext(schema_path)[1].lower()

    if ext == ".docx":
        import docx
        doc = docx.Document(schema_path)
        blocks = []
        current_block = None

        for table in doc.tables:
            for row in table.rows:
                cells = [c.text.strip().replace('\n', ' ') for c in row.cells]
                if not cells or cells[0] in ["區塊", "變項"]:
                    continue

                if len(cells) >= 3:
                    blk_name = cells[0].strip()
                    var_name = cells[1].strip()
                    options = cells[2].strip()
                    notes = cells[3].strip() if len(cells) > 3 else ""

                    if blk_name:
                        current_block = {"block": blk_name, "variables": []}
                        blocks.append(current_block)

                    if current_block and var_name:
                        current_block["variables"].append({
                            "name": var_name,
                            "options": options,
                            "notes": notes
                        })

        if blocks:
            return blocks

    elif ext == ".md":
        # Parse markdown tables or headers
        with open(schema_path, "r", encoding="utf-8") as f:
            lines = f.readlines()
        blocks = []
        current_block = None
        for line in lines:
            line = line.strip()
            if line.startswith("# "):
                continue
            if line.startswith("## "):
                current_block = {"block": line[3:].strip(), "variables": []}
                blocks.append(current_block)
            elif "|" in line and current_block:
                parts = [p.strip() for p in line.split("|")[1:-1]]
                if len(parts) >= 2 and parts[0] not in ["變項", "---", ":---"]:
                    current_block["variables"].append({
                        "name": parts[0],
                        "options": parts[1] if len(parts) > 1 else "",
                        "notes": parts[2] if len(parts) > 2 else ""
                    })
        if blocks:
            return blocks

    raise ValueError(f"無法從 {schema_path} 解析出編碼表（需為 .docx 表格或 .md 表格，欄位：區塊／變項／編碼方式／備註）")


if __name__ == "__main__":
    schema = load_schema()
    for b in schema:
        print(f"[{b['block']}] ({len(b['variables'])} vars)")
