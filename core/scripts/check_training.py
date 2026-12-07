#!/usr/bin/env python3
"""check_training.py — 训练量下限审计（纯标准库，单文件）

用途
    按 `data-practice` 属性统计训练题的分层数量，校验 skill 规定的最低训练量。
    规则来源：SKILL.md §8 原型表（exam-prep 必备）+ content-rules.md §8。
    容器契约：core/references/page-structure.md §6（`<div class="practice" data-practice="basic">`）。

四层
    basic      基础：直接套公式 / 定义
    applied    应用：需变形、取舍、判条件
    readchart  读图或读表：从曲线、表、框图反推量
    challenge  挑战：多步、反向求解、跨节综合

下限（默认）
    总数 ≥ 8，且四层各 ≥ 2。
    项目可提高（`--min-total` / `--min-layer`），不可降低；凑不出的一层记缺口并说明原因，
    不要为凑数编题。

用法
    python core/scripts/check_training.py page.html
    python core/scripts/check_training.py page.html --min-total 8 --min-layer 2
    python core/scripts/check_training.py page.html --archetype-aware   # principle/review 页放行
    python core/scripts/check_training.py page.html --json

退出码
    0 = 达标（或 archetype-aware 下该原型不要求训练）；1 = 未达标 / 属性非法；2 = 用法错误。

边界
    只数"标注了的容器"。它不能证明题目质量、是否与考核同形、答案是否正确——那些属 Gate B/C
    的人工判断。页面上有 `.practice` 容器却没标 `data-practice` 时，单独报 UNLABELED，
    不自动计入下限。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from html.parser import HTMLParser

LAYERS = ("basic", "applied", "readchart", "challenge")
LAYER_CN = {
    "basic": "基础",
    "applied": "应用",
    "readchart": "读图/读表",
    "challenge": "挑战",
}


def pad(text: str, width: int) -> str:
    """按终端显示宽度补空格（CJK 记 2 列）。"""
    w = sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text)
    return text + " " * max(0, width - w)


class TrainingParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.archetype = ""
        self.items: list[dict] = []
        self.unlabeled: list[dict] = []
        self._stack: list[str] = []

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if tag == "body" and d.get("data-archetype"):
            self.archetype = d["data-archetype"].strip()
        cls = d.get("class", "")
        if "practice" in cls.split():
            entry = {"line": self.getpos()[0], "cls": cls}
            if "data-practice" in d:
                entry["level"] = (d.get("data-practice") or "").strip()
                self.items.append(entry)
            else:
                self.unlabeled.append(entry)
        self._stack.append(tag)

    def handle_endtag(self, tag):
        if self._stack and self._stack[-1] == tag:
            self._stack.pop()


def audit(path: str) -> dict:
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        raw = fh.read()
    parser = TrainingParser()
    parser.feed(raw)
    parser.close()

    counts = {k: 0 for k in LAYERS}
    invalid = []
    for item in parser.items:
        lv = item.get("level", "")
        if lv in counts:
            counts[lv] += 1
        else:
            invalid.append(item)

    return {
        "path": path,
        "archetype": parser.archetype or "(未声明)",
        "counts": counts,
        "total": sum(counts.values()),
        "invalid": [{"line": i["line"], "level": i.get("level", ""), "cls": i["cls"]} for i in invalid],
        "unlabeled": [{"line": i["line"], "cls": i["cls"]} for i in parser.unlabeled],
    }


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="训练量下限审计：按 data-practice 分层计数")
    ap.add_argument("html")
    ap.add_argument("--min-total", type=int, default=8, help="总题数下限（默认 8）")
    ap.add_argument("--min-layer", type=int, default=2, help="每层下限（默认 2）")
    ap.add_argument("--archetype-aware", action="store_true",
                    help="声明 principle / review 的页面豁免训练下限（打印豁免理由）")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    try:
        r = audit(args.html)
    except OSError as exc:
        print("ERROR: %s" % exc, file=sys.stderr)
        return 2

    exempt = False
    if args.archetype_aware and r["archetype"] in ("principle", "review"):
        exempt = True
    r["exempt"] = exempt

    if args.json:
        r["pass"] = not (
            r["invalid"]
            or (not exempt and (r["total"] < args.min_total
                                or any(v < args.min_layer for v in r["counts"].values())))
        )
        print(json.dumps(r, ensure_ascii=False, indent=2))
        return 0 if r["pass"] else 1

    print("check_training.py · %s" % args.html)
    print("  原型 data-archetype: %s" % r["archetype"])
    print("")
    print("  " + pad("层级", 24) + "题数   下限   状态")
    for lv in LAYERS:
        n = r["counts"][lv]
        state = "OK" if n >= args.min_layer else "SHORT"
        print("  " + pad("%s (%s)" % (LAYER_CN[lv], lv), 24) + "%4d %6d   %s" % (n, args.min_layer, state))
    print("  " + pad("合计", 24) + "%4d %6d   %s" % (r["total"], args.min_total,
                                                    "OK" if r["total"] >= args.min_total else "SHORT"))
    print("")

    if r["unlabeled"]:
        print("  UNLABELED: %d 个 .practice 容器没有 data-practice（不计入下限）"
              % len(r["unlabeled"]))
        for it in r["unlabeled"][:5]:
            print("    L%-5d class=%s" % (it["line"], it["cls"]))
        print("")

    if r["invalid"]:
        print("  INVALID: %d 个容器的 data-practice 取值不在 {%s} 内"
              % (len(r["invalid"]), "|".join(LAYERS)))
        for it in r["invalid"][:5]:
            print("    L%-5d data-practice=%r" % (it["line"], it["level"]))
        print("")

    if exempt:
        print("EXEMPT: 原型 %s 不要求例题/训练（SKILL.md §8），未按下限判定"
              % r["archetype"])
        return 0

    problems = []
    if r["total"] < args.min_total:
        problems.append("总题数 %d < %d" % (r["total"], args.min_total))
    short = [("%s %d" % (LAYER_CN[k], r["counts"][k])) for k in LAYERS if r["counts"][k] < args.min_layer]
    if short:
        problems.append("缺层（需各 ≥%d）：%s" % (args.min_layer, "、".join(short)))
    if r["invalid"]:
        problems.append("data-practice 取值非法 %d 处" % len(r["invalid"]))

    if problems:
        print("FAIL: " + "；".join(problems))
        print("      下限见 SKILL.md §8 原型表与 content-rules.md §8；凑不出的一层记缺口并写明原因。")
        return 1
    print("PASS: 训练量与分层达标（%d 题，四层各 ≥%d）" % (r["total"], args.min_layer))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
