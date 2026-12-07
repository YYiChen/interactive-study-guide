# -*- coding: utf-8 -*-
"""MinerU 文档入库器（interactive-study-guide / core）

用途：把 PDF / DOCX / PPTX / 图片交给 MinerU 解析，并按固定结构落到**当前项目**，
供任何遵循本 skill 的 Agent 直接读 `parsed/<doc-id>/full.md`，不再依赖网页手工下载。
本脚本是 skill 的通用能力，不属于某一门课；规则见 `core/references/document-ingestion.md`。

目录约定（项目根）：
  raw/                       原始文件（只读；建议 raw/slides、raw/readings、raw/papers）
  parsed/<doc-id>/           MinerU 产物，一文档一目录
      meta.json              来源、sha256、页数、模型、状态、时间
      full.md                正文（图片用相对路径 ./images/xxx）
      content_list.json      结构化块（若 API 返回）
      images/                抽出的图片
  .workbuddy/mineru/
      index.json             全量索引（doc-id ↔ 源文件 ↔ 状态）
      .token                 可选：本机 token（不要提交）
      logs/                  运行日志

用法（在项目根执行；也可用 --root 指定）：
  python <skill>/core/scripts/mineru_ingest.py --scan raw/       # 增量扫描（按内容哈希去重）
  python <skill>/core/scripts/mineru_ingest.py --file raw/x.pdf  # 单文件
  python <skill>/core/scripts/mineru_ingest.py --file x.pdf --model vlm --lang en --ocr
  python <skill>/core/scripts/mineru_ingest.py --file x.pdf --pages 1-5   # 只解析部分页
  python <skill>/core/scripts/mineru_ingest.py --file x.pdf --dry-run     # 只打印计划，不联网
  python <skill>/core/scripts/mineru_ingest.py --self-test               # 离线自测

Token 解析顺序：--token > MINERU_TOKEN > <项目>/.workbuddy/mineru/.token
              > ~/.workbuddy/mineru/.token（用户级）> ~/.mineru/config.yaml
免费额度（2026-10 官方口径）：高优先级约 2000 页/天；单文件 ≤200 MB、≤600 页；超出配额降优先级、不计费。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import time
import subprocess
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timezone

BASE = os.environ.get("STUDY_ROOT") or os.getcwd()
RAW = os.path.join(BASE, "raw")
PARSED = os.path.join(BASE, "parsed")
STATE = os.path.join(BASE, ".workbuddy", "mineru")
INDEX = os.path.join(STATE, "index.json")
GLOBAL_TOKEN = os.path.join(os.path.expanduser("~"), ".workbuddy", "mineru", ".token")
API = os.environ.get("MINERU_API_BASE", "https://mineru.net/api/v4")
SUPPORTED = {".pdf", ".doc", ".docx", ".ppt", ".pptx", ".png", ".jpg", ".jpeg", ".webp"}


# ---------------------------------------------------------------- utils
def now():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def sha256_of(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def slugify(name):
    name = os.path.splitext(os.path.basename(name))[0]
    name = re.sub(r"[^\w\-]+", "-", name, flags=re.UNICODE).strip("-").lower()
    return (name or "doc")[:60]


def doc_id_for(path):
    return "%s-%s" % (slugify(path), sha256_of(path)[:8])


def set_root(root):
    """切换项目根（--root / STUDY_ROOT）；必须在调用其它函数前执行。"""
    global BASE, RAW, PARSED, STATE, INDEX
    BASE = os.path.abspath(root)
    RAW = os.path.join(BASE, "raw")
    PARSED = os.path.join(BASE, "parsed")
    STATE = os.path.join(BASE, ".workbuddy", "mineru")
    INDEX = os.path.join(STATE, "index.json")


def ensure_dirs():
    for d in (RAW, PARSED, STATE, os.path.join(STATE, "logs")):
        os.makedirs(d, exist_ok=True)


def load_index():
    if not os.path.exists(INDEX):
        return {"version": 1, "docs": {}}
    with open(INDEX, encoding="utf-8") as f:
        return json.load(f)


def save_index(idx):
    tmp = INDEX + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(idx, f, ensure_ascii=False, indent=1)
    os.replace(tmp, INDEX)


def read_token(cli_token=None):
    if cli_token:
        return cli_token.strip()
    env = os.environ.get("MINERU_TOKEN", "").strip()
    if env:
        return env
    for cand in (os.path.join(STATE, ".token"), GLOBAL_TOKEN):
        if os.path.exists(cand):
            t = open(cand, encoding="utf-8").read().strip()
            if t:
                return t
    cfg = os.path.expanduser(os.path.join("~", ".mineru", "config.yaml"))
    if os.path.exists(cfg):
        for line in open(cfg, encoding="utf-8"):
            m = re.match(r"\s*token\s*:\s*(\S+)", line)
            if m:
                return m.group(1).strip("\"'")
    return ""


# ---------------------------------------------------------------- MinerU API
def _req(url, method="GET", data=None, headers=None, timeout=60, raw_body=None):
    if CURL:
        body = raw_body if raw_body is not None else (json.dumps(data).encode("utf-8") if data is not None else None)
        hh = {"Accept": "application/json"}
        hh.update(headers or {})
        if body is not None and "Content-Type" not in hh:
            hh["Content-Type"] = "application/json"
        return _curl_json(method, url, hh, body, timeout)
    h = {"Accept": "application/json"}
    if headers:
        h.update(headers)
    body = None
    if raw_body is not None:
        body = raw_body
    elif data is not None:
        body = json.dumps(data).encode("utf-8")
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=h, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


CURL = shutil.which("curl")


def _curl_json(method, url, headers=None, data=None, timeout=120):
    """用 curl 发请求（Windows 上 Python + 本地代理常被 reset；curl 走同一代理正常）。"""
    cmd = [CURL, "-sS", "-m", str(timeout), "-X", method, url]
    for k, v in (headers or {}).items():
        cmd += ["-H", "%s: %s" % (k, v)]
    tmp = None
    if data is not None:
        import tempfile
        fd, tmp = tempfile.mkstemp(suffix=".json")
        os.close(fd)
        with open(tmp, "wb") as f:
            f.write(data)
        cmd += ["--data-binary", "@" + tmp]
    try:
        out = subprocess.run(cmd, capture_output=True, timeout=timeout + 10)
    finally:
        if tmp and os.path.exists(tmp):
            os.remove(tmp)
    if out.returncode != 0:
        raise RuntimeError("curl 失败(%d)：%s" % (out.returncode, out.stderr.decode("utf-8", "replace")[:300]))
    return json.loads(out.stdout.decode("utf-8", "replace"))


def _curl_put_file(url, path, timeout=600):
    # 预签名 URL 对 Content-Type 敏感：用 -T 上传（不带额外头），不要用 --data-binary
    cmd = [CURL, "-sS", "-m", str(timeout), "-w", "%{http_code}",
           "-H", "Expect:", "-T", path, url]
    out = subprocess.run(cmd, capture_output=True, timeout=timeout + 10)
    code = out.stdout.decode("utf-8", "replace").strip()[-3:]
    if out.returncode != 0 or code not in ("200", "201", "204"):
        raise RuntimeError("curl 上传失败 rc=%d http=%s：%s" %
                           (out.returncode, code, out.stderr.decode("utf-8", "replace")[:300]))


def _curl_download(url, dest, timeout=600):
    out = subprocess.run([CURL, "-sSL", "-m", str(timeout), "-o", dest, url],
                         capture_output=True, timeout=timeout + 10)
    if out.returncode != 0 or not os.path.exists(dest):
        raise RuntimeError("curl 下载失败：%s" % out.stderr.decode("utf-8", "replace")[:300])


def api_upload(path, token, model="pipeline", lang="ch", ocr=False, formula=True, table=True,
               extra_formats=None, data_id=None, pages=""):
    """申请上传地址 → PUT 文件 → 返回 batch_id。"""
    size = os.path.getsize(path)
    if size > 200 * 1024 * 1024:
        raise RuntimeError("文件超过 200 MB：%s" % path)
    entry = {"name": os.path.basename(path), "data_id": data_id or slugify(path)}
    if pages:
        # 批量接口的 page_ranges 必须放在每个 file 对象里（顶层会被忽略）
        if re.fullmatch(r"\d+", pages.strip()):
            pages = "%s-%s" % (pages.strip(), pages.strip())
        entry["page_ranges"] = pages
    if ocr:
        entry["is_ocr"] = True
    payload = {
        "enable_formula": bool(formula),
        "enable_table": bool(table),
        "language": lang,
        "model_version": model,
        "files": [entry],
    }
    if extra_formats:
        payload["extra_formats"] = extra_formats
    r = _req(API + "/file-urls/batch", "POST", payload,
             {"Authorization": "Bearer " + token}, timeout=60)
    if r.get("code") != 0:
        raise RuntimeError("申请上传地址失败：%s" % (r.get("msg") or r))
    batch_id = r["data"]["batch_id"]
    url = r["data"]["file_urls"][0]
    if CURL:
        _curl_put_file(url, path)
    else:
        with open(path, "rb") as f:
            req = urllib.request.Request(url, data=f.read(), method="PUT")
            with urllib.request.urlopen(req, timeout=300) as resp:
                resp.read()
    return batch_id


def api_poll(batch_id, token, interval=5, max_wait=1800, log=print):
    """轮询批次；返回 full_zip_url。"""
    deadline = time.time() + max_wait
    last = ""
    while time.time() < deadline:
        r = _req(API + "/extract-results/batch/" + batch_id, "GET", None,
                 {"Authorization": "Bearer " + token}, timeout=60)
        if r.get("code") != 0:
            raise RuntimeError("查询任务失败：%s" % (r.get("msg") or r))
        results = (r.get("data") or {}).get("extract_result") or []
        if results:
            it = results[0]
            state = it.get("state", "")
            if state != last:
                log("    state=%s" % state)
                last = state
            if state == "done":
                return it.get("full_zip_url"), it
            if state == "failed":
                raise RuntimeError("解析失败：%s" % it.get("err_msg"))
        time.sleep(interval)
    raise TimeoutError("等待超时（%d s），batch_id=%s" % (max_wait, batch_id))


# ---------------------------------------------------------------- 入库
def _retire(path):
    """把旧目录/临时目录移入 _trash（重命名，不删除）——避免误删与批量删除拦截。"""
    trash = os.path.join(STATE, "_trash")
    os.makedirs(trash, exist_ok=True)
    base = os.path.basename(os.path.normpath(path)) + "-" + time.strftime("%Y%m%d-%H%M%S")
    dest = os.path.join(trash, base)
    n = 1
    while os.path.exists(dest):
        dest = os.path.join(trash, "%s-%d" % (base, n))
        n += 1
    os.replace(path, dest)
    return dest


def normalize_zip(zip_path, out_dir, source_path, meta_extra=None):
    """把 MinerU 的 zip 规整为 parsed/<doc-id>/{full.md,images/,content_list.json}。"""
    tmp = out_dir + ".unzipping"
    if os.path.exists(tmp):
        _retire(tmp)
    os.makedirs(tmp)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(tmp)

    md = None
    for root, _, files in os.walk(tmp):
        for f in files:
            if f.lower().endswith(".md"):
                md = os.path.join(root, f)
                break
        if md:
            break
    if not md:
        raise RuntimeError("zip 中没有 Markdown")

    if os.path.exists(out_dir):
        _retire(out_dir)
    os.makedirs(out_dir)

    md_dir = os.path.dirname(md)
    # 图片目录：MinerU 常为 images/，也可能与 md 同级
    img_src = os.path.join(md_dir, "images")
    img_dst = os.path.join(out_dir, "images")
    if os.path.isdir(img_src):
        shutil.move(img_src, img_dst)
    else:
        os.makedirs(img_dst)
        for f in os.listdir(md_dir):
            if os.path.splitext(f)[1].lower() in {".jpg", ".jpeg", ".png", ".webp", ".gif"}:
                shutil.move(os.path.join(md_dir, f), os.path.join(img_dst, f))

    # 正文：图片链接统一为 ./images/xxx
    text = open(md, encoding="utf-8", errors="replace").read()
    text = re.sub(r"\((?:\./)?images/", "(./images/", text)
    text = re.sub(r'\(images/', "(./images/", text)
    with open(os.path.join(out_dir, "full.md"), "w", encoding="utf-8") as f:
        f.write(text)

    for name in ("content_list.json", "layout.json", "middle.json"):
        src = os.path.join(md_dir, name)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(out_dir, name))

    meta = {
        "doc_id": os.path.basename(out_dir),
        "source": os.path.relpath(source_path, BASE).replace("\\", "/"),
        "source_name": os.path.basename(source_path),
        "sha256": sha256_of(source_path),
        "bytes": os.path.getsize(source_path),
        "chars": len(text),
        "images": len(os.listdir(img_dst)),
        "parsed_at": now(),
        "status": "done",
    }
    if meta_extra:
        meta.update(meta_extra)
    with open(os.path.join(out_dir, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    _retire(tmp)
    return meta


def ingest_file(path, token, model="pipeline", lang="ch", ocr=False, dry=False,
                force=False, wait=1800, pages=""):
    ensure_dirs()
    path = os.path.abspath(path)
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED:
        raise RuntimeError("不支持的格式：%s" % ext)

    doc_id = doc_id_for(path)
    out_dir = os.path.join(PARSED, doc_id)
    idx = load_index()
    if os.path.exists(os.path.join(out_dir, "meta.json")) and not force:
        meta = json.load(open(os.path.join(out_dir, "meta.json"), encoding="utf-8"))
        if meta.get("sha256") == sha256_of(path):
            print("  = 已解析（哈希相同），跳过：%s" % doc_id)
            return meta

    print("  → %s  [%s, %.1f MB]" % (doc_id, model, os.path.getsize(path) / 1e6))
    if dry:
        print("    dry-run：将上传并解析，输出到 parsed/%s/" % doc_id)
        return None
    if not token:
        raise RuntimeError("缺少 token：设置 MINERU_TOKEN 或写入 .workbuddy/mineru/.token")

    t0 = time.time()
    batch_id = api_upload(path, token, model=model, lang=lang, ocr=ocr, data_id=doc_id, pages=pages)
    print("    batch_id=%s，等待解析…" % batch_id)
    zip_url, info = api_poll(batch_id, token, max_wait=wait)
    zpath = os.path.join(STATE, doc_id + ".zip")
    if CURL:
        _curl_download(zip_url, zpath)
    else:
        urllib.request.urlretrieve(zip_url, zpath)
    meta = normalize_zip(zpath, out_dir, path, {
        "model": model, "language": lang, "ocr": bool(ocr),
        "batch_id": batch_id, "elapsed_s": round(time.time() - t0, 1),
        "pages": info.get("extract_progress", {}).get("total_pages"),
    })
    _retire(zpath)

    idx["docs"][doc_id] = {
        "source": meta["source"], "sha256": meta["sha256"], "status": "done",
        "parsed_at": meta["parsed_at"], "model": model,
    }
    save_index(idx)
    print("    ✓ parsed/%s/（%d 图，%d 字符）" % (doc_id, meta["images"], meta["chars"]))
    return meta


def scan(root, token, exts=None, **kw):
    ensure_dirs()
    allow = {("." + e.lower().lstrip(".")) for e in (exts or "").split(",") if e.strip()} or SUPPORTED
    files = []
    for r, _, fs in os.walk(root):
        for f in fs:
            if os.path.splitext(f)[1].lower() in allow:
                files.append(os.path.join(r, f))
    print("扫描 %s：%d 个文件（%s）" % (os.path.relpath(root, BASE), len(files),
                                   ",".join(sorted(allow)) if exts else "全部受支持格式"))
    ok = skipped = failed = 0
    for p in sorted(files):
        try:
            before = os.path.exists(os.path.join(PARSED, doc_id_for(p), "meta.json"))
            ingest_file(p, token, **kw)
            ok += 0 if before else 1
            skipped += 1 if before else 0
        except Exception as e:
            failed += 1
            print("  !! %s：%s" % (os.path.basename(p), e))
    print("完成：新解析 %d，已存在 %d，失败 %d" % (ok, skipped, failed))


def self_test():
    """离线验证：造假 zip → 规整 → 哈希去重。"""
    ensure_dirs()
    sand = os.path.join(STATE, "_selftest")
    if os.path.exists(sand):
        shutil.rmtree(sand)
    os.makedirs(sand)
    src = os.path.join(sand, "demo paper.pdf")
    open(src, "wb").write(b"%PDF-1.4 fake")
    zpath = os.path.join(sand, "result.zip")
    with zipfile.ZipFile(zpath, "w") as z:
        z.writestr("demo/full.md", "# Demo\n\n![fig](images/fig1.png)\n")
        z.writestr("demo/images/fig1.png", b"\x89PNG\r\n\x1a\nfake")
        z.writestr("demo/content_list.json", "[]")
    out_dir = os.path.join(sand, "parsed", "demo")
    meta = normalize_zip(zpath, out_dir, src, {"model": "pipeline"})
    assert os.path.exists(os.path.join(out_dir, "full.md"))
    assert os.path.exists(os.path.join(out_dir, "images", "fig1.png"))
    assert "./images/fig1.png" in open(os.path.join(out_dir, "full.md"), encoding="utf-8").read()
    assert meta["sha256"] == sha256_of(src)
    # 幂等：同文件 doc_id 稳定
    assert doc_id_for(src) == doc_id_for(src)
    print("self-test OK：doc_id=%s，images=%d，chars=%d" % (meta["doc_id"], meta["images"], meta["chars"]))
    shutil.rmtree(sand, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description="MinerU 文档入库器")
    ap.add_argument("--scan", metavar="DIR", help="扫描目录（增量）")
    ap.add_argument("--file", help="单个文件")
    ap.add_argument("--model", default="pipeline", choices=["pipeline", "vlm"])
    ap.add_argument("--lang", default="ch", help="ch / en / auto")
    ap.add_argument("--ocr", action="store_true")
    ap.add_argument("--token", default="")
    ap.add_argument("--force", action="store_true", help="哈希相同也重新解析")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--wait", type=int, default=1800, help="最长等待秒数")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--api-base", default="", help="覆盖 API 地址（私有部署/测试）")
    ap.add_argument("--root", default="", help="项目根（默认当前目录）")
    ap.add_argument("--pages", default="", help="只解析部分页，如 1-5；省额度")
    ap.add_argument("--ext", default="", help="只处理这些扩展名，如 pdf 或 pdf,docx")
    a = ap.parse_args()

    if a.root:
        set_root(a.root)
    if a.api_base:
        global API
        API = a.api_base.rstrip("/")
    # 相对路径一律相对项目根，而不是进程 cwd
    if a.file and not os.path.isabs(a.file):
        a.file = os.path.join(BASE, a.file)
    if a.scan and not os.path.isabs(a.scan):
        a.scan = os.path.join(BASE, a.scan)

    if a.self_test:
        self_test()
        return
    if not a.scan and not a.file:
        ap.print_help()
        return
    token = read_token(a.token)
    if not a.dry_run and not token:
        print("缺少 token：export MINERU_TOKEN=... 或写入 .workbuddy/mineru/.token")
        sys.exit(2)
    if a.file:
        ingest_file(a.file, token, model=a.model, lang=a.lang, ocr=a.ocr,
                    dry=a.dry_run, force=a.force, wait=a.wait, pages=a.pages)
    if a.scan:
        scan(a.scan, token, model=a.model, lang=a.lang, ocr=a.ocr,
             dry=a.dry_run, force=a.force, wait=a.wait, pages=a.pages, exts=a.ext)


if __name__ == "__main__":
    main()
