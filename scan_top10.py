#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
統一快照同步腳本：從 daily_screener.json（單一真相來源）產出完全一致的 top10_snapshot.json（台／美／日）。
若帶入 --full 參數，會先執行 screener_engine.py 重掃全市場。
"""

import json
import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from screener_engine import build_top10_from_screener, run_full_market_scan


def main():
    scr_path = os.path.join(BASE_DIR, "daily_screener.json")
    t10_path = os.path.join(BASE_DIR, "top10_snapshot.json")
    if "--full" in sys.argv or not os.path.isfile(scr_path):
        doc = run_full_market_scan(max_workers=12, save=True)
    else:
        with open(scr_path, encoding="utf-8") as f:
            doc = json.load(f)

    t10 = build_top10_from_screener(doc)
    tmp_path = t10_path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(t10, f, ensure_ascii=False, indent=2)
    os.replace(tmp_path, t10_path)
    print(
        f"Synced unified top10_snapshot.json at {t10['updated_at']} | "
        f"TW={len(t10['TW']['top10_s3'])}/{len(t10['TW']['top10_s1'])}/{len(t10['TW']['top10_s2'])} | "
        f"US={len(t10.get('US',{}).get('top10_s3',[]))}/{len(t10.get('US',{}).get('top10_s1',[]))}/{len(t10.get('US',{}).get('top10_s2',[]))} | "
        f"JP={len(t10.get('JP',{}).get('top10_s3',[]))}/{len(t10.get('JP',{}).get('top10_s1',[]))}/{len(t10.get('JP',{}).get('top10_s2',[]))}"
    )


if __name__ == "__main__":
    main()
