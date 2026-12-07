#!/usr/bin/env python3
"""check_math.py — 公式排版审计（纯标准库，单文件）

用途
    检查教学页面里的数学表达式是否用 LaTeX 排版，而不是用 <code>、裸文本或
    <sub>/<sup> + HTML 实体去"模拟公式"。规则判据见
    core/references/content-rules.md §3.1。

输出四组数
    1. code_math      <code> 里装数学的处数（硬失败：必须为 0）
    2. bare_formula   正文裸公式的疑似处数（提示，供人工复核）
    3. sub_sup        正文里 <sub>/<sup> 的个数（提示；伪装上下标的主要来源）
    4. latex          正文里 \\( 与 \\[ 的个数（应覆盖 1 与 2）

白名单（不计入 code_math）
    文件名 / 路径、HTML 标签与 CSS 选择器、代码片段（多行、带引号实参的调用）、
    MATLAB 字面量数组、缩写（C.E.）、纯英文术语（dominant root）、含中文的标签串、
    以及"符号表"首列 <td> 里的 <code>（那里 <code> 标的是"记号名"）。

退出码
    0 = code_math 为 0；1 = code_math > 0；2 = 用法错误。

用法
    python core/scripts/check_math.py page.html
    python core/scripts/check_math.py page.html --json
    python core/scripts/check_math.py page.html --list 30     # 列出前 30 条待转清单
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from html.parser import HTMLParser

# ---------------------------------------------------------------- 常量

# 常见扩展名：带这些后缀、无空格无运算符的串按"文件名"放行
FILE_EXT = {
    ".py", ".js", ".mjs", ".ts", ".json", ".md", ".markdown", ".html", ".htm",
    ".css", ".scss", ".csv", ".tsv", ".txt", ".svg", ".png", ".jpg", ".jpeg",
    ".gif", ".webp", ".pdf", ".docx", ".xlsx", ".pptx", ".srt", ".vtt", ".tex",
    ".yaml", ".yml", ".toml", ".ini", ".sh", ".ps1", ".bat", ".m", ".ipynb",
    ".zip", ".exe", ".log",
}

# 这些词单独出现时是"函数记号"，不是代码标识符
MATH_WORDS = {
    "sin", "cos", "tan", "cot", "sec", "csc", "exp", "ln", "log", "lim",
    "sup", "inf", "max", "min", "det", "arg", "deg", "mod", "sgn",
}

# 数学信号：出现任一即判为"要念成数学"
MATH_CHARS = set("∂∇∫∮∑∏√∞≈≠≤≥≪≫±∓×·÷→←↔⇒⇔∈∉⊂⊆∪∩°′″|")
GREEK = re.compile(r"[\u0391-\u03A9\u03B1-\u03C9\u03D1\u03D5\u03F5\u210F\u2113]")
UNI_SUB_SUP = re.compile(r"[\u2070-\u209C\u00B2\u00B3\u00B9]")
ARITH = re.compile(r"[=+\u2212\u00d7\u00b7\u00f7<>]|(?<=\S)-(?=\S)")
SUBSUP_FRAC = re.compile(r"[\^_]|[A-Za-z0-9)]\s*/\s*[A-Za-z0-9(]")
DIGIT_LETTER = re.compile(r"(?:\d[A-Za-z]|[A-Za-z]\d)|(?:\d\.\d)|(?<![\w.])\d+(?:\.\d+)?(?![\w.])")
FUNC_OF_VAR = re.compile(r"(?:^|[^A-Za-z])[A-Za-z]\s*\(\s*[A-Za-z0-9]\w*\s*\)")
LETTER_LIST = re.compile(r"^[A-Za-z](?:\s*[,;]\s*[A-Za-z])+$")
MATH_FUNC_CALL = re.compile(r"^(?:sin|cos|tan|exp|ln|log|lim|max|min|det|arg|sgn|mod)\s*\(")
COEF_TIMES_FUNC = re.compile(r"^[a-z][A-Z]\w*\s*\(")
LIMIT = re.compile(r"\blim\b|\u2192|->")
TAG_RE = re.compile(r"^</?[A-Za-z][^<>]*>$")
SELECTOR_RE = re.compile(r"^[.#][A-Za-z_-][\w-]*$")
ABBREV_RE = re.compile(r"^[A-Z](?:\.[A-Z])+\.?$")
QUOTED_CALL_RE = re.compile(r"^[A-Za-z_$][\w.$:#-]*\s*\([^()]*['\"][^()]*\)$")
ARRAY_LITERAL_RE = re.compile(r"^\[[\w\s.,;*+\-/_]*\]$")
PROG_EXPR_RE = re.compile(r"^[\w.()+\-*/ ]+$")
SIGN_STRING_RE = re.compile(r"^[+\-]+$")
TERM_RE = re.compile(r"^[A-Za-z][A-Za-z-]*(?:\s+[A-Za-z][A-Za-z-]*)*$")
CJK_RE = re.compile(r"[\u3400-\u4DBF\u4E00-\u9FFF\u3040-\u30FF\uAC00-\uD7AF]")
SYMBOL_HEADER = ("符号", "记号", "symbol", "notation", "记号名")

# 正文裸公式的疑似形态（只做提示，不参与退出码）
BARE_PATTERNS = [
    re.compile(r"[\u0391-\u03C9A-Za-z][\w\u2070-\u209C]{0,3}\s*[=≈≪≫≤≥→]\s*[^\s，。；、,;）)]{1,16}"),
    re.compile(r"\d+(?:\.\d+)?\s*[×·÷±]\s*\d"),
    re.compile(r"(?<![\w/])[A-Za-z]/[A-Za-z0-9(|]"),
    re.compile(r"\d+(?:\.\d+)?/(?:[a-z](?![A-Za-z])|[A-Za-z]\(|\d|\|)"),
    re.compile(r"[A-Za-z][\u00B2\u00B3\u2070-\u209C]+"),
]


# ---------------------------------------------------------------- 解析

class MathAudit(HTMLParser):
    """收集 <code> 内容、正文文本、表格上下文与 LaTeX 定界符。"""

    SKIP_TEXT = {"script", "style", "pre", "svg"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []
        self.skip_depth = 0

        # <code> 采集
        self.code_depth = 0
        self.code_buf: list[str] = []
        self.code_has_subsup = False
        self.code_start_line = 0
        self.code_cell = 0
        self.code_cell_tag = ""
        self.code_in_symbol_table = False
        self.codes: list[dict] = []

        # 表格上下文
        self.tables: list[dict] = []
        self.cell = 0
        self.row_is_header = False
        self.header_text: list[str] = []

        # 正文
        self.texts: list[tuple[str, int]] = []
        self.pending: list[str] = []
        self.pending_line = 0

        self.sub_sup = 0
        self.latex_inline = 0
        self.latex_display = 0

    # -- 工具 -------------------------------------------------------
    def _flush(self) -> None:
        if self.pending:
            self.texts.append((" ".join(self.pending), self.pending_line))
            self.pending = []

    def _table(self):
        return self.tables[-1] if self.tables else None

    # -- 标签 -------------------------------------------------------
    def handle_starttag(self, tag, attrs):
        self.stack.append(tag)
        if tag in self.SKIP_TEXT:
            self.skip_depth += 1
            if tag == "pre":
                self._flush()
            return
        if tag == "table":
            self.tables.append({"header_seen": False, "is_symbol": False})
        elif tag == "tr" and self.tables:
            self.cell = 0
            self.row_is_header = False
            self.header_text = []
        elif tag in ("td", "th") and self.tables:
            self.cell += 1
            if tag == "th":
                self.row_is_header = True
        elif tag == "code":
            self._flush()
            self.code_depth = 1
            self.code_buf = []
            self.code_has_subsup = False
            self.code_start_line = self.getpos()[0]
            self.code_cell = self.cell
            self.code_cell_tag = "th" if self.row_is_header else "td"
            tbl = self._table()
            self.code_in_symbol_table = bool(tbl and tbl["is_symbol"])
        elif tag in ("sub", "sup"):
            if self.code_depth:
                self.code_has_subsup = True
            elif not self.skip_depth:
                self.sub_sup += 1

    def handle_startendtag(self, tag, attrs):
        if tag in self.SKIP_TEXT:
            return
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag in self.SKIP_TEXT:
            if self.stack and self.stack[-1] == tag:
                self.stack.pop()
            self.skip_depth = max(0, self.skip_depth - 1)
            return
        if tag == "code" and self.code_depth:
            self.codes.append({
                "text": "".join(self.code_buf).strip(),
                "line": self.code_start_line,
                "has_subsup": self.code_has_subsup,
                "in_symbol_cell": bool(
                    self.code_in_symbol_table and self.code_cell == 1 and self.code_cell_tag == "td"
                ),
            })
            self.code_depth = 0
            self.code_buf = []
        elif tag == "td" or tag == "th":
            if self.row_is_header and self._table() is not None:
                joined = " ".join(self.header_text).lower()
                if any(k in joined for k in SYMBOL_HEADER):
                    self._table()["is_symbol"] = True
                self._table()["header_seen"] = True
        elif tag == "tr":
            if self.row_is_header and self._table() is not None:
                joined = " ".join(self.header_text).lower()
                if any(k in joined for k in SYMBOL_HEADER):
                    self._table()["is_symbol"] = True
                self._table()["header_seen"] = True
        elif tag == "table" and self.tables:
            self.tables.pop()
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()

    def handle_data(self, data):
        if self.code_depth:
            self.code_buf.append(data)
            return
        if self.skip_depth:
            return
        if self.row_is_header and self._table() is not None:
            self.header_text.append(data)
        if not data.strip():
            return
        if not self.pending:
            self.pending_line = self.getpos()[0]
        self.pending.append(data)

    def close(self):
        super().close()
        self._flush()


# ---------------------------------------------------------------- 判定

def classify(text: str, has_subsup: bool, in_symbol_cell: bool) -> tuple[str, str]:
    """返回 (判定, 理由)。判定 ∈ {math, code, unknown}。"""
    raw = text.strip()
    if not raw:
        return "code", "empty"
    if in_symbol_cell:
        return "code", "符号表首列（标的是记号名）"
    if "\n" in raw or re.match(r"^\s*%", raw):
        return "code", "代码片段（多行 / 注释）"
    if TAG_RE.match(raw):
        return "code", "HTML 标签"
    if SELECTOR_RE.match(raw):
        return "code", "CSS 选择器"
    if QUOTED_CALL_RE.match(raw):
        return "code", "带引号实参的调用"
    # 路径：必须有真路径特征（盘符 / 引导符 / 带扩展名的分段），不能只看是否有 "/"
    if re.search(r"^[A-Za-z]:[\\/]", raw) or raw.startswith(("./", "../", "/", "\\", "~/")):
        return "code", "路径"
    if re.search(r"[\\/]", raw) and re.search(r"\.[A-Za-z0-9]{1,6}$", raw) \
            and not re.search(r"[=+×·→\s()]", raw):
        return "code", "路径"
    if re.search(r"\.(%s)$" % "|".join(e.lstrip(".") for e in FILE_EXT), raw) and not re.search(r"[=+×·→\s]", raw):
        return "code", "文件名"
    if ABBREV_RE.match(raw):
        return "code", "缩写"
    if ARRAY_LITERAL_RE.match(raw) and not re.search(r"[=^]", raw) and re.search(r"[\w]", raw):
        return "code", "字面量数组（MATLAB/Simulink 系数向量）"
    if SIGN_STRING_RE.match(raw):
        return "code", "符号串（如 +- 的正负号设置）"
    if "*" in raw and PROG_EXPR_RE.match(raw) and re.search(r"[A-Za-z_]{2,}", raw):
        return "code", "程序表达式（含 * 与多字符标识符）"
    if CJK_RE.search(raw) and not re.search(r"[=≈≪≫→()^_/|<>\d+−×·]", CJK_RE.sub("", raw)):
        return "code", "含中文的标签串"

    # ---- 数学信号 ----
    if has_subsup:
        return "math", "含 <sub>/<sup> 伪装上下标"
    if GREEK.search(raw):
        return "math", "希腊字母作量"
    if any(ch in MATH_CHARS for ch in raw):
        return "math", "含数学运算符"
    if UNI_SUB_SUP.search(raw):
        return "math", "含 Unicode 上下标"
    if LIMIT.search(raw):
        return "math", "含极限/趋向"
    if FUNC_OF_VAR.search(raw):
        return "math", "变量带括号"
    if LETTER_LIST.match(raw):
        return "math", "并列单字符量"
    if MATH_FUNC_CALL.match(raw):
        return "math", "数学函数调用"
    if COEF_TIMES_FUNC.match(raw):
        return "math", "系数×变换记号（如 sX(s)）"
    if SUBSUP_FRAC.search(raw) and re.search(r"[A-Za-z0-9]", raw):
        return "math", "含上下标/分式"
    if ARITH.search(raw) and re.search(r"[A-Za-z0-9]", raw):
        return "math", "含运算符或数字"
    if re.fullmatch(r"[-−+]?\d+(?:\.\d+)?", raw):
        return "math", "纯数值量"
    if re.fullmatch(r"[-−+]?\d+(?:\.\d+)?\s*[A-Za-zµ%‰°]{1,6}\.?", raw):
        return "math", "带单位的量"
    if len(raw) == 1 and (raw.isalnum() or GREEK.search(raw)):
        return "math", "单字符量"

    # ---- 非数学 ----
    if TERM_RE.match(raw) and len(raw.replace(" ", "")) >= 3 and raw.lower() not in MATH_WORDS:
        return "code", "英文术语"
    if TERM_RE.match(raw) and raw.lower() in MATH_WORDS:
        return "math", "数学函数名"
    return "unknown", "未匹配任何规则"


def strip_math(text: str) -> str:
    r"""去掉已用 LaTeX 排版的片段，避免把 \(s=1\) 再算成裸公式。"""
    text = re.sub(r"\\\[.*?\\\]", " ", text, flags=re.S)
    text = re.sub(r"\\\(.*?\\\)", " ", text, flags=re.S)
    text = re.sub(r"\$\$.*?\$\$", " ", text, flags=re.S)
    return text


def count_bare(text: str) -> int:
    cleaned = strip_math(text)
    hits = 0
    for pat in BARE_PATTERNS:
        hits += len(pat.findall(cleaned))
    return hits


# ---------------------------------------------------------------- 主流程

def audit(path: str) -> dict:
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        raw = fh.read()

    parser = MathAudit()
    parser.feed(raw)
    parser.close()

    math_hits, code_hits, unknown = [], [], []
    for item in parser.codes:
        verdict, reason = classify(item["text"], item["has_subsup"], item["in_symbol_cell"])
        item["verdict"], item["reason"] = verdict, reason
        if verdict == "math":
            math_hits.append(item)
        elif verdict == "unknown":
            unknown.append(item)
        else:
            code_hits.append(item)

    bare = sum(count_bare(t) for t, _ in parser.texts)

    # LaTeX 定界符：在去掉 script/style/pre 的正文里数
    body = re.sub(r"(?is)<(script|style|pre)\b.*?</\1>", " ", raw)
    latex_inline = body.count("\\(")
    latex_display = body.count("\\[")

    return {
        "path": path,
        "code_total": len(parser.codes),
        "code_math": len(math_hits),
        "code_whitelisted": len(code_hits),
        "code_unknown": len(unknown),
        "bare_formula": bare,
        "sub_sup": parser.sub_sup,
        "latex_inline": latex_inline,
        "latex_display": latex_display,
        "math_items": math_hits,
        "unknown_items": unknown,
    }


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="公式排版审计：<code> 里不应装数学")
    ap.add_argument("html", help="待检查的 HTML 文件")
    ap.add_argument("--json", action="store_true", help="输出 JSON（供其他脚本消费）")
    ap.add_argument("--list", type=int, default=10, metavar="N", help="列出前 N 条待转清单（默认 10，0 不列）")
    args = ap.parse_args(argv)

    try:
        result = audit(args.html)
    except OSError as exc:
        print("ERROR: %s" % exc, file=sys.stderr)
        return 2

    if args.json:
        out = dict(result)
        out["math_items"] = [{"line": i["line"], "text": i["text"][:80], "reason": i["reason"]}
                             for i in result["math_items"]]
        out["unknown_items"] = [{"line": i["line"], "text": i["text"][:80]}
                                for i in result["unknown_items"]]
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0 if result["code_math"] == 0 else 1

    print("check_math.py · %s" % args.html)
    print("")
    print("  <code> 数学内容          %5d   （必须为 0）" % result["code_math"])
    print("  <code> 总数              %5d" % result["code_total"])
    print("    ├ 放行（文件名/路径/标签/符号表首列/代码）  %5d" % result["code_whitelisted"])
    print("    └ 未判定（需人工复核）                      %5d" % result["code_unknown"])
    print("  正文裸公式（疑似）        %5d   （提示，不参与退出码）" % result["bare_formula"])
    print("  正文 <sub>/<sup>         %5d   （提示：伪装上下标）" % result["sub_sup"])
    print("  LaTeX 容器  \\( ... \\)   %5d" % result["latex_inline"])
    print("  LaTeX 容器  \\[ ... \\]   %5d" % result["latex_display"])
    print("")

    if result["math_items"] and args.list:
        print("待转清单（前 %d 条，格式 行号 · 内容 · 判据）：" % args.list)
        for item in result["math_items"][: args.list]:
            print("  L%-5d <code>%s</code>   ← %s"
                  % (item["line"], item["text"][:60], item["reason"]))
        if len(result["math_items"]) > args.list:
            print("  …… 其余 %d 条用 --list 0 --json 取全量" % (len(result["math_items"]) - args.list))
        print("")

    if result["unknown_items"] and args.list:
        print("未判定（不计入失败，请人工确认是否数学）：")
        for item in result["unknown_items"][: args.list]:
            print("  L%-5d <code>%s</code>" % (item["line"], item["text"][:60]))
        print("")

    if result["code_math"]:
        print("FAIL: <code> 里有 %d 处数学内容；改用 \\(...\\) / \\[...\\]（content-rules.md §3.1）"
              % result["code_math"])
        return 1
    print("PASS: <code> 里没有数学内容")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
