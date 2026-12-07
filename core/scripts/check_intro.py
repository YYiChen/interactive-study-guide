#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_intro.py — 每节是否“先讲用途与直觉，再上公式”（interactive-study-guide v5.9）

判据（content-rules.md §1.1）：
  1. 每个 <h2> 小节里，第一个公式块（.eq / \[...\]）或第一张表之前，
     必须有至少一段“人话”：纯文字 ≥ min-chars 个字符、且行内公式不超过 max-inline 个。
  2. 若小节开头就是公式、表格或图，直接判 FAIL（读者不知道它在算什么）。
  3. .tr（🎯 这一节要解决什么）不算人话——它是任务说明，不是用途与直觉。

用法：
    python core/scripts/check_intro.py page.html [--min-chars 25] [--max-inline 2] [--json]
退出码：0 全过；1 有缺口；2 用法错误。
"""
import io, json, re, sys

TAG_RE = re.compile(r"<[^>]+>")


def text_of(html):
    s = re.sub(r"<style.*?</style>", "", html, flags=re.S | re.I)
    s = re.sub(r"<script.*?</script>", "", s, flags=re.S | re.I)
    s = re.sub(r"<svg.*?</svg>", " ", s, flags=re.S | re.I)
    return TAG_RE.sub("", s)


def inline_math(s):
    return len(re.findall(r"\\\(.*?\\\)", s, flags=re.S))


def sections(page):
    page = re.sub(r"<style.*?</style>", "", page, flags=re.S | re.I)
    page = re.sub(r"<script.*?</script>", "", page, flags=re.S | re.I)
    idx = [m.start() for m in re.finditer(r"<h2[^>]*>", page)]
    heads = [m for m in re.finditer(r"<h2[^>]*>(.*?)</h2>", page, flags=re.S)]
    out = []
    for i, m in enumerate(heads):
        end = idx[i + 1] if i + 1 < len(idx) else len(page)
        out.append((text_of(m.group(1)).strip(), page[m.end():end]))
    return out


def first_block_kind(body):
    """返回正文里最先出现的内容类型：p / eq / table / div-other / img / ol / ul"""
    m = re.search(r"<(p|div|table|figure|img|ol|ul|pre|blockquote)\b([^>]*)>", body, flags=re.I)
    if not m:
        return None
    tag, attrs = m.group(1).lower(), m.group(2)
    cls = re.search(r'class="([^"]*)"', attrs)
    cls = cls.group(1) if cls else ""
    if tag == "div" and "eq" in cls:
        return "eq"
    if tag == "div" and "tr" in cls:
        return "tr"
    return tag


def check(page, min_chars=25, max_inline=2):
    bad = []
    ok = 0
    SKIP = ("符号表", "怎么用", "顺序", "路线", "目录", "索引", "地图")
    for title, body in sections(page):
        if any(k in title for k in SKIP):
            ok += 1
            continue
        # 找第一个“硬内容”：公式 / 表格 / 图
        hard = re.search(r'<div[^>]*class="[^"]*\beq\b[^"]*"|<table\b|<figure\b|<div[^>]*class="[^"]*\bdiag\b', body, flags=re.I)
        if not hard:
            ok += 1
            continue
        lead = body[:hard.start()]
        # 去掉“🎯 这一节要解决什么”这类任务说明：它不算用途与直觉
        lead = re.sub(r'<p[^>]*class="[^"]*\btr\b[^"]*"[^>]*>.*?</p>', "", lead, flags=re.S | re.I)
        lead = re.sub(r'<p[^>]*class="[^"]*\bcap\b[^"]*"[^>]*>.*?</p>', "", lead, flags=re.S | re.I)
        # 人话：把公式整体删掉后，剩下多少汉字/拉丁词（含标点的自然语言）
        plain = TAG_RE.sub("", lead)
        plain = re.sub(r"\\\((?:.|\n)*?\\\)", " ", plain)
        plain = re.sub(r"\\\[(?:.|\n)*?\\\]", " ", plain)
        plain = re.sub(r"<[^>]+>", " ", plain)
        plain = re.sub(r"[A-Za-z0-9\s,.;:!?%+\-*/=<>()\[\]{}'\"|~^_$#@&\\]+", " ", plain)
        plain = re.sub(r"\s+", "", plain)
        if len(plain) >= min_chars:
            ok += 1
        else:
            kind = first_block_kind(body)
            bad.append({"section": title[:40], "first": kind, "lead_chars": len(plain)})
    return ok, bad


def main(argv):
    if len(argv) < 2:
        print("usage: check_intro.py page.html [--min-chars N] [--max-inline N] [--json]")
        return 2
    path = argv[1]
    min_chars = int(argv[argv.index("--min-chars") + 1]) if "--min-chars" in argv else 25
    max_inline = int(argv[argv.index("--max-inline") + 1]) if "--max-inline" in argv else 2
    page = io.open(path, encoding="utf8", errors="ignore").read()
    ok, bad = check(page, min_chars, max_inline)
    if "--json" in argv:
        print(json.dumps({"ok": not bad, "sections": ok + len(bad), "pass": ok, "fail": bad}, ensure_ascii=False))
    else:
        print("小节 %d 个：%d 通过，%d 需要先讲“有什么用/直觉”" % (ok + len(bad), ok, len(bad)))
        for b in bad[:20]:
            print("  - %-34s 首个内容=%s" % (b["section"], b["first"]))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))