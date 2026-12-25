#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""獨立掃描台股（301 檔）與美股（165 檔），產出三種濾網各自的 Top 10 強勢股快照。"""

import json
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import tri_engine as te

def main():
    tw = te.scan_market_top10("TW")
    print(f"TW scanned={tw['scanned']} in {tw['elapsed_sec']}s")
    us = te.scan_market_top10("US")
    print(f"US scanned={us['scanned']} in {us['elapsed_sec']}s")

    out = {"TW": tw, "US": us}
    out_path = os.path.join(BASE, "top10_snapshot.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print("Saved:", out_path)
    for mkt in ("TW", "US"):
        print(f"\n=== {mkt} Top 10 Preview ===")
        for label, key in [("S1 原版策略", "top10_s1"), ("S2 剛破解原則", "top10_s2"), ("S3 最佳融合", "top10_s3")]:
            codes = [f"{x['code']}({x['s1']}/{x['s2']}/{x['s3']})" for x in out[mkt][key][:5]]
            print(f"  {label}: {', '.join(codes)}")

if __name__ == "__main__":
    main()
