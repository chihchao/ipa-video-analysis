#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
evaluate.py - 比較系統編碼與研究者人工編碼（gold standard），計算逐變項一致率與 Cohen's kappa。

這是唯一能回答「編碼對不對」的檢查：一致性抽驗只看內部矛盾，這裡則和人工答案比對。

Usage:
  # 1. 依系統輸出產生空白人工編碼表（保留 Video_ID 與欄名，編碼欄留空）
  python evaluate.py template --system IPA_Batch_Summary.csv --out gold.csv

  # 2. 研究者填完 gold.csv 後比對
  python evaluate.py compare --system IPA_Batch_Summary.csv --gold gold.csv --out eval_report.csv

規則：gold 留空的格子不計；系統為「待人工判定」的格子另計為 pending，不算一致也不算不一致。
"""

import csv
import sys
import argparse
from collections import Counter

PENDING_CODE = "待人工判定"
META_COLS = {"Video_ID", "Title", "Platform", "Duration_Sec", "Publish_Year", "Source",
             "Needs_Review", "Agent_Coded"}
SKIP_SUFFIXES = ("_Video ID", "_新出現特徵", "_判定困難／備忘")


def read_csv(path):
    with open(path, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if not rows or "Video_ID" not in rows[0]:
        raise ValueError(f"{path} 需要有 Video_ID 欄位")
    return {r["Video_ID"].strip(): r for r in rows}


def coded_columns(header):
    return [h for h in header if h not in META_COLS and not h.endswith(SKIP_SUFFIXES)]


def cohen_kappa(pairs):
    """Cohen's kappa for a list of (a, b) labels. Returns None when undefined."""
    n = len(pairs)
    if n == 0:
        return None
    po = sum(1 for a, b in pairs if a == b) / n
    ca, cb = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    pe = sum(ca[k] * cb.get(k, 0) for k in ca) / (n * n)
    if pe >= 1.0:
        return None  # 雙方都只用同一個類別，kappa 無定義
    return (po - pe) / (1 - pe)


def norm(v):
    v = str(v or "").strip()
    return v[:-1].strip() if v.endswith("秒") else v


def compare(system_path, gold_path):
    system, gold = read_csv(system_path), read_csv(gold_path)
    header = list(next(iter(system.values())).keys())
    ids = [vid for vid in gold if vid in system]
    missing = [vid for vid in gold if vid not in system]
    results = []
    for col in coded_columns(header):
        pairs, pending, disagreements = [], 0, []
        for vid in ids:
            g = norm(gold[vid].get(col))
            if not g:
                continue
            s = norm(system[vid].get(col))
            if s == PENDING_CODE:
                pending += 1
                continue
            pairs.append((s, g))
            if s != g:
                disagreements.append(f"{vid}: 系統={s} / 人工={g}")
        n = len(pairs)
        agree = sum(1 for a, b in pairs if a == b)
        k = cohen_kappa(pairs)
        results.append({
            "variable": col,
            "n_compared": n,
            "n_pending": pending,
            "agreement": round(agree / n, 3) if n else "",
            "kappa": round(k, 3) if k is not None else "",
            "disagreements": "；".join(disagreements),
        })
    return results, ids, missing


def write_template(system_path, out_path):
    system = read_csv(system_path)
    header = list(next(iter(system.values())).keys())
    cols = ["Video_ID", "Title"] + coded_columns(header)
    with open(out_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for vid, row in system.items():
            w.writerow([vid, row.get("Title", "")] + [""] * (len(cols) - 2))
    return out_path


def main():
    ap = argparse.ArgumentParser(description="Compare system codes with human gold-standard codes")
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("template")
    t.add_argument("--system", required=True)
    t.add_argument("--out", required=True)
    c = sub.add_parser("compare")
    c.add_argument("--system", required=True)
    c.add_argument("--gold", required=True)
    c.add_argument("--out", help="Write per-variable results to this CSV")
    args = ap.parse_args()

    if args.cmd == "template":
        print(f"已產生空白人工編碼表：{write_template(args.system, args.out)}")
        return

    results, ids, missing = compare(args.system, args.gold)
    if missing:
        print(f"⚠️  人工編碼中有 {len(missing)} 支影片不在系統輸出：{'、'.join(missing)}")
    print(f"比對影片數：{len(ids)}")
    print(f"{'變項':<24}{'比對數':>6}{'待判':>6}{'一致率':>8}{'kappa':>8}")
    total_n = total_agree = 0
    for r in results:
        if not r["n_compared"] and not r["n_pending"]:
            continue
        total_n += r["n_compared"]
        total_agree += round((r["agreement"] or 0) * r["n_compared"])
        agree_txt = f"{r['agreement'] * 100:.0f}%" if r["n_compared"] else "-"
        kappa_txt = str(r["kappa"]) if r["kappa"] != "" else "-"
        print(f"{r['variable']:<24}{r['n_compared']:>6}{r['n_pending']:>6}{agree_txt:>8}{kappa_txt:>8}")
    if total_n:
        print(f"\n整體一致率：{total_agree/total_n*100:.1f}%（{total_agree}/{total_n} 格）")
    if args.out:
        with open(args.out, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=list(results[0].keys()))
            w.writeheader()
            w.writerows(results)
        print(f"逐變項結果與不一致清單：{args.out}")


if __name__ == "__main__":
    main()
