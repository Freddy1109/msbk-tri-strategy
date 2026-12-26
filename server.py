#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MSBK 三軌策略看盤中樞 獨立本機伺服器（Port 8788，直接掛載 api.app:app 與 Vercel 100% 一致）
"""

import os
import sys
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from api.app import app

PORT = int(os.environ.get("TRI_PORT", "8788"))


class ThreadedWSGIServer(ThreadingMixIn, WSGIServer):
    daemon_threads = True
    allow_reuse_address = True


class QuietHandler(WSGIRequestHandler):
    def log_message(self, format, *args):
        pass


def main():
    print(f"MSBK 三軌策略看盤中樞已啟動：http://127.0.0.1:{PORT}/")
    print(f"  自選三軌首頁：http://127.0.0.1:{PORT}/")
    print(f"  🟢 綠燈掃描：http://127.0.0.1:{PORT}/screener")
    print(f"  🎯 個股三軌評分：http://127.0.0.1:{PORT}/stock")
    print(f"  🏆 台美股 Top 10：http://127.0.0.1:{PORT}/top10.html")
    with ThreadedWSGIServer(("127.0.0.1", PORT), QuietHandler) as httpd:
        httpd.set_app(app)
        httpd.serve_forever()


if __name__ == "__main__":
    main()
