# -*- coding: utf-8 -*-
"""mineru_ingest.py 的本地 mock 端到端测试（不联网、不消耗额度）。

模拟：POST /file-urls/batch → PUT 上传 → GET 批次（先 running 后 done）→ 下载 zip。
"""
import http.server
import io
import json
import os
import shutil
import socketserver
import sys
import threading
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import mineru_ingest as mi  # noqa: E402

PORT = 18765
CALLS = {"poll": 0}


def make_zip():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("doc/full.md", "# Mock\n\n![f](images/a.png)\n")
        z.writestr("doc/images/a.png", b"\x89PNG\r\n\x1a\nx")
        z.writestr("doc/content_list.json", "[]")
    return buf.getvalue()


ZIP = make_zip()


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        self.rfile.read(n)
        if self.path == "/api/v4/file-urls/batch":
            self._json({"code": 0, "data": {"batch_id": "b1",
                                            "file_urls": ["http://127.0.0.1:%d/upload/1" % PORT]}})
        else:
            self._json({"code": 404, "msg": "no"}, 404)

    def do_PUT(self):
        n = int(self.headers.get("Content-Length", 0))
        data = self.rfile.read(n)
        assert len(data) > 0
        self.send_response(200)
        self.end_headers()

    def do_GET(self):
        if self.path == "/api/v4/extract-results/batch/b1":
            CALLS["poll"] += 1
            if CALLS["poll"] < 2:
                self._json({"code": 0, "data": {"extract_result": [
                    {"state": "running", "extract_progress": {"total_pages": 2}}]}})
            else:
                self._json({"code": 0, "data": {"extract_result": [
                    {"state": "done", "full_zip_url": "http://127.0.0.1:%d/result.zip" % PORT,
                     "extract_progress": {"total_pages": 2}}]}})
            return
        if self.path == "/result.zip":
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Length", str(len(ZIP)))
            self.end_headers()
            self.wfile.write(ZIP)
            return
        self.send_response(404)
        self.end_headers()


def main():
    srv = socketserver.TCPServer(("127.0.0.1", PORT), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    mi.API = "http://127.0.0.1:%d/api/v4" % PORT
    mi.STATE = os.path.join(mi.BASE, ".workbuddy", "mineru")
    mi.PARSED = os.path.join(mi.BASE, ".workbuddy", "mineru", "_mockparsed")
    mi.INDEX = os.path.join(mi.STATE, "_mock_index.json")
    sand = os.path.join(mi.BASE, ".workbuddy", "mineru", "_mock")
    os.makedirs(sand, exist_ok=True)
    src = os.path.join(sand, "mock paper.pdf")
    open(src, "wb").write(b"%PDF-1.4 mock")

    meta = mi.ingest_file(src, "test-token", model="pipeline", lang="en", wait=30)
    assert meta["status"] == "done"
    assert os.path.exists(os.path.join(mi.PARSED, meta["doc_id"], "full.md"))
    assert "./images/a.png" in open(os.path.join(mi.PARSED, meta["doc_id"], "full.md"), encoding="utf-8").read()
    print("mock e2e OK：doc_id=%s，pages=%s，elapsed=%ss" %
          (meta["doc_id"], meta.get("pages"), meta.get("elapsed_s")))
    # 幂等
    meta2 = mi.ingest_file(src, "test-token", wait=30)
    assert meta2["doc_id"] == meta["doc_id"]
    print("idempotent OK")
    shutil.rmtree(sand, ignore_errors=True)
    shutil.rmtree(mi.PARSED, ignore_errors=True)
    for p in (mi.INDEX, mi.INDEX + ".tmp"):
        if os.path.exists(p):
            os.remove(p)
    srv.shutdown()


if __name__ == "__main__":
    main()
