#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_symbols.py — 页面符号表 ↔ 正文双向对账（interactive-study-guide v5.8）

用法：
    python core/scripts/check_symbols.py page.html [--min-uses 2] [--json] [--strict]

判据（content-rules.md §2.1 / §2.2）：
 1. 教学页必须有页面级符号表：<table class="sym">，或标题含「符号表」的下一张表；
 2. 正文（LaTeX 行内/独立公式）里出现次数 ≥ min-uses 的每个符号，表里必须有一行；
 3. 表里出现而正文没用的行记为 INFO；
 4. 索引页 / 纯复习页可用 <!-- sym-exempt: 原因 --> 声明豁免，脚本报 SKIP。

忽略记号：在页面任意位置写 <!-- sym-ignore: n, i, k -->（逗号分隔），
用于纯下标/循环变量这类不承载物理含义的记号。

退出码：0 PASS / SKIP；1 FAIL；2 用法错误。
"""
import io, json, re, sys

GREEK = {
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "Delta": "Δ",
    "epsilon": "ε", "varepsilon": "ε", "zeta": "ζ", "eta": "η", "theta": "θ",
    "Theta": "Θ", "kappa": "κ", "lambda": "λ", "Lambda": "Λ", "mu": "μ",
    "nu": "ν", "xi": "ξ", "pi": "π", "Pi": "Π", "rho": "ρ", "sigma": "σ",
    "Sigma": "Σ", "tau": "τ", "phi": "φ", "varphi": "φ", "chi": "χ",
    "psi": "ψ", "Psi": "Ψ", "omega": "ω", "Omega": "Ω", "Gamma": "Γ",
    "Phi": "Φ", "infty": "∞",
}

SUB_RE = re.compile(r"([A-Za-z\u03b1-\u03c9\u0391-\u03a9])_\{([^{}]{1,16})\}|([A-Za-z\u03b1-\u03c9\u0391-\u03a9])_([A-Za-z0-9])")
CMD_RE = re.compile(r"\\([A-Za-z]+)")
LONE_RE = re.compile(r"(?<![A-Za-z\\\u03b1-\u03c9\u0391-\u03a9])([A-Za-z\u03b1-\u03c9\u0391-\u03a9])(?![A-Za-z\u03b1-\u03c9\u0391-\u03a9])")


def clean_sub(s):
    s = s.strip().replace("\\,", "").replace(" ", "")
    s = re.sub(r"\\(?:text|mathrm|mathit)\{[^{}]*\}", "", s)
    s = s.split(",")[0]
    s = s.replace("{", "").replace("}", "")
    return re.sub(r"[^A-Za-z0-9]", "", s)


def extract(tex, bag):
    tex = re.sub(r"\^\{[^{}]*\}", " ", tex)
    tex = re.sub(r"\^[A-Za-z0-9]", " ", tex)
    tex = tex.replace("\\left", " ").replace("\\right", " ")
    tex = re.sub(r"\\[,;:! ]", " ", tex)
    # 先吃掉命令：希腊字母记成符号，其它命令直接丢弃
    def cmd(m):
        name = m.group(1)
        if name in GREEK:
            return GREEK[name]  # 保留希腊字母本体，让后面的 _下标 能接上
        return " "
    tex = CMD_RE.sub(cmd, tex)
    # 再吃下标
    def sub(m):
        base = m.group(1) or m.group(3)
        raw = m.group(2) if m.group(1) else m.group(4)
        s = clean_sub(raw)
        key = base + ("_" + s if s else "")
        bag[key] = bag.get(key, 0) + 1
        return " "
    tex = SUB_RE.sub(sub, tex)
    for m in LONE_RE.finditer(tex):
        bag[m.group(1)] = bag.get(m.group(1), 0) + 1


def strip_html(page):
    s = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    s = re.sub(r"<style.*?</style>", "", s, flags=re.S | re.I)
    s = re.sub(r"<script.*?</script>", "", s, flags=re.S | re.I)
    s = re.sub(r"<svg.*?</svg>", " ", s, flags=re.S | re.I)
    return s


def find_table(page):
    m = re.search(r'<table[^>]*class="[^"]*\bsym\b[^"]*"[^>]*>(.*?)</table>', page, flags=re.S | re.I)
    if m:
        return m.group(0), m.group(1), "class=sym"
    for hm in re.finditer(r"<h[1-4][^>]*>(.*?)</h[1-4]>", page, flags=re.S | re.I):
        title = re.sub(r"<[^>]+>", "", hm.group(1))
        if "符号表" in title:
            nxt = re.search(r"<table[^>]*>(.*?)</table>", page[hm.end():], flags=re.S | re.I)
            if nxt:
                return nxt.group(0), nxt.group(1), "heading:" + re.sub(r"\s+", "", title)[:24]
    return None, None, None


def table_symbols(table_html):
    out = set()
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", table_html, flags=re.S | re.I):
        cells = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, flags=re.S | re.I)
        if not cells:
            continue
        first = cells[0]
        # 单元格里可能有多个符号：\(K_d\)、\(K\)、\(K_i\)
        bag = {}
        for m in re.finditer(r"\\\((.*?)\\\)", first, flags=re.S):
            extract(m.group(1), bag)
        if not bag:
            txt = re.sub(r"<[^>]+>", " ", first).replace("&nbsp;", " ")
            for tok in re.findall(r"[A-Za-zα-ωΑ-Ω][A-Za-zα-ωΑ-Ω0-9_]*(?:_[A-Za-z0-9]+)?", txt):
                if len(tok) <= 8:
                    out.add(tok)
        out |= set(bag)
    return out


def main(argv):
    if len(argv) < 2:
        print("usage: check_symbols.py page.html [--min-uses N] [--json]")
        return 2
    path = argv[1]
    min_uses = 2
    if "--min-uses" in argv:
        min_uses = int(argv[argv.index("--min-uses") + 1])
    as_json = "--json" in argv
    page = io.open(path, encoding="utf8", errors="ignore").read()

    exempt = re.search(r"<!--\s*sym-exempt:\s*(.{1,80}?)\s*-->", page)
    ignore = set()
    for mi in re.finditer(r"<!--\s*sym-ignore:\s*([^>]{1,200}?)\s*-->", page):
        ignore |= {t.strip() for t in re.split(r"[,，]", mi.group(1)) if t.strip()}

    table_html, inner, how = find_table(page)
    if exempt and not table_html:
        print("SKIP: 声明豁免（%s）" % exempt.group(1))
        return 0

    body = strip_html(page)
    if inner:
        body = body.replace(re.sub(r"<[^>]+>", "", inner), " ")

    bag = {}
    for m in re.finditer(r"\\\((.*?)\\\)", body, flags=re.S):
        extract(m.group(1), bag)
    for m in re.finditer(r"\\\[(.*?)\\\]", body, flags=re.S):
        extract(m.group(1), bag)
    used = {k: v for k, v in bag.items() if v >= min_uses and k not in ignore}

    if not table_html:
        if as_json:
            print(json.dumps({"ok": False, "reason": "no-symbol-table", "used": len(used), "symbols": used}, ensure_ascii=False))
        else:
            print("FAIL: 没有页面级符号表（需要 <table class=\"sym\"> 或标题含「符号表」的表格）")
            top = sorted(used.items(), key=lambda kv: -kv[1])[:15]
            print("  正文已用到 %d 个符号（≥%d 次），例如：%s" % (len(used), min_uses, "、".join(k for k, _ in top)))
        return 1

    defined = table_symbols(inner)
    missing = {k: v for k, v in used.items() if k not in defined}
    unused = sorted(s for s in defined if s not in used)

    if as_json:
        print(json.dumps({"ok": not missing, "table": how, "used": len(used), "defined": len(defined),
                          "missing": missing, "unused": unused}, ensure_ascii=False))
    else:
        print("符号表：%s；正文符号 %d 个（≥%d 次），表内 %d 个" % (how, len(used), min_uses, len(defined)))
        if missing:
            print("FAIL: %d 个符号用在正文但表里没有：" % len(missing))
            for k, v in sorted(missing.items(), key=lambda kv: -kv[1]):
                print("  - %-8s %d 次" % (k, v))
        if unused:
            print("INFO: 表里有但正文未用：%s" % "、".join(unused[:24]))
        print("PASS: 符号表与正文一致" if not missing else "FAIL: 符号表不完整")
    return 0 if not missing else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
