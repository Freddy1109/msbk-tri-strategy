#!/bin/bash
cd "$(dirname "$0")"
echo "啟動 MSBK 三軌策略實驗室 (http://127.0.0.1:8788)..."
(sleep 1.2 && open "http://127.0.0.1:8788/") &
python3 server.py
