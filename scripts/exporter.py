#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
exporter.py - Export IPA coding results to Word (.docx), Excel (.xlsx), and CSV (.csv).
"""

import os
import csv
import docx
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side


def set_cell_background(cell, fill_hex):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tcPr.append(shd)


def set_cell_margins(cell, top=100, bottom=100, left=140, right=140):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = parse_xml(f'<w:tcMar {nsdecls("w")}><w:top w:w="{top}" w:type="dxa"/><w:bottom w:w="{bottom}" w:type="dxa"/><w:left w:w="{left}" w:type="dxa"/><w:right w:w="{right}" w:type="dxa"/></w:tcMar>')
    tcPr.append(tcMar)


REVIEW_FILL_HEX = "FFF2CC"   # 黃：規則推定或待人工判定
AGENT_FILL_HEX = "DDEBF7"    # 藍：Agent 依影格／逐字稿初判


def code_fill_hex(row_item):
    if row_item.get("source") == "agent":
        return AGENT_FILL_HEX
    if row_item.get("review"):
        return REVIEW_FILL_HEX
    return None


def reason_with_review(row_item):
    """Appends the manual-review note (if any) to the reason text."""
    reason = row_item.get("reason", "")
    if row_item.get("review"):
        reason += f"\n⚠ 需人工覆核：{row_item.get('review_note', '')}"
    return reason


def export_word(coded_data, audio_info, out_path):
    """Generates an academic-grade formatted Word report (.docx)."""
    doc = docx.Document()
    for section in doc.sections:
        section.top_margin = Inches(0.8)
        section.bottom_margin = Inches(0.8)
        section.left_margin = Inches(0.8)
        section.right_margin = Inches(0.8)

    vid = coded_data["video_id"]
    title = coded_data["title"]
    duration = coded_data["duration"]
    year = coded_data["publish_year"]
    source = coded_data["source"]
    platform = coded_data["platform"]

    # Header / Title
    p_t = doc.add_paragraph()
    p_t.paragraph_format.space_after = Pt(2)
    r_t = p_t.add_run(f"{vid} {title} IPA特徵編碼結果")
    r_t.font.bold = True
    r_t.font.size = Pt(16)
    r_t.font.color.rgb = RGBColor(31, 78, 121)

    p_sub = doc.add_paragraph()
    p_sub.paragraph_format.space_after = Pt(12)
    r_sub = p_sub.add_run(f"來源：{source}（{platform}）　片長：{duration} 秒　發布年份：{year}")
    r_sub.font.size = Pt(10.5)
    r_sub.font.color.rgb = RGBColor(89, 89, 89)

    review_items = coded_data.get("review_items", [])
    p_note = doc.add_paragraph()
    p_note.paragraph_format.space_after = Pt(8)
    agent_items = coded_data.get("agent_items", [])
    r_note = p_note.add_run(
        "說明：本報告為自動初步編碼。黃底為規則推定或待人工判定之變項"
        f"（共 {len(review_items)} 項），請研究者觀看影片後人工覆核；"
        f"藍底為 Agent 依影格與逐字稿初判之變項（共 {len(agent_items)} 項），建議人工抽查。")
    r_note.font.size = Pt(9.5)
    r_note.font.color.rgb = RGBColor(156, 87, 0)

    # Transcript summary if available
    segments = audio_info.get("segments", [])
    if segments:
        p_h2 = doc.add_paragraph()
        p_h2.paragraph_format.space_before = Pt(8)
        p_h2.paragraph_format.space_after = Pt(4)
        r_h2 = p_h2.add_run("多模態語音逐字稿對照（節選時間軸）")
        r_h2.font.bold = True
        r_h2.font.size = Pt(12)
        r_h2.font.color.rgb = RGBColor(46, 117, 182)

        p_sc = doc.add_paragraph()
        script_sample = []
        # Take first 5, middle 3, last 3
        if len(segments) <= 12:
            sampled_segs = segments
        else:
            sampled_segs = segments[:5] + [{"text": "...... [中間教學過程省略] ......"}] + segments[-4:]

        for seg in sampled_segs:
            if "start" in seg:
                m_s, s_s = divmod(int(seg['start']), 60)
                m_e, s_e = divmod(int(seg['end']), 60)
                script_sample.append(f"• [{m_s:02d}:{s_s:02d} -> {m_e:02d}:{s_e:02d}] {seg['text']}")
            else:
                script_sample.append(f"• {seg['text']}")

        p_sc.add_run("\n".join(script_sample))

    # Tables for each block
    headers = ["變項", "編碼結果", "判定理由與影片佐證"]
    col_widths = [Inches(1.5), Inches(1.8), Inches(3.7)]

    for block in coded_data["encoded_blocks"]:
        blk_title = block["block"]
        p_b = doc.add_paragraph()
        p_b.paragraph_format.space_before = Pt(12)
        p_b.paragraph_format.space_after = Pt(4)
        r_b = p_b.add_run(f"{blk_title}")
        r_b.font.bold = True
        r_b.font.size = Pt(12)
        r_b.font.color.rgb = RGBColor(31, 78, 121)

        rows = block["rows"]
        table = doc.add_table(rows=len(rows)+1, cols=3)
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.autofit = False

        # Header Row
        for i, h_text in enumerate(headers):
            cell = table.rows[0].cells[i]
            cell.text = h_text
            set_cell_background(cell, "D9E1F2")
            set_cell_margins(cell, top=120, bottom=120)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            for run in p.runs:
                run.font.bold = True
                run.font.size = Pt(10)
                run.font.color.rgb = RGBColor(31, 78, 121)

        # Data Rows
        for r_idx, row_item in enumerate(rows):
            r_cells = table.rows[r_idx+1].cells
            bg = "F9FBFD" if r_idx % 2 == 1 else "FFFFFF"
            vals = [row_item["variable"], row_item["code"], reason_with_review(row_item)]

            for c_idx, val in enumerate(vals):
                cell = r_cells[c_idx]
                cell.text = str(val)
                fill = code_fill_hex(row_item) if c_idx == 1 else None
                set_cell_background(cell, fill or bg)
                set_cell_margins(cell, top=90, bottom=90)
                p = cell.paragraphs[0]
                for run in p.runs:
                    run.font.size = Pt(9.5)
                    if c_idx == 0:
                        run.font.bold = True

        for row in table.rows:
            for c_idx, w in enumerate(col_widths):
                row.cells[c_idx].width = w

        doc.add_paragraph().paragraph_format.space_after = Pt(4)

    doc.save(out_path)
    print(f"[Exporter] Word report generated: {out_path}")
    return out_path


def export_excel(coded_data_list, out_path):
    """Generates an Excel workbook (.xlsx) with clean multi-video layout."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "IPA編碼總表"

    header_font = Font(name="微軟正黑體", size=11, bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
    alt_fill = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")
    fills = {h: PatternFill(start_color=h, end_color=h, fill_type="solid") for h in (REVIEW_FILL_HEX, AGENT_FILL_HEX)}
    center_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
    left_align = Alignment(horizontal="left", vertical="center", wrap_text=True)
    thin_border = Border(
        left=Side(style='thin', color='D9D9D9'),
        right=Side(style='thin', color='D9D9D9'),
        top=Side(style='thin', color='D9D9D9'),
        bottom=Side(style='thin', color='D9D9D9')
    )

    # Flatten headers: Block | Variable | (Per Video Columns)
    cols = ["區塊", "變項"]
    for cdata in coded_data_list:
        cols.append(f"{cdata['video_id']} 編碼")
        cols.append(f"{cdata['video_id']} 佐證理由")

    ws.append(cols)
    for col_idx in range(1, len(cols) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = center_align

    # Extract all rows from first video schema
    ref_blocks = coded_data_list[0]["encoded_blocks"]
    cur_row = 2

    for b_idx, block in enumerate(ref_blocks):
        b_name = block["block"]
        for r_idx, row_item in enumerate(block["rows"]):
            var_name = row_item["variable"]
            row_vals = [b_name, var_name]
            review_cols = {}

            for v_idx, cdata in enumerate(coded_data_list):
                # Find matching variable in this cdata
                val = ""
                reason = ""
                for blk in cdata["encoded_blocks"]:
                    if blk["block"] == b_name:
                        for item in blk["rows"]:
                            if item["variable"] == var_name:
                                val = item["code"]
                                reason = reason_with_review(item)
                                if code_fill_hex(item):
                                    review_cols[3 + v_idx * 2] = code_fill_hex(item)
                                break
                row_vals.extend([val, reason])

            ws.append(row_vals)
            # Format row
            for c_idx in range(1, len(row_vals) + 1):
                cell = ws.cell(row=cur_row, column=c_idx)
                cell.font = Font(name="微軟正黑體", size=10)
                cell.border = thin_border
                if c_idx in review_cols:
                    cell.fill = fills[review_cols[c_idx]]
                elif cur_row % 2 == 1:
                    cell.fill = alt_fill
                if c_idx in [1, 2] or (c_idx >= 3 and c_idx % 2 == 1):
                    cell.alignment = center_align
                else:
                    cell.alignment = left_align

            cur_row += 1

    # Adjust column widths
    ws.column_dimensions['A'].width = 16
    ws.column_dimensions['B'].width = 20
    for idx, cdata in enumerate(coded_data_list):
        col_c = openpyxl.utils.get_column_letter(3 + idx * 2)
        col_r = openpyxl.utils.get_column_letter(4 + idx * 2)
        ws.column_dimensions[col_c].width = 18
        ws.column_dimensions[col_r].width = 45

    wb.save(out_path)
    print(f"[Exporter] Excel report generated: {out_path}")
    return out_path


def export_csv(coded_data_list, out_path):
    """Generates a flat CSV (.csv) containing one row per video with all variables as columns."""
    all_vars = []
    # Collect all variable names in order
    for blk in coded_data_list[0]["encoded_blocks"]:
        for item in blk["rows"]:
            all_vars.append(f"{blk['block']}_{item['variable']}")

    headers = ["Video_ID", "Title", "Platform", "Duration_Sec", "Publish_Year", "Source"] + all_vars + ["Needs_Review", "Agent_Coded"]

    with open(out_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(headers)

        for cdata in coded_data_list:
            row = [
                cdata["video_id"],
                cdata["title"],
                cdata["platform"],
                cdata["duration"],
                cdata["publish_year"],
                cdata["source"]
            ]
            for blk in cdata["encoded_blocks"]:
                for item in blk["rows"]:
                    row.append(item["code"])
            row.append("；".join(cdata.get("review_items", [])))
            row.append("；".join(cdata.get("agent_items", [])))
            writer.writerow(row)

    print(f"[Exporter] CSV report generated: {out_path}")
    return out_path
